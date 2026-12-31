"""Langfuse v5 observability wrapper with graceful offline/network fallback."""

from __future__ import annotations

import hashlib
import logging
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from app.core.config import get_settings
from app.core.redact import redact_dict as _base_redact_dict

logger = logging.getLogger(__name__)

_TRACE_PII_EXACT_KEYS = frozenset(
    {
        "full_name",
        "address",
        "latitude",
        "longitude",
        "lat",
        "lng",
        "exact_location",
        "transcript",
        "raw_text",
        "email",
        "mobile",
        "phone",
        "description",
        "description_scrubbed",
        "system_prompt",
        "prompt",
        "password",
        "token",
        "secret",
        "api_key",
    }
)

# Strict allowlist: ONLY the 6 core agents, the grievance pipeline root, and
# allowlisted Agent 6 tool calls may be exported to Langfuse.
ALLOWED_LANGFUSE_OBSERVATIONS = frozenset(
    {
        "grievance_pipeline",
        "agent_1.intake",
        "agent_2.policy_gate",
        "agent_3.rag_case_memory",
        "agent_4.duplicate_group",
        "agent_5.predictive_sla",
        "agent_6.action_gateway",
        "agent_6.tool",
    }
)

_MAX_TRACE_STR_LEN = 400


def _compact_trace_value(obj: Any, *, depth: int = 0) -> Any:
    """Drop empty noise and cap string/list sizes so Langfuse stores compact agent facts only."""
    if depth > 4:
        return "[TRUNCATED]"
    if isinstance(obj, str):
        return obj if len(obj) <= _MAX_TRACE_STR_LEN else f"{obj[:_MAX_TRACE_STR_LEN]}..."
    if isinstance(obj, list):
        return [_compact_trace_value(item, depth=depth + 1) for item in obj[:15]]
    if isinstance(obj, tuple):
        return [_compact_trace_value(item, depth=depth + 1) for item in obj[:15]]
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            if v is None or v == "" or v == [] or v == {}:
                continue
            out[str(k)] = _compact_trace_value(v, depth=depth + 1)
        return out
    return obj


def _hash_user_ref(raw_user_id: str | None) -> str | None:
    if not raw_user_id:
        return None
    val = str(raw_user_id).strip()
    if not val:
        return None
    if val.startswith(("agent:", "ANON-", "ANON_", "STAFF-", "uid_", "sha256:")):
        return val
    return f"uid_{hashlib.sha256(val.encode('utf-8')).hexdigest()[:12]}"


def redact_dict(data: Any) -> Any:
    """Recursively redact PII values and sensitive trace keys without mutating caller data."""
    scrubbed = _base_redact_dict(data)

    def _scrub_keys(obj: Any) -> Any:
        if isinstance(obj, list):
            return [_scrub_keys(item) for item in obj]
        if isinstance(obj, tuple):
            return tuple(_scrub_keys(item) for item in obj)
        if isinstance(obj, dict):
            cleaned: dict[str, Any] = {}
            for key, val in obj.items():
                key_l = str(key).strip().lower()
                if key_l in _TRACE_PII_EXACT_KEYS:
                    cleaned[key] = "[REDACTED_PII]"
                elif key_l == "user_id":
                    cleaned[key] = _hash_user_ref(val) if isinstance(val, str) else "[REDACTED_PII]"
                else:
                    cleaned[key] = _scrub_keys(val)
            return cleaned
        return obj

    return _scrub_keys(scrubbed)

_langfuse_client: Any = None
_langfuse_checked: bool = False
_langfuse_online: bool = False


def reset_tracing_for_tests() -> None:
    """Reset cached Langfuse client state (used by tests overriding settings)."""
    global _langfuse_client, _langfuse_checked, _langfuse_online
    _langfuse_client = None
    _langfuse_checked = False
    _langfuse_online = False


def observe_agent(
    name: str | None = None,
    *,
    as_type: str = "agent",
) -> Any:
    """No-op decorator retained for backwards compatibility.

    Langfuse observations are emitted exclusively via explicit ``trace_span(...)``
    blocks with allowlisted agent names and PII-redacted structured input/output,
    preventing empty duplicate outer wrappers and non-agent utility trace noise.
    """
    del name, as_type

    def _decorator(fn: Any) -> Any:
        return fn

    return _decorator


def record_local_span(
    db: Any,
    *,
    trace_id: str,
    name: str,
    actor: str = "AI_SYSTEM",
    agent: str | None = None,
    model: str | None = None,
    confidence: float | None = None,
    rule_applied: str | None = None,
    reasoning: str = "",
    ticket_id: str | None = None,
    incident_id: str | None = None,
    duration_ms: int | None = None,
    created_at: datetime | None = None,
    commit: bool = False,
) -> None:
    """Persist a sanitized local span node so /api/traces renders full pipeline trees even offline."""
    if db is None or not trace_id:
        return
    try:
        from app.core.redact import redact_text
        from app.db.models import TraceSpanRecord

        scrubbed_reason, _ = redact_text(reasoning or "")
        span_row = TraceSpanRecord(
            span_id=f"SPN-{uuid.uuid4().hex[:12].upper()}",
            trace_id=trace_id,
            ticket_id=ticket_id,
            incident_id=incident_id,
            name=name,
            actor=actor,
            agent=agent,
            model=model,
            confidence=confidence,
            rule_applied=rule_applied,
            reasoning=scrubbed_reason,
            duration_ms=duration_ms,
            created_at=created_at or datetime.now(timezone.utc),
        )
        db.add(span_row)
        if commit:
            db.commit()
        else:
            db.flush()
    except Exception as exc:
        logger.debug("Local trace span insert skipped: %s", exc)


class _NoOpSpan:
    """Fallback observation stub returned when Langfuse is unavailable or offline."""

    def __init__(self, trace_id: str) -> None:
        self.trace_id = trace_id

    def update(self, **_kwargs: Any) -> None:
        return None

    def set_trace_as_public(self) -> None:
        return None


def get_langfuse_client() -> Any | None:
    """Initialize and cache Langfuse v5 client without crashing if offline."""
    global _langfuse_client, _langfuse_checked, _langfuse_online

    settings = get_settings()
    settings.export_sdk_env()
    if not settings.langfuse_configured:
        return None

    if _langfuse_checked:
        return _langfuse_client

    _langfuse_checked = True
    try:
        from langfuse import get_client

        client = get_client()
        _langfuse_client = client

        def _bg_auth_check() -> None:
            global _langfuse_online
            try:
                _langfuse_online = bool(client.auth_check())
            except Exception as exc:
                logger.debug("Langfuse background auth_check offline (%s); local tracing active.", exc)
                _langfuse_online = False

        threading.Thread(target=_bg_auth_check, daemon=True, name="langfuse-auth").start()
        return _langfuse_client
    except Exception as exc:
        logger.warning("Langfuse client initialization failed (%s); falling back to no-op spans.", exc)
        _langfuse_client = None
        _langfuse_online = False
        return None


def langfuse_health(verify_live: bool = False) -> dict[str, Any]:
    """Return Langfuse configuration and connectivity health."""
    settings = get_settings()
    if not settings.langfuse_configured:
        return {"configured": False, "online": False, "host": settings.langfuse_base_url}

    client = get_langfuse_client()
    online = _langfuse_online
    if verify_live and client is not None:
        try:
            online = bool(client.auth_check())
        except Exception:
            online = False

    return {
        "configured": True,
        "online": online,
        "host": settings.langfuse_base_url,
    }


def create_trace_id(seed: str | None = None) -> str:
    """Generate a valid 32-char OpenTelemetry trace ID compatible with Langfuse v5."""
    client = get_langfuse_client()
    if client is not None:
        try:
            return str(client.create_trace_id(seed=seed))
        except Exception:
            pass
    if seed:
        import hashlib

        return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:32]
    return uuid.uuid4().hex


def get_trace_url(trace_id: str | None) -> str | None:
    """Return Langfuse UI URL for a trace_id if available."""
    if not trace_id:
        return None
    settings = get_settings()
    client = get_langfuse_client()
    if client is not None:
        try:
            url = client.get_trace_url(trace_id=trace_id)
            if url:
                return str(url)
        except Exception:
            pass
    if settings.langfuse_base_url:
        return f"{settings.langfuse_base_url.rstrip('/')}/trace/{trace_id}"
    return None


class _SafeObservation:
    """Thin wrapper enforcing PII redaction and compact payloads on span.update()."""

    def __init__(self, inner: Any, trace_id: str) -> None:
        self._inner = inner
        self.trace_id = trace_id

    def update(self, **kwargs: Any) -> None:
        if self._inner is None:
            return
        cleaned: dict[str, Any] = {}
        for key in ("input", "output", "metadata"):
            if key in kwargs and kwargs[key] is not None:
                cleaned[key] = _compact_trace_value(redact_dict(kwargs[key]))
        if "level" in kwargs and kwargs["level"] in {"DEBUG", "DEFAULT", "WARNING", "ERROR"}:
            cleaned["level"] = kwargs["level"]
        if "status_message" in kwargs and kwargs["status_message"] is not None:
            cleaned["status_message"] = _compact_trace_value(str(kwargs["status_message"]))
        if not cleaned:
            return
        try:
            self._inner.update(**cleaned)
        except Exception as exc:
            logger.debug("Langfuse span update skipped: %s", exc)

    def set_trace_as_public(self) -> None:
        return None


@contextmanager
def trace_span(
    name: str,
    *,
    as_type: str = "span",
    trace_id: str | None = None,
    session_id: str | None = None,
    user_id: str | None = None,
    tags: list[str] | None = None,
    input_data: Any = None,
    metadata: dict[str, Any] | None = None,
    model: str | None = None,
    make_public: bool = False,
    emit: bool = True,
) -> Iterator[Any]:
    """Context manager opening a strictly allowlisted, PII-redacted Langfuse v5 observation."""
    resolved_trace_id = trace_id or create_trace_id()
    if not emit or name not in ALLOWED_LANGFUSE_OBSERVATIONS:
        yield _NoOpSpan(resolved_trace_id)
        return
    client = get_langfuse_client()
    if client is None:
        yield _NoOpSpan(resolved_trace_id)
        return

    safe_input = _compact_trace_value(redact_dict(input_data)) if input_data is not None else None
    safe_meta = _compact_trace_value(redact_dict(metadata)) if metadata is not None else None
    safe_user_id = _hash_user_ref(user_id)
    should_publish_public = bool(make_public and get_settings().publish_demo_traces)

    in_body = False
    try:
        from langfuse import propagate_attributes

        obs_kwargs: dict[str, Any] = {
            "name": name,
            "as_type": as_type,
            "trace_context": {"trace_id": resolved_trace_id},
        }
        if safe_input is not None:
            obs_kwargs["input"] = safe_input
        if safe_meta is not None:
            obs_kwargs["metadata"] = safe_meta
        if model and as_type in {"generation", "embedding"}:
            obs_kwargs["model"] = model

        with client.start_as_current_observation(**obs_kwargs) as span:
            safe_span = _SafeObservation(span, resolved_trace_id)
            prop_kwargs: dict[str, Any] = {}
            if session_id:
                prop_kwargs["session_id"] = session_id
            if safe_user_id:
                prop_kwargs["user_id"] = safe_user_id
            if tags:
                prop_kwargs["tags"] = tags

            if prop_kwargs:
                with propagate_attributes(**prop_kwargs):
                    if should_publish_public:
                        try:
                            client.set_current_trace_as_public()
                        except Exception:
                            pass
                    in_body = True
                    yield safe_span
            else:
                if should_publish_public:
                    try:
                        client.set_current_trace_as_public()
                    except Exception:
                        pass
                in_body = True
                yield safe_span
    except Exception as exc:
        if in_body:
            raise
        logger.debug("Langfuse span '%s' degraded gracefully: %s", name, exc)
        yield _NoOpSpan(resolved_trace_id)


def flush_traces() -> None:
    """Flush buffered Langfuse observations safely."""
    client = get_langfuse_client()
    if client is not None:
        try:
            client.flush()
        except Exception as exc:
            logger.debug("Langfuse flush skipped: %s", exc)
