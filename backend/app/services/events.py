"""Thread-safe async pub/sub event bus feeding Command Centre, Department, and Citizen SSE streams."""

from __future__ import annotations

import asyncio
import json
import threading
import uuid
from collections import deque
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from app.core.rbac import SENSITIVE_ROLES
from app.core.redact import redact_dict


@dataclass
class _Subscriber:
    sub_id: str
    loop: asyncio.AbstractEventLoop
    queue: asyncio.Queue[dict[str, Any]]
    role: str
    user_id: str | None = None
    department_id: str | None = None
    citizen_only_user_id: str | None = None


_MAX_SUBSCRIBERS = 2000
_sub_lock = threading.Lock()
_subscribers: dict[str, _Subscriber] = {}
_recent_events: deque[dict[str, Any]] = deque(maxlen=150)


def _make_restricted_copy(event: dict[str, Any]) -> dict[str, Any]:
    out = dict(event)
    out["summary"] = "Restricted case update (Sensitive Cell access required)"
    out["message"] = f"Restricted update for {out.get('ticket_id') or 'ticket'}"
    out["location"] = "Restricted"
    out["citizen_pseudonym"] = "ANON-RESTRICTED"
    out["reasoning"] = "Details withheld for non-privileged role."
    return redact_dict(out)


def _sanitize_event_for_subscriber(
    event: dict[str, Any],
    sub: _Subscriber,
    *,
    restricted_copy: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Enforce RBAC and Identity-Hiding masking on streamed SSE events (O(1) per subscriber)."""
    target_user = event.get("citizen_user_id")
    if sub.citizen_only_user_id:
        if target_user != sub.citizen_only_user_id:
            return None

    if sub.role == "department" and sub.department_id:
        dept = event.get("department_id")
        if dept and dept != sub.department_id:
            return None

    if bool(event.get("restricted")) and sub.role not in SENSITIVE_ROLES and not sub.citizen_only_user_id:
        return restricted_copy if restricted_copy is not None else _make_restricted_copy(event)
    return event


def publish_event(
    event_type: str,
    *,
    ticket_id: str | None = None,
    incident_id: str | None = None,
    department_id: str | None = None,
    citizen_user_id: str | None = None,
    actor: str = "SYSTEM",
    message: str = "",
    restricted: bool = False,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Broadcast a sanitized domain event to matching SSE subscribers (safe from sync or async threads)."""
    event: dict[str, Any] = redact_dict(
        {
            "event_id": f"SSE-{uuid.uuid4().hex[:12].upper()}",
            "event_type": event_type,
            "type": event_type,
            "ticket_id": ticket_id,
            "incident_id": incident_id,
            "department_id": department_id,
            "citizen_user_id": citizen_user_id,
            "actor": actor,
            "message": message or event_type,
            "summary": message or event_type,
            "restricted": restricted,
            "payload": payload or {},
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    )
    _recent_events.append(event)
    try:
        from app.core.redis_cache import publish_json

        publish_json("events", event)
    except Exception:
        pass
    restricted_copy = _make_restricted_copy(event) if restricted else None

    with _sub_lock:
        snapshot = list(_subscribers.values())
    for sub in snapshot:
        filtered = _sanitize_event_for_subscriber(event, sub, restricted_copy=restricted_copy)
        if filtered is None:
            continue
        try:
            if not sub.loop.is_closed():
                sub.loop.call_soon_threadsafe(_safe_put, sub.queue, filtered)
        except Exception:
            pass
    return event


def _safe_put(q: asyncio.Queue[dict[str, Any]], item: dict[str, Any]) -> None:
    if q.full():
        try:
            q.get_nowait()
        except asyncio.QueueEmpty:
            pass
    try:
        q.put_nowait(item)
    except asyncio.QueueFull:
        pass


def get_recent_events(*, role: str = "officer", department_id: str | None = None, citizen_user_id: str | None = None, limit: int = 25) -> list[dict[str, Any]]:
    """Return recent buffered SSE events filtered for caller role."""
    dummy = _Subscriber(
        sub_id="recent",
        loop=asyncio.new_event_loop() if False else None,  # type: ignore[arg-type]
        queue=asyncio.Queue(),
        role=role,
        department_id=department_id,
        citizen_only_user_id=citizen_user_id,
    )
    items: list[dict[str, Any]] = []
    for ev in reversed(_recent_events):
        sanitized = _sanitize_event_for_subscriber(ev, dummy)
        if sanitized is not None:
            items.append(sanitized)
        if len(items) >= limit:
            break
    return items


async def stream_sse_events(
    *,
    role: str,
    user_id: str | None = None,
    department_id: str | None = None,
    citizen_only_user_id: str | None = None,
    heartbeat_seconds: float = 15.0,
) -> AsyncIterator[str]:
    """Yield formatted SSE frames for a connected client until disconnect."""
    loop = asyncio.get_running_loop()
    sub_id = uuid.uuid4().hex
    queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=100)
    sub = _Subscriber(
        sub_id=sub_id,
        loop=loop,
        queue=queue,
        role=role,
        user_id=user_id,
        department_id=department_id,
        citizen_only_user_id=citizen_only_user_id,
    )
    with _sub_lock:
        if len(_subscribers) >= _MAX_SUBSCRIBERS:
            oldest_key = next(iter(_subscribers), None)
            if oldest_key is not None:
                _subscribers.pop(oldest_key, None)
        _subscribers[sub_id] = sub
    try:
        hello = {
            "event_type": "stream.connected",
            "role": role,
            "department_id": department_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        yield f"event: connected\ndata: {json.dumps(hello)}\n\n"

        while True:
            try:
                item = await asyncio.wait_for(queue.get(), timeout=heartbeat_seconds)
                yield f"data: {json.dumps(item, default=str)}\n\n"
            except asyncio.TimeoutError:
                yield f": heartbeat {datetime.now(timezone.utc).isoformat()}\n\n"
    finally:
        _subscribers.pop(sub_id, None)


def clear_events_for_tests() -> None:
    """Clear recent event buffer and subscriber registry (used in test fixtures)."""
    _recent_events.clear()
    _subscribers.clear()
