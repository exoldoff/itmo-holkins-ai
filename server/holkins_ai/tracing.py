"""Explicit, fail-open tracing; never capture request headers or function arguments."""
import hashlib
import logging
import os
import ssl
from contextlib import contextmanager, nullcontext

from .providers import KNOWLEDGE_VERSION, PROMPT_VERSION
from .security import redact

logger = logging.getLogger("holkins_ai")


def trace_id(session_id, request_id):
    return hashlib.sha256(f"holkins:{session_id}:{request_id}".encode()).hexdigest()[:32]


def scrub(value):
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, dict):
        return {key: scrub(item) for key, item in value.items()}
    if isinstance(value, list):
        return [scrub(item) for item in value]
    return value


def mask_spans(*, params):
    from langfuse.types import MaskOtelSpansResult, OtelSpanPatch
    patches = {}
    for identifier, span in params.spans.items():
        changed = {}
        for key, value in span.attributes.items():
            if isinstance(value, str) and redact(value) != value:
                changed[key] = redact(value)
        if changed:
            patches[identifier] = OtelSpanPatch(set_attributes=changed)
    return MaskOtelSpansResult(span_patches=patches)


def safe_call(target, method, **kwargs):
    if target is None:
        return None
    try:
        return getattr(target, method)(**kwargs)
    except Exception:
        # Exception text can contain provider payloads or credentials.
        logger.warning("tracing_unavailable operation=%s", method)
        return None


class Observation:
    def __init__(self, node=None, content=False):
        self.node, self.content = node, content

    def update(self, **kwargs):
        safe_call(self.node, "update", **scrub(kwargs))

    def output(self, text, **metadata):
        self.update(output=redact(text) if self.content else "[content disabled]", metadata=metadata)

    def failure(self, code):
        self.update(level="ERROR", status_message=code)

    def end(self):
        safe_call(self.node, "end")

    @contextmanager
    def generation(self, call_id, payload, attempt):
        node = safe_call(self.node, "start_observation", name="generate-response", as_type="generation",
                         model=payload["model"], version=PROMPT_VERSION,
                         input=scrub(payload["messages"]) if self.content else "[content disabled]",
                         model_parameters={k: payload[k] for k in ("temperature", "max_tokens") if k in payload},
                         metadata={"call_id": call_id, "attempt": attempt, "knowledge_version": KNOWLEDGE_VERSION,
                                   "reasoning": payload.get("reasoning"), "provider_policy": payload["provider"]})
        observation = Observation(node, self.content)
        try:
            yield observation
        finally:
            observation.end()

    def completion(self, result):
        usage = {k: v for k, v in {"input": result.prompt_tokens, "output": result.completion_tokens}.items() if v is not None}
        self.update(output=scrub(result.content) if self.content else "[content disabled]",
                    usage_details=usage, cost_details={"total": result.cost / 1_000_000} if result.cost is not None else None,
                    metadata={"provider": result.provider, "provider_request_id": result.request_id,
                              "cost_status": "known" if result.cost is not None else "unknown"})


class Tracing:
    def __init__(self, settings, privacy, client=None):
        self.settings, self.privacy, self.client = settings, privacy, client
        self.metadata = {}
        if client is None and settings.langfuse_public_key and settings.langfuse_secret_key:
            try:
                from langfuse import Langfuse
                if ssl.get_default_verify_paths().cafile is None:
                    # python.org macOS may lack system roots; still verify TLS.
                    import certifi
                    os.environ.setdefault("OTEL_EXPORTER_OTLP_TRACES_CERTIFICATE", certifi.where())
                self.client = Langfuse(public_key=settings.langfuse_public_key, secret_key=settings.langfuse_secret_key,
                                       base_url=settings.langfuse_base_url, environment=settings.trace_environment,
                                       timeout=3, sample_rate=1.0, mask_otel_spans=mask_spans)
            except Exception:
                logger.warning("tracing_unavailable operation=initialize")

    @contextmanager
    def turn(self, sid, request_id, text, kind, state):
        attributes = nullcontext()
        if self.client:
            from langfuse import propagate_attributes
            attributes = propagate_attributes(session_id=self.privacy.digest("trace-session:" + sid),
                                               tags=["holkins-ai", self.settings.trace_environment],
                                               metadata={"prompt_version": PROMPT_VERSION, "knowledge_version": KNOWLEDGE_VERSION, **self.metadata})
        with attributes:
            node = safe_call(self.client, "start_observation", name="respond-to-visitor", as_type="span",
                             trace_context={"trace_id": trace_id(sid, request_id)}, version=PROMPT_VERSION,
                             input=redact(text) if self.settings.trace_content else "[content disabled]",
                             metadata={"kind": kind, "mode": state["mode"], "offer_cooldown": state["offer_cooldown"],
                                       "content_enabled": self.settings.trace_content})
            observation = Observation(node, self.settings.trace_content)
            try:
                yield observation
            finally:
                observation.end()

    def flush(self):
        safe_call(self.client, "flush")
