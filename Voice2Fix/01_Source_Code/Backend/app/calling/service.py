"""Outbound Exotel calling services and call-session persistence."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from app.calling.client import ExotelClient
from app.calling.config import (
    exotel_is_configured,
    exotel_subdomain,
    mask_phone,
    normalize_phone_digits,
    to_exotel_number,
)
from app.calling.formatter import format_voice_status_notification
from app.calling.tts import calling_tts_available, calling_tts_provider
from app.core.config import get_settings
from app.core.mongo import get_mongo_database
from app.core.redis_cache import cache_get_json, cache_set_json, health as redis_health
from app.db.models import Ticket, User

logger = logging.getLogger("voice2fix.calling.service")

CALL_SESSIONS_COLLECTION = "call_sessions"
_LIVE_CHECK_CACHE_NS = "call_status"
_LIVE_CHECK_CACHE_KEY = "exotel_live_check"
_LIVE_CHECK_CACHE_TTL_S = 60


def record_call_session(doc: dict[str, Any]) -> None:
    """Persist or upsert a privacy-safe call session record in MongoDB."""
    mongo_db = get_mongo_database()
    if mongo_db is None:
        return
    coll = mongo_db[CALL_SESSIONS_COLLECTION]
    call_sid = str(doc.get("call_sid") or "").strip()
    now = datetime.now(timezone.utc)
    payload = {
        **doc,
        "updated_at": now,
    }
    try:
        if call_sid:
            coll.update_one(
                {"call_sid": call_sid},
                {"$set": payload, "$setOnInsert": {"created_at": now}},
                upsert=True,
            )
        else:
            payload.setdefault("created_at", now)
            coll.insert_one(payload)
    except Exception as exc:
        logger.debug("Call session persistence skipped (%s)", type(exc).__name__)


def list_recent_calls(*, limit: int = 25) -> list[dict[str, Any]]:
    """Return recent privacy-safe call session summaries (masked phone numbers)."""
    mongo_db = get_mongo_database()
    if mongo_db is None:
        return []
    cap = max(1, min(100, int(limit)))
    try:
        docs = list(
            mongo_db[CALL_SESSIONS_COLLECTION]
            .find({}, {"_id": 0})
            .sort("updated_at", -1)
            .limit(cap)
        )
        for d in docs:
            for k in ("created_at", "updated_at"):
                v = d.get(k)
                if isinstance(v, datetime):
                    d[k] = v.isoformat()
        return docs
    except Exception as exc:
        logger.debug("list_recent_calls skipped (%s)", type(exc).__name__)
        return []


def exotel_status(*, verify_live: bool = False) -> dict[str, Any]:
    """Return honest, secret-free Exotel calling integration status."""
    s = get_settings()
    configured = exotel_is_configured()
    flow_ready = bool((s.exotel_flow_url or "").strip() or (s.exotel_app_id or "").strip())
    out: dict[str, Any] = {
        "provider": "exotel",
        "enabled": bool(s.exotel_calling_enabled),
        "configured": configured,
        "subdomain": exotel_subdomain(),
        "flow_configured": flow_ready,
        "recording_enabled": bool(s.exotel_recording_enabled),
        "webhook_token_set": bool((s.exotel_webhook_token or "").strip()),
        "stt_engine": s.voice_stt_engine,
        "tts_provider": calling_tts_provider(),
        "server_tts_ready": calling_tts_available(),
        "tts_cache_mode": redis_health(ping=False)["mode"],
        "public_url_https": bool((s.public_base_url or "").strip().lower().startswith("https://")),
        "ws_endpoint": "/api/calling/exotel/stream",
        "webhook_endpoint": "/api/calling/exotel/webhook",
        "recording_endpoint": "/api/calling/exotel/recording",
    }
    if verify_live and configured:
        cached_live = cache_get_json(_LIVE_CHECK_CACHE_NS, _LIVE_CHECK_CACHE_KEY)
        if isinstance(cached_live, dict):
            out["live_check"] = cached_live
            return out
        client = ExotelClient()
        acc = client.get_account()
        nums = client.list_incoming_numbers() if acc.get("ok") else {"ok": False, "numbers": []}
        caller_digits = normalize_phone_digits(s.exotel_caller_id)
        caller_match = False
        for n in nums.get("numbers") or []:
            nd = normalize_phone_digits(n.get("phone_number"))
            if nd and caller_digits and (nd == caller_digits or nd[-10:] == caller_digits[-10:]):
                caller_match = True
                break
        live_check = {
            "auth_ok": bool(acc.get("ok")),
            "account_status": acc.get("status"),
            "account_type": acc.get("type"),
            "exophone_count": len(nums.get("numbers") or []),
            "caller_id_matches": caller_match,
            "error": acc.get("error"),
        }
        out["live_check"] = live_check
        if live_check["auth_ok"]:
            cache_set_json(_LIVE_CHECK_CACHE_NS, _LIVE_CHECK_CACHE_KEY, live_check, ttl_s=_LIVE_CHECK_CACHE_TTL_S)
    return out


def place_outbound_call(
    *,
    to_phone: str,
    ticket_id: str | None = None,
    user_id: str | None = None,
    reason: str = "status_update",
    flow_url: str | None = None,
    status_callback: str | None = None,
    custom_field: str | None = None,
    client: ExotelClient | None = None,
) -> dict[str, Any]:
    """Initiate a real outbound Exotel call when configured; otherwise report honestly."""
    settings = get_settings()
    dest = to_exotel_number(to_phone)
    if not dest:
        return {"status": "INVALID_PHONE", "call_sid": None, "error": "invalid_phone_number"}

    wa_client = client or ExotelClient()
    if settings.app_env == "test" and client is None:
        return {"status": "SIMULATED", "call_sid": None, "error": None}
    if not wa_client.is_configured:
        return {"status": "UNCONFIGURED", "call_sid": None, "error": "exotel_unconfigured"}

    eff_cb = status_callback or (
        f"{settings.public_base_url.rstrip('/')}/api/calling/exotel/webhook"
        if settings.public_base_url and settings.public_base_url.startswith("https://")
        else None
    )
    cf = custom_field or (f"ticket:{ticket_id};reason:{reason}" if ticket_id else f"reason:{reason}")
    res = wa_client.connect_call(
        to_number=dest,
        flow_url=flow_url,
        status_callback=eff_cb,
        custom_field=cf,
    )
    call_sid = res.get("call_sid")
    outcome = "QUEUED" if res.get("ok") else "FAILED"
    record_call_session(
        {
            "call_sid": call_sid or f"OUT-ERR-{int(datetime.now(timezone.utc).timestamp() * 1000)}",
            "direction": "outbound",
            "phone_masked": mask_phone(dest),
            "user_id": user_id,
            "ticket_id": ticket_id,
            "reason": reason,
            "status": res.get("status") or outcome.lower(),
            "error": res.get("error"),
            "provider": "exotel",
        }
    )
    return {
        "status": outcome,
        "call_sid": call_sid,
        "error": res.get("error"),
    }


def send_calling_ticket_update(
    *,
    ticket: Ticket,
    user: User | None,
    status_to: str,
    message: str,
    restricted: bool,
    client: ExotelClient | None = None,
) -> dict[str, Any]:
    """Place an outbound Exotel status call when configured, returning spoken script honestly."""
    lang = str(getattr(user, "preferred_language", None) or "en").strip().lower() if user else "en"
    spoken_script = format_voice_status_notification(
        ticket,
        status_to=status_to,
        message=message,
        restricted=restricted,
        lang=lang,
    )
    if user is None or not user.mobile_number:
        return {"status": "SKIPPED", "error": "no_mobile_number", "call_sid": None, "script": spoken_script}
    res = place_outbound_call(
        to_phone=user.mobile_number,
        ticket_id=ticket.ticket_id,
        user_id=user.user_id,
        reason=f"status:{status_to}",
        client=client,
    )
    return {**res, "script": spoken_script}
