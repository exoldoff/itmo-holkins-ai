import asyncio
import contextlib
import ipaddress
import logging
import secrets
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path
from uuid import UUID
from zoneinfo import ZoneInfo

import httpx
from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from jinja2 import Environment, FileSystemLoader, select_autoescape

from .config import Settings
from .maintenance import backup
from .providers import KNOWLEDGE_VERSION, PROMPT_VERSION, MODEL_UNAVAILABLE, MODEL_REFUSAL, MANUAL_DRAFT_REPLY, OpenRouter, ProviderFailure, Telegram, claims_draft_change, validate_answer, render_answer
from .schemas import DraftInput, MessageInput, PreviewInput, SubmitInput
from .security import password_matches
from .store import Rejected, Store
from .tracing import Tracing
from .task_memory import update_task

COOKIE = "holkins_assistant"
API = "/api/assistant/v1"
logger = logging.getLogger("holkins_ai")


class BodyTooLarge(Exception):
    pass


class BodyLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        size = 0

        async def limited():
            nonlocal size
            event = await receive()
            size += len(event.get("body", b""))
            if size > 8192:
                raise BodyTooLarge()
            return event
        try:
            await self.app(scope, limited, send)
        except BodyTooLarge:
            await JSONResponse({"code": "too_large", "message": "Сообщение слишком большое."}, status_code=413)(scope, receive, send)


async def deliver_once(store, telegram):
    lead = store.claim_delivery()
    if not lead:
        return False
    try:
        status, code, delay, message_id = await telegram.deliver(lead)
    except asyncio.CancelledError:
        store.finish_delivery(lead["id"], "unknown", "worker_interrupted")
        raise
    except Exception:
        status, code, delay, message_id = "unknown", "worker_error", 0, None
    if status == "retry" and lead["attempts"] >= 3:
        status = "failed"
    store.finish_delivery(lead["id"], status, code, delay, message_id)
    return True


def create_app(settings=None, provider_factory=None, telegram_factory=None):
    settings = settings or Settings.from_env()
    store = Store(settings)
    # HTTP client INFO messages contain the Telegram token in the request URL.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)

    @asynccontextmanager
    async def lifespan(app):
        app.state.tracing = Tracing(settings, store.privacy)
        store.recover()
        store.cleanup()
        async with (
            httpx.AsyncClient(follow_redirects=False, trust_env=False) as client,
            httpx.AsyncClient(follow_redirects=False, trust_env=False, proxy=settings.model_proxy or None) as model_client,
        ):
            app.state.provider = provider_factory(settings, model_client) if provider_factory else OpenRouter(settings, model_client) if settings.openrouter_key else None
            app.state.telegram = telegram_factory(settings, client) if telegram_factory else Telegram(settings, client) if settings.telegram_token and settings.telegram_chat_id else None
            app.state.semaphore = asyncio.Semaphore(4)

            async def worker():
                with store.connect() as db:
                    previous = db.execute("SELECT value FROM metadata WHERE key='last_backup'").fetchone()
                last_cleanup = float(previous[0]) if previous else 0
                next_maintenance = last_cleanup + 86400
                while True:
                    try:
                        if app.state.telegram:
                            await deliver_once(store, app.state.telegram)
                        if store.clock() >= next_maintenance:
                            next_maintenance = store.clock() + 3600
                            store.cleanup()
                            await asyncio.to_thread(backup, store, settings.database.parent / "backups")
                            last_cleanup = store.clock()
                            next_maintenance = last_cleanup + 86400
                            with store.transaction() as db:
                                db.execute("INSERT OR REPLACE INTO metadata VALUES ('last_backup',?)", (str(last_cleanup),))
                    except Exception as exc:
                        logger.warning("worker_failure type=%s", type(exc).__name__)
                    await asyncio.sleep(3)
            task = asyncio.create_task(worker()) if settings.workers_enabled else None
            try:
                yield
            finally:
                if task:
                    task.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await task
                await asyncio.to_thread(app.state.tracing.flush)

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.store = store
    app.add_middleware(BodyLimit)

    @app.middleware("http")
    async def headers(request, call_next):
        response = await call_next(request)
        if request.url.path.startswith((API, "/assistant-admin", "/healthz")):
            response.headers.update({"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "X-Robots-Tag": "noindex, nofollow, noimageindex", "Referrer-Policy": "no-referrer", "Content-Security-Policy": "default-src 'self'; style-src 'self'; script-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"})
        return response

    @app.exception_handler(Rejected)
    async def rejected(request, exc):
        return JSONResponse({"code": exc.code, "message": exc.message}, status_code=exc.status, headers={"Retry-After": "60"} if exc.status == 429 else None)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        # Do not echo a contact, password or other submitted value in error output.
        return JSONResponse({"code": "validation", "message": "Проверьте заполненные поля и длину сообщения."}, status_code=422)

    def ip_hash(request):
        address = request.headers.get("x-real-ip", "") if settings.trust_proxy else request.client.host if request.client else "unknown"
        try:
            address = str(ipaddress.ip_address(address))
        except ValueError:
            address = "unknown"
        return store.privacy.digest("ip:" + address)

    def origin(request):
        if request.headers.get("origin") not in settings.origins:
            raise Rejected("origin", "Запрос должен быть отправлен с сайта Holkins.", 403)

    def session(request: Request):
        row = store.authenticate(request.cookies.get(COOKIE))
        if request.method not in ("GET", "HEAD"):
            origin(request)
            expected = store.privacy.digest("csrf:" + request.cookies[COOKIE])
            if not secrets.compare_digest(request.headers.get("x-csrf-token", ""), expected):
                raise Rejected("csrf", "Обновите диалог перед отправкой.", 403)
        return row

    @app.get("/healthz")
    async def health():
        with store.connect() as db:
            db.execute("SELECT 1").fetchone()
        return {"status": "ok"}

    @app.post(API + "/session")
    async def start(request: Request):
        origin(request)
        token = request.cookies.get(COOKIE)
        try:
            sid = store.authenticate(token)["id"]
        except Rejected:
            sid, token = store.new_session(ip_hash(request))
        response = JSONResponse({"state": store.state(sid), "csrf": store.privacy.digest("csrf:" + token), "model_available": bool(app.state.provider)})
        response.set_cookie(COOKIE, token, max_age=settings.session_max_seconds, secure=settings.secure_cookies, httponly=True, samesite="strict", path=API)
        return response

    @app.get(API + "/session")
    async def get_session(row=Depends(session)):
        return {"state": store.state(row["id"])}

    @app.post(API + "/session/new")
    async def next_session(request: Request, row=Depends(session)):
        sid, token = store.next_session(row["id"], ip_hash(request))
        response = JSONResponse({"state": store.state(sid), "csrf": store.privacy.digest("csrf:" + token)})
        response.set_cookie(COOKIE, token, max_age=settings.session_max_seconds, secure=settings.secure_cookies, httponly=True, samesite="strict", path=API)
        return response

    async def model_turn(sid, identity, state, trace):
        provider = app.state.provider
        if not provider:
            return None, "model_unavailable"
        if app.state.semaphore.locked():
            return None, "busy"
        async with app.state.semaphore:
            try:
                payload, maximum = provider.build(state)
                async with asyncio.timeout(35):
                    for attempt in range(2):
                        call_id = store.reserve(sid, identity, maximum, first_attempt=attempt == 0, knowledge_version=KNOWLEDGE_VERSION, prompt_version=PROMPT_VERSION, payload=payload)
                        with trace.generation(call_id, payload, attempt + 1) as generation:
                            start_time = time.monotonic()
                            try:
                                result = await provider.complete(payload)
                                generation.completion(result)
                            except ProviderFailure as exc:
                                generation.failure(exc.code)
                                store.settle(call_id, 0 if exc.known_zero else None, error_code=exc.code, latency_ms=int((time.monotonic() - start_time) * 1000))
                                if not exc.retryable or not exc.known_zero or attempt:
                                    return None, exc.code
                                await asyncio.sleep(0.5)
                                continue
                            except BaseException:
                                generation.failure("interrupted")
                                store.settle(call_id, error_code="interrupted", latency_ms=int((time.monotonic() - start_time) * 1000))
                                raise
                            store.settle(call_id, result.cost, prompt_tokens=result.prompt_tokens, completion_tokens=result.completion_tokens, latency_ms=int((time.monotonic() - start_time) * 1000), error_code="provider_refusal" if result.refusal else None)
                            if result.refusal:
                                generation.failure("provider_refusal")
                                store.record_response(call_id, result)
                                return None, "provider_refusal"
                            try:
                                answer = validate_answer(result.content, state)
                                store.record_response(call_id, result)
                                return answer, None
                            except (ValueError, TypeError, ArithmeticError) as exc:
                                # Validation failures are distinct from provider failures;
                                # the paid response is retained, encrypted, for review.
                                error = str(exc) if str(exc) in ("unknown_source", "false_delivery_claim", "unsupported_degree", "ambiguous_degree", "unpublished_timing", "unsupported_price", "invalid_question_count", "invalid_clear", "unconfirmed_draft_change", "unknown_offer", "task_invalid_evidence", "task_invalid_operation", "task_stale_correction", "task_unknown_constraint", "task_clear_without_request", "task_unstated_uncertainty", "task_unconfirmed_removal") else "invalid_schema"
                                generation.failure(error)
                                store.record_response(call_id, result, error)
                                if attempt:
                                    return None, "invalid_answer"
                                details = ""
                                if hasattr(exc, "errors"):
                                    details = "; ".join(".".join(map(str, e["loc"])) + ":" + e["type"] for e in exc.errors(include_input=False)[:5])
                                payload, maximum = provider.repair(payload, result.content, error + (": " + details if details else ""))
                return None, "invalid_answer"
            except Rejected as exc:
                return None, exc.code
            except ProviderFailure as exc:
                return None, exc.code
            except TimeoutError:
                return None, "timeout"

    @app.post(API + "/messages")
    async def message(data: MessageInput, request: Request, row=Depends(session)):
        sid, request_id = row["id"], str(data.request_id)
        store.record_consent(sid, request.headers.get('X-Holkins-Consent'), 'chat_send')
        cached = store.begin_message(sid, data)
        if cached:
            return cached
        state = store.state(sid)
        with app.state.tracing.turn(sid, request_id, data.text, data.kind, state) as trace:
            def finish(reply, **kwargs):
                result = store.finish_message(sid, request_id, reply, **kwargs)
                trace.output(result["state"]["messages"][-1]["text"], mode=result["state"]["mode"], offer_available=result["state"]["offer_available"], code=kwargs.get("code"))
                if kwargs.get("code"):
                    trace.failure(kwargs["code"])
                return result
            try:
                if data.kind == "continue_dialogue":
                    return finish("Продолжим. Что ещё хотите обсудить?", mode="consult", continue_dialogue=True)
                if data.kind in ("start_ready", "start_similar"):
                    question = "Опишите своими словами, что вам нужно. Я помогу подготовить заявку в Holkins." if data.kind == "start_ready" else "Для какого бизнеса и какой задачи вам нужен агент? Опишите своими словами — я подготовлю заявку в Holkins."
                    return finish(question, mode="ready")
                if data.kind == "start_help":
                    if len(state["messages"]) == 1:
                        return finish("Расскажите, чем занимаетесь — помогу прикинуть, где автоматизация могла бы быть полезна.", mode="consult", clarify=True)
                answer, code = await model_turn(sid, ip_hash(request), state, trace)
                if not answer:
                    return finish(MODEL_REFUSAL if code == "provider_refusal" else MODEL_UNAVAILABLE, mode="consult", code=code)
                description = "" if answer.clear_description else answer.description or None
                return finish(render_answer(answer), client_task=update_task(state, answer.task_updates, answer.clear_description).model_dump(), description=description, draft_conflict_reply=MANUAL_DRAFT_REPLY if answer.clear_description or claims_draft_change(answer.reply) else None, mode="consult", clarify=answer.action == "clarify", offer=answer.action == "review")
            except asyncio.CancelledError:
                finish("Ответ прервался. Описание заявки сохранено; можно продолжить позже.", code="interrupted")
                raise
            except Exception as exc:
                logger.warning("message_failure type=%s", type(exc).__name__)
                return finish(MODEL_UNAVAILABLE, code="unavailable")

    @app.patch(API + "/draft")
    async def draft(data: DraftInput, row=Depends(session)):
        store.require_consent(row["id"])
        return {"state": store.edit_draft(row["id"], data)}

    @app.post(API + "/lead-preview")
    async def preview(data: PreviewInput, request: Request, row=Depends(session)):
        store.record_consent(row["id"], request.headers.get('X-Holkins-Consent'), 'form_checkbox')
        return store.preview(row["id"], data)

    @app.post(API + "/leads")
    async def submit(data: SubmitInput, request: Request, row=Depends(session)):
        store.require_consent(row["id"])
        return store.submit(row["id"], data, ip_hash(request))

    @app.get(API + "/leads/{lead_id}")
    async def status(lead_id: UUID, row=Depends(session)):
        return store.lead_status(row["id"], str(lead_id))

    basic = HTTPBasic(auto_error=False)

    def admin(request: Request, credentials: HTTPBasicCredentials | None = Depends(basic)):
        store.rate("admin", ip_hash(request), 30, 60)
        https = request.url.scheme == "https" or settings.trust_proxy and request.headers.get("x-forwarded-proto") == "https"
        if settings.secure_cookies and not https:
            raise Rejected("https_required", "Для входа требуется HTTPS.", 403)
        valid = credentials and secrets.compare_digest(credentials.username.encode(), settings.admin_username.encode()) and password_matches(credentials.password, settings.admin_password_hash)
        if not valid:
            store.rate("admin_failure", ip_hash(request), 5, 60)
            from fastapi import HTTPException
            raise HTTPException(401, "Требуется вход владельца", headers={"WWW-Authenticate": 'Basic realm="Holkins AI", charset="UTF-8"'})

    templates = Environment(loader=FileSystemLoader(Path(__file__).parent / "templates"), autoescape=select_autoescape(["html"]))
    templates.filters["money"] = lambda x: f"${(x or 0) / 1000000:.6f}"
    templates.filters["date"] = lambda x: datetime.fromtimestamp(x, ZoneInfo("Europe/Moscow")).strftime("%d.%m.%Y %H:%M")

    @app.get("/assistant-admin/", response_class=HTMLResponse, dependencies=[Depends(admin)])
    async def archive(date_from: str = "", date_to: str = "", has_lead: bool = False, page: int = 0):
        if not 0 <= page <= 10000:
            raise Rejected("validation", "Некорректная страница.", 422)
        try:
            since = datetime.strptime(date_from, "%Y-%m-%d").replace(tzinfo=ZoneInfo("Europe/Moscow")).timestamp() if date_from else 0
            until = (datetime.strptime(date_to, "%Y-%m-%d").replace(tzinfo=ZoneInfo("Europe/Moscow")) + timedelta(days=1)).timestamp() if date_to else 1e20
        except ValueError as exc:
            raise Rejected("validation", "Проверьте даты.", 422) from exc
        return templates.get_template("admin.html").render(rows=store.admin_list(since, until, has_lead, page), usage=store.usage(), page=page, date_from=date_from, date_to=date_to, has_lead=has_lead, model=bool(app.state.provider), telegram=bool(app.state.telegram), knowledge_version=KNOWLEDGE_VERSION, settings=settings)

    @app.get("/assistant-admin/conversations/{sid}", response_class=HTMLResponse, dependencies=[Depends(admin)])
    async def conversation(sid: UUID):
        return templates.get_template("conversation.html").render(detail=store.admin_detail(str(sid)), sid=sid)

    return app
