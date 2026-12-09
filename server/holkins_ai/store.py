import json
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

from .config import Settings
from .security import Privacy
from .schemas import ClientTask
from .privacy import CONSENT_VERSION, CONSENT_SHA256, POLICY_SHA256


class Rejected(Exception):
    def __init__(self, code, message, status=409):
        self.code, self.message, self.status = code, message, status


def periods(now):
    date = datetime.fromtimestamp(now, ZoneInfo("Europe/Moscow"))
    return date.strftime("%Y-%m-%d"), date.strftime("%Y-%m")


class Store:
    def __init__(self, settings: Settings, clock=time.time):
        self.settings, self.clock = settings, clock
        self.privacy = Privacy(settings.encryption_key)
        settings.database.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.migrate()
        os.chmod(settings.database, 0o600)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.settings.database, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA secure_delete=ON")
        try:
            yield db
        finally:
            db.close()

    @contextmanager
    def transaction(self):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
                db.commit()
            except BaseException:
                db.rollback()
                raise

    def migrate(self):
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY)")
            db.commit()
        for file in sorted((Path(__file__).parent / "migrations").glob("*.sql")):
            version = int(file.stem.split("_")[0])
            with self.transaction() as db:
                if db.execute("SELECT 1 FROM schema_migrations WHERE version=?", (version,)).fetchone():
                    continue
                for statement in file.read_text().split(";"):
                    if statement.strip():
                        db.execute(statement)
                db.execute("INSERT INTO schema_migrations VALUES (?)", (version,))

    def pack(self, value):
        return self.privacy.encrypt(json.dumps(value, ensure_ascii=False))

    def unpack(self, value):
        return json.loads(self.privacy.decrypt(value))

    def record_consent(self, sid, version, method):
        if version != CONSENT_VERSION or method not in ('chat_send', 'form_checkbox'):
            raise Rejected('consent_required', 'Ознакомьтесь с согласием и политикой обработки данных. Если страница открыта давно, обновите её перед отправкой.', 422)
        now = self.clock()
        receipt = self.pack({'version': version, 'policy_sha256': POLICY_SHA256,
                             'consent_sha256': CONSENT_SHA256, 'method': method, 'accepted_at': now})
        with self.transaction() as db:
            db.execute('INSERT OR IGNORE INTO privacy_consents VALUES (?,?,?,?,?)',
                       (sid, version, method, receipt, now))

    def require_consent(self, sid):
        with self.connect() as db:
            present = db.execute('SELECT 1 FROM privacy_consents WHERE session_id=? AND version=?',
                                 (sid, CONSENT_VERSION)).fetchone()
        if not present:
            raise Rejected('consent_required', 'Подтвердите согласие на обработку данных в форме заявки.', 422)

    def _rate(self, db, scope, identity, limit, window):
        now = self.clock()
        count = db.execute("SELECT count(*) FROM rate_events WHERE scope=? AND identity=? AND created_at>?", (scope, identity, now - window)).fetchone()[0]
        if count >= limit:
            raise Rejected("rate_limit", "Слишком много запросов. Попробуйте немного позже.", 429)
        db.execute("INSERT INTO rate_events VALUES (?,?,?)", (scope, identity, now))

    def rate(self, scope, identity, limit, window):
        with self.transaction() as db:
            self._rate(db, scope, identity, limit, window)

    def new_session(self, ip_hash):
        self.capacity()
        with self.transaction() as db:
            return self._new_session(db, ip_hash)

    def _new_session(self, db, ip_hash):
        token, sid, now = secrets.token_urlsafe(32), str(uuid4()), self.clock()
        self._rate(db, "session_ip", ip_hash, 20, 3600)
        self._rate(db, "session_total", "all", 1000, 86400)
        db.execute("INSERT INTO sessions(id,token_hash,created_at,active_at,draft_enc) VALUES (?,?,?,?,?)", (sid, self.privacy.digest(token), now, now, self.pack("")))
        return sid, token

    def next_session(self, sid, ip_hash):
        self.capacity()
        with self.transaction() as db:
            existing = db.execute("SELECT * FROM session_successors WHERE session_id=?", (sid,)).fetchone()
            if existing:
                return existing["successor_id"], self.unpack(existing["token_enc"])
            if not db.execute("SELECT 1 FROM leads WHERE session_id=?", (sid,)).fetchone():
                raise Rejected("not_submitted", "Сначала завершите текущую заявку.")
            row = db.execute("SELECT pending_request FROM sessions WHERE id=?", (sid,)).fetchone()
            if row["pending_request"]:
                raise Rejected("busy", "Дождитесь ответа на предыдущее сообщение.")
            successor, token = self._new_session(db, ip_hash)
            db.execute("INSERT INTO session_successors VALUES (?,?,?)", (sid, successor, self.pack(token)))
            return successor, token

    def authenticate(self, token):
        if not token or len(token) > 100:
            raise Rejected("session_expired", "Начните новый диалог: эта сессия завершена.", 401)
        with self.connect() as db:
            row = db.execute("SELECT * FROM sessions WHERE token_hash=?", (self.privacy.digest(token),)).fetchone()
        now = self.clock()
        if not row or now - row["active_at"] > self.settings.session_idle_seconds or now - row["created_at"] > self.settings.session_max_seconds:
            raise Rejected("session_expired", "Начните новый диалог: эта сессия завершена.", 401)
        return dict(row)

    def _state(self, db, sid):
        row = db.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()
        messages = db.execute("SELECT id,request_id,role,body_enc,created_at FROM messages WHERE session_id=? ORDER BY id", (sid,)).fetchall()
        lead = db.execute("SELECT l.id,o.status FROM leads l JOIN outbox o ON o.lead_id=l.id WHERE session_id=?", (sid,)).fetchone()
        return {
            "session_id": sid, "revision": row["revision"], "mode": row["mode"], "clarifications": row["clarifications"],
            "description": self.unpack(row["draft_enc"]), "pending": bool(row["pending_request"]),
            "offer_available": bool(row["offer_available"]) and not lead,
            "offer_cooldown": row["offer_cooldown"],
            "manual_draft": bool(row["manual_draft"]),
            "client_task": self.unpack(row["client_task_enc"]) if row["client_task_enc"] else ClientTask().model_dump(),
            "messages": [{"id": m["id"], "request_id": m["request_id"], "role": m["role"], "text": self.unpack(m["body_enc"])} for m in messages],
            "lead": dict(lead) if lead else None,
        }

    def state(self, sid):
        with self.connect() as db:
            return self._state(db, sid)

    def begin_message(self, sid, data):
        self.capacity()
        request_id, now = str(data.request_id), self.clock()
        payload_hash = self.privacy.digest(data.model_dump_json())
        with self.transaction() as db:
            existing = db.execute("SELECT * FROM requests WHERE session_id=? AND id=?", (sid, request_id)).fetchone()
            if existing:
                if existing["payload_hash"] != payload_hash:
                    raise Rejected("request_conflict", "Этот запрос уже использован с другим содержимым.")
                cached = self.unpack(existing["response_enc"]) if existing["response_enc"] else {"pending": True}
                return {**cached, "state": self._state(db, sid)}
            row = db.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()
            if row["pending_request"]:
                raise Rejected("busy", "Дождитесь ответа на предыдущее сообщение.")
            if row["revision"] != data.expected_revision:
                raise Rejected("revision_conflict", "Диалог изменился. Обновите его перед отправкой.")
            if db.execute("SELECT count(*) FROM requests WHERE session_id=?", (sid,)).fetchone()[0] >= 60:
                raise Rejected("conversation_limit", "Диалог достиг лимита. Можно отправить заявку или написать в Holkins.", 429)
            self._rate(db, "message", sid, 6, 60)
            self._rate(db, "message_total", "all", 5000, 86400)
            db.execute("INSERT INTO requests VALUES (?,?,?,?,?,?)", (sid, request_id, payload_hash, "pending", None, now))
            db.execute("INSERT INTO messages(session_id,request_id,role,body_enc,created_at) VALUES (?,?,?,?,?)", (sid, request_id, "user", self.pack(data.text), now))
            db.execute("UPDATE sessions SET pending_request=?,revision=revision+1,active_at=? WHERE id=?", (request_id, now, sid))
            if data.kind == "message" and row["offer_available"]:
                db.execute("UPDATE sessions SET offer_available=0,offer_cooldown=2 WHERE id=?", (sid,))
        return None

    def finish_message(self, sid, request_id, reply, *, description=None, mode=None, clarify=False, code=None, offer=False, continue_dialogue=False, draft_conflict_reply=None, client_task=None):
        with self.transaction() as db:
            row = db.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()
            if not row or row["pending_request"] != request_id:
                raise Rejected("stale_response", "Ответ относится к уже завершённому запросу.")
            if client_task is not None and not (row["manual_draft"] and description == ""):
                task = ClientTask.model_validate(client_task)
                db.execute("UPDATE sessions SET client_task_enc=? WHERE id=?", (self.pack(task.model_dump()), sid))
            if description is not None and not row["manual_draft"]:
                db.execute("UPDATE sessions SET draft_enc=? WHERE id=?", (self.pack(description), sid))
            elif row["manual_draft"] and draft_conflict_reply:
                # The visitor may edit the form while a model response is pending.
                reply, offer, clarify = draft_conflict_reply, False, False
            db.execute("INSERT INTO messages(session_id,request_id,role,body_enc,created_at) VALUES (?,?,?,?,?)", (sid, request_id, "assistant", self.pack(reply), self.clock()))
            db.execute("UPDATE sessions SET pending_request=NULL,revision=revision+1,mode=?,clarifications=clarifications+?,active_at=? WHERE id=?", (mode or row["mode"], int(clarify), self.clock(), sid))
            # The visitor's choice survives reloads. Two subsequent replies
            # cannot immediately repeat the invitation they just declined.
            cooldown = 2 if continue_dialogue else max(0, row["offer_cooldown"] - 1)
            available = bool(offer and not row["offer_cooldown"] and not continue_dialogue)
            db.execute("UPDATE sessions SET offer_available=?,offer_cooldown=? WHERE id=?", (int(available), cooldown, sid))
            result = {"state": self._state(db, sid), "code": code}
            db.execute("UPDATE requests SET status='complete',response_enc=? WHERE session_id=? AND id=?", (self.pack({"code": code}), sid, request_id))
            return result

    def edit_draft(self, sid, data):
        with self.transaction() as db:
            row = db.execute("SELECT revision FROM sessions WHERE id=?", (sid,)).fetchone()
            if row[0] != data.expected_revision:
                raise Rejected("revision_conflict", "Описание изменилось. Проверьте актуальную версию.")
            if db.execute("SELECT 1 FROM leads WHERE session_id=?", (sid,)).fetchone():
                raise Rejected("already_submitted", "Заявка уже принята; её отправленная версия сохранена.")
            db.execute("UPDATE sessions SET draft_enc=?,manual_draft=1,revision=revision+1,active_at=? WHERE id=?", (self.pack(data.description), self.clock(), sid))
            return self._state(db, sid)

    def preview(self, sid, data):
        self.capacity()
        preview_id, now = str(uuid4()), self.clock()
        with self.transaction() as db:
            row = db.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()
            if row["revision"] != data.expected_revision or row["pending_request"]:
                raise Rejected("revision_conflict", "Дождитесь ответа и проверьте актуальную заявку.")
            if db.execute("SELECT 1 FROM leads WHERE session_id=?", (sid,)).fetchone():
                raise Rejected("already_submitted", "Заявка уже принята.")
            self._rate(db, "preview", sid, 12, 3600)
            payload = data.model_dump(exclude={"expected_revision"})
            db.execute("UPDATE sessions SET draft_enc=?,manual_draft=1,revision=revision+1,active_at=? WHERE id=?", (self.pack(data.description), now, sid))
            revision = row["revision"] + 1
            db.execute("INSERT INTO previews VALUES (?,?,?,?,?)", (preview_id, sid, revision, self.pack(payload), now))
            return {"preview_id": preview_id, "revision": revision, "payload": payload, "recipient": "Holkins"}

    def submit(self, sid, data, ip_hash):
        with self.transaction() as db:
            existing = db.execute("SELECT l.*,o.status FROM leads l JOIN outbox o ON o.lead_id=l.id WHERE session_id=?", (sid,)).fetchone()
            if existing:
                if existing["preview_id"] != str(data.preview_id) or existing["request_id"] != str(data.request_id):
                    raise Rejected("already_submitted", "Заявка уже принята. Её статус доступен в диалоге.")
                return {"id": existing["id"], "status": existing["status"]}
            preview = db.execute("SELECT * FROM previews WHERE id=? AND session_id=?", (str(data.preview_id), sid)).fetchone()
            row = db.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()
            if not preview or self.clock() - preview["created_at"] > 900 or row["revision"] != preview["revision"] or row["pending_request"]:
                raise Rejected("preview_expired", "Перед отправкой ещё раз проверьте заявку.")
            self._rate(db, "lead_ip", ip_hash, 10, 3600)
            self._rate(db, "lead_total", "all", 200, 86400)
            lead_id = str(uuid4())
            db.execute("INSERT INTO leads VALUES (?,?,?,?,?,?)", (lead_id, sid, str(data.request_id), str(data.preview_id), preview["payload_enc"], self.clock()))
            db.execute("INSERT INTO outbox(lead_id,next_at) VALUES (?,?)", (lead_id, self.clock()))
            db.execute("UPDATE sessions SET revision=revision+1,active_at=? WHERE id=?", (self.clock(), sid))
            return {"id": lead_id, "status": "queued"}

    def lead_status(self, sid, lead_id):
        with self.connect() as db:
            row = db.execute("SELECT l.id,o.status FROM leads l JOIN outbox o ON o.lead_id=l.id WHERE l.id=? AND l.session_id=?", (lead_id, sid)).fetchone()
            if not row:
                raise Rejected("not_found", "Заявка не найдена.", 404)
            return dict(row)

    def reserve(self, sid, ip_hash, maximum, first_attempt, knowledge_version="unknown", prompt_version="unknown", payload=None):
        now, call_id = self.clock(), str(uuid4())
        day, month = periods(now)
        with self.transaction() as db:
            hold = db.execute("SELECT value FROM metadata WHERE key='restore_hold_month'").fetchone()
            if hold and hold[0] == month:
                raise Rejected("budget_limit", "Консультант временно недоступен. Можно отправить заявку.", 429)
            if db.execute("SELECT 1 FROM metadata WHERE key='cost_circuit' AND value='closed'").fetchone():
                raise Rejected("budget_limit", "Консультант временно недоступен. Можно отправить заявку без него.", 429)
            row = db.execute("SELECT model_turns FROM sessions WHERE id=?", (sid,)).fetchone()
            if first_attempt and row[0] >= 20:
                raise Rejected("budget_limit", "Достигнут лимит диалога. Можно отправить заявку.", 429)
            checks = [("day=?", day, self.settings.daily_micros), ("month=?", month, self.settings.monthly_micros), ("session_id=?", sid, self.settings.session_micros)]
            if self.settings.total_micros is not None:
                checks.append(("1=?", 1, self.settings.total_micros))
            for clause, value, limit in checks:
                used = db.execute("SELECT coalesce(sum(coalesce(billed_micros,reserved_micros)),0) FROM llm_calls WHERE " + clause, (value,)).fetchone()[0]
                if used + maximum > limit:
                    raise Rejected("budget_limit", "Лимит консультаций достигнут. Форма заявки и Telegram доступны.", 429)
            if db.execute("SELECT count(*) FROM llm_calls WHERE ip_hash=? AND day=?", (ip_hash, day)).fetchone()[0] >= 100:
                raise Rejected("budget_limit", "Достигнут дневной лимит консультаций. Можно отправить заявку.", 429)
            db.execute("INSERT INTO llm_calls(id,session_id,ip_hash,day,month,created_at,reserved_micros,model,knowledge_version,prompt_version) VALUES (?,?,?,?,?,?,?,?,?,?)", (call_id, sid, ip_hash, day, month, now, maximum, self.settings.model, knowledge_version, prompt_version))
            if payload is not None:
                db.execute("INSERT INTO call_traces(call_id,session_id,request_enc) VALUES (?,?,?)", (call_id, sid, self.pack(payload)))
            if first_attempt:
                db.execute("UPDATE sessions SET model_turns=model_turns+1 WHERE id=?", (sid,))
        return call_id

    def record_response(self, call_id, completion, validation_error=None):
        with self.transaction() as db:
            db.execute("UPDATE llm_calls SET provider=?,provider_request_id=?,validation_error=? WHERE id=?", (completion.provider, completion.request_id, validation_error, call_id))
            db.execute("UPDATE call_traces SET response_enc=? WHERE call_id=?", (self.pack(completion.content), call_id))

    def settle(self, call_id, cost=None, *, prompt_tokens=None, completion_tokens=None, latency_ms=None, error_code=None):
        with self.transaction() as db:
            reserved = db.execute("SELECT reserved_micros FROM llm_calls WHERE id=?", (call_id,)).fetchone()[0]
            if cost is not None and cost > reserved:
                db.execute("INSERT OR REPLACE INTO metadata VALUES ('cost_circuit','closed')")
            db.execute("UPDATE llm_calls SET billed_micros=?,status=?,prompt_tokens=?,completion_tokens=?,latency_ms=?,error_code=? WHERE id=?", (cost, "settled" if cost is not None else "unknown", prompt_tokens, completion_tokens, latency_ms, error_code, call_id))

    def claim_delivery(self):
        with self.transaction() as db:
            row = db.execute("SELECT l.*,o.attempts FROM outbox o JOIN leads l ON l.id=o.lead_id WHERE o.status IN ('queued','retry') AND o.next_at<=? ORDER BY l.created_at LIMIT 1", (self.clock(),)).fetchone()
            if not row:
                return None
            db.execute("UPDATE outbox SET status='sending',attempts=attempts+1 WHERE lead_id=?", (row["id"],))
            result = dict(row)
            result["payload"] = self.unpack(row["payload_enc"])
            result["attempts"] += 1
            return result

    def finish_delivery(self, lead_id, status, code=None, retry_after=0, message_id=None):
        with self.transaction() as db:
            db.execute("UPDATE outbox SET status=?,error_code=?,next_at=?,telegram_message_id=? WHERE lead_id=?", (status, code, self.clock() + retry_after, message_id, lead_id))

    def recover(self):
        # A process may have died after the remote service accepted an operation.
        # We retain charges and do not repeat externally ambiguous operations.
        with self.transaction() as db:
            db.execute("UPDATE outbox SET status='unknown',error_code='process_interrupted' WHERE status='sending'")
            db.execute("UPDATE llm_calls SET status='unknown',error_code='process_interrupted' WHERE status='reserved'")
            rows = db.execute("SELECT id,pending_request FROM sessions WHERE pending_request IS NOT NULL").fetchall()
        for row in rows:
            self.finish_message(row["id"], row["pending_request"], "Ответ прервался. Можно продолжить разговор или отправить заявку.", code="interrupted")

    def cleanup(self):
        with self.transaction() as db:
            count = db.execute("DELETE FROM sessions WHERE active_at<? AND pending_request IS NULL", (self.clock() - self.settings.retention_days * 86400,)).rowcount
            db.execute("DELETE FROM previews WHERE created_at<?", (self.clock() - 86400,))
            db.execute("DELETE FROM rate_events WHERE created_at<?", (self.clock() - 86400,))
            # Accounting metadata survives transcript deletion and covers current budgets.
            if self.settings.total_micros is None:
                db.execute("DELETE FROM llm_calls WHERE created_at<?", (self.clock() - 365 * 86400,))
        with self.connect() as db:
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        return count

    def capacity(self):
        files = [self.settings.database, Path(str(self.settings.database) + "-wal")]
        size = sum(file.stat().st_size for file in files if file.exists())
        stat = os.statvfs(self.settings.database.parent)
        if size > 128 * 1024 * 1024 or stat.f_bavail * stat.f_frsize < 256 * 1024 * 1024:
            raise Rejected("storage_limit", "Сервис временно недоступен. Напишите в Holkins через MAX или email.", 503)

    def admin_list(self, since=0, until=1e20, has_lead=False, page=0):
        with self.connect() as db:
            return [dict(r) for r in db.execute("SELECT s.id,s.created_at,s.active_at,l.id AS lead_id,o.status,(SELECT count(*) FROM messages m WHERE m.session_id=s.id) AS messages,(SELECT coalesce(sum(coalesce(billed_micros,reserved_micros)),0) FROM llm_calls c WHERE c.session_id=s.id) AS cost FROM sessions s LEFT JOIN leads l ON l.session_id=s.id LEFT JOIN outbox o ON o.lead_id=l.id WHERE s.active_at>=? AND s.active_at<? AND (?=0 OR l.id IS NOT NULL) ORDER BY s.active_at DESC LIMIT 50 OFFSET ?", (since, until, int(has_lead), page * 50))]

    def admin_detail(self, sid):
        with self.connect() as db:
            if not db.execute("SELECT 1 FROM sessions WHERE id=?", (sid,)).fetchone():
                raise Rejected("not_found", "Диалог не найден.", 404)
            result = self._state(db, sid)
            lead = db.execute("SELECT l.*,o.status,o.error_code,o.attempts FROM leads l JOIN outbox o ON o.lead_id=l.id WHERE session_id=?", (sid,)).fetchone()
            result["submitted"] = self.unpack(lead["payload_enc"]) if lead else None
            result["delivery"] = {k: lead[k] for k in ("status", "error_code", "attempts")} if lead else None
            result["calls"] = [dict(r) for r in db.execute("SELECT * FROM llm_calls WHERE session_id=? ORDER BY created_at", (sid,))]
            for call in result["calls"]:
                trace = db.execute("SELECT request_enc,response_enc FROM call_traces WHERE call_id=?", (call["id"],)).fetchone()
                call["request"] = self.unpack(trace["request_enc"]) if trace else None
                call["response"] = self.unpack(trace["response_enc"]) if trace and trace["response_enc"] else None
            return result

    def usage(self):
        day, month = periods(self.clock())
        with self.connect() as db:
            result = {}
            for key, period in (("day", day), ("month", month)):
                row = db.execute(f"SELECT coalesce(sum(billed_micros),0),coalesce(sum(CASE WHEN billed_micros IS NULL THEN reserved_micros ELSE 0 END),0) FROM llm_calls WHERE {key}=?", (period,)).fetchone()
                result[key] = {"spent": row[0], "reserved": row[1]}
            return result
