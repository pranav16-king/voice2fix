"""Capability-gated real-time voice session and durable operation status API.

Honestly reports unconfigured/uninstalled LiveKit or Gemini TTS capabilities (503 / false).
Never returns secrets, fake credentials, or fake duplex claims.
"""

from __future__ import annotations

import importlib.util
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.database import get_db
from app.core.llm import get_llm_client
from app.core.mongo import get_mongo_database
from app.core.mongo_orm import Session
from app.core.rbac import get_current_user
from app.db.models import ChatSession, User
from app.voice.operations import get_operation_status
from app.voice.stt.groq import GROQ_MODELS, MAX_AUDIO_BYTES
from app.voice.stt.preprocess import silero_vad_available

router = APIRouter(prefix="/api/voice", tags=["voice"])

_VOICE_SESSIONS_COLLECTION = "voice_sessions"


class CreateVoiceSessionRequest(BaseModel):
    chat_session_id: str = Field(min_length=1, max_length=64)
    language: str | None = Field(default=None, max_length=16)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _module_installed(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except (ModuleNotFoundError, ImportError, ValueError):
        return False


def _livekit_status() -> dict[str, bool]:
    settings = get_settings()
    sdk_installed = _module_installed("livekit.rtc") and _module_installed("livekit.api")
    env_configured = bool(
        (settings.livekit_url or "").strip()
        and (settings.livekit_api_key or "").strip()
        and (settings.livekit_api_secret or "").strip()
    )
    enabled = bool(settings.voice_realtime_enabled)
    # A namespace package or credentials alone cannot publish a remote audio
    # track. Only a connected worker with a verified TTS route can do that.
    worker_ready = False
    ready = enabled and env_configured and sdk_installed and worker_ready
    return {
        "enabled": enabled,
        "configured": env_configured,
        "sdk_installed": sdk_installed,
        "worker_ready": worker_ready,
        "ready": ready,
    }


def _livekit_unavailable_detail(lk: dict[str, bool]) -> str:
    missing: list[str] = []
    if not lk["enabled"]:
        missing.append("VOICE_REALTIME_ENABLED is false")
    if not lk["configured"]:
        missing.append("LIVEKIT_* credentials are not configured")
    if not lk["sdk_installed"]:
        missing.append("livekit package is not installed")
    if not lk.get("worker_ready"):
        missing.append("no verified RTC worker with server speech playback")
    reason = "; ".join(missing) if missing else "LiveKit transport unavailable"
    return f"Real-time duplex voice session unavailable: {reason}."


def _require_mongo_collection():
    mongo_db = get_mongo_database()
    if mongo_db is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Voice session datastore (MongoDB) is unavailable.",
        )
    return mongo_db[_VOICE_SESSIONS_COLLECTION]


def _serialize_voice_session(doc: dict[str, Any]) -> dict[str, Any]:
    created_at = doc.get("created_at")
    updated_at = doc.get("updated_at")
    ended_at = doc.get("ended_at")
    return {
        "voice_session_id": doc.get("voice_session_id"),
        "chat_session_id": doc.get("chat_session_id"),
        "status": doc.get("status"),
        "epoch": int(doc.get("epoch", 0)),
        "language": doc.get("language"),
        "transport": doc.get("transport"),
        "created_at": created_at.isoformat() if isinstance(created_at, datetime) else created_at,
        "updated_at": updated_at.isoformat() if isinstance(updated_at, datetime) else updated_at,
        "ended_at": ended_at.isoformat() if isinstance(ended_at, datetime) else ended_at,
    }


@router.get("/capabilities")
def get_voice_capabilities() -> dict[str, Any]:
    """Return honest server-side voice capability booleans and limits (zero secrets)."""
    settings = get_settings()
    lk = _livekit_status()
    groq_keys_present = settings.voice_stt_engine == "groq_whisper" and bool(
        get_llm_client("intake").groq_key_chain("intake")
    )
    gemini_configured = bool((settings.gemini_api_key or "").strip())
    gemini_sdk_installed = _module_installed("google.genai")

    vad_ready = silero_vad_available()
    audio_rescue_ready = bool(
        settings.voice_openrouter_audio_rescue and (settings.openrouter_api_key or "").strip()
    )

    return {
        "stt": {
            "engine": settings.voice_stt_engine,
            "mode": settings.voice_stt_mode,
            "configured": groq_keys_present,
            "streaming_native": groq_keys_present,
            "ws_available": groq_keys_present,
            "ws_endpoint": "/api/voice/stt/ws",
            "vad_engine": "silero_onnx" if vad_ready else "energy_fallback",
            "audio_preprocessing": True,
            "audio_rescue_ready": audio_rescue_ready,
            "models": list(GROQ_MODELS),
            "endpoint": "/api/stt/transcribe",
        },
        "tts": {
            "engine": settings.voice_tts_engine,
            "server_tts_ready": False,
            "note": "device_tts_readiness_is_client_reported",
        },
        "livekit": lk,
        "gemini_tts": {
            "configured": gemini_configured,
            "sdk_installed": gemini_sdk_installed,
            "ready": False,
        },
        "realtime_duplex_ready": lk["ready"],
        "transport": "livekit" if lk["ready"] else ("ws_stt" if groq_keys_present else "utterance"),
        "ws_stt_available": groq_keys_present,
        "ws_stt_endpoint": "/api/voice/stt/ws",
        "vad_engine": "silero_onnx" if vad_ready else "energy_fallback",
        "audio_preprocessing": True,
        "audio_rescue_available": audio_rescue_ready,
        "server_stt_available": groq_keys_present,
        "server_tts_available": False,
        "streaming_partials": groq_keys_present,
        "aec_supported": False,
        "limits": {
            "max_upload_bytes": MAX_AUDIO_BYTES,
            "max_turn_seconds": settings.voice_max_turn_seconds,
            "max_sessions_per_user": settings.voice_max_sessions_per_user,
            "max_queue_ms": settings.voice_max_queue_ms,
        },
        "languages": ["mr", "hi", "en"],
    }


@router.post("/sessions", status_code=status.HTTP_201_CREATED)
def create_voice_session(
    body: CreateVoiceSessionRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Create a scoped real-time voice session when LiveKit is enabled, configured, and installed."""
    chat_session = db.get(ChatSession, body.chat_session_id.strip())
    if chat_session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found.")
    if chat_session.user_id != user.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this chat session.")

    lk = _livekit_status()
    if not lk["ready"]:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=_livekit_unavailable_detail(lk),
        )

    settings = get_settings()
    coll = _require_mongo_collection()
    active_count = coll.count_documents({"user_id": user.user_id, "status": "ACTIVE"})
    if active_count >= settings.voice_max_sessions_per_user:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Maximum {settings.voice_max_sessions_per_user} active voice session(s) per user reached.",
        )

    now = _utc_now()
    voice_session_id = f"VS-{uuid.uuid4().hex[:16].upper()}"
    doc = {
        "voice_session_id": voice_session_id,
        "user_id": user.user_id,
        "chat_session_id": chat_session.session_id,
        "status": "ACTIVE",
        "epoch": 0,
        "language": (body.language or user.preferred_language or "en").strip().lower()[:16],
        "transport": "livekit",
        "created_at": now,
        "updated_at": now,
        "ended_at": None,
    }
    coll.insert_one(doc)
    return {"session": _serialize_voice_session(doc)}


@router.post("/sessions/{voice_session_id}/resume")
def resume_voice_session(
    voice_session_id: str,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Resume an existing user-owned voice session by bumping its epoch (503 if LiveKit absent)."""
    coll = _require_mongo_collection()
    doc = coll.find_one({"voice_session_id": voice_session_id})
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voice session not found.")
    if doc.get("user_id") != user.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this voice session.")

    lk = _livekit_status()
    if not lk["ready"]:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=_livekit_unavailable_detail(lk),
        )

    if doc.get("status") == "ENDED":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Voice session has already ended.")

    now = _utc_now()
    updated = coll.find_one_and_update(
        {"voice_session_id": voice_session_id, "user_id": user.user_id,
         "epoch": doc["epoch"], "status": {"$ne": "ENDED"}},
        {"$inc": {"epoch": 1}, "$set": {"status": "ACTIVE", "updated_at": now}},
        return_document=True,
    )
    if updated is None:
        raise HTTPException(status_code=409, detail="Voice session changed while resuming.")
    return {"session": _serialize_voice_session(updated)}


@router.delete("/sessions/{voice_session_id}")
def end_voice_session(
    voice_session_id: str,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Idempotently end a voice session owned by the authenticated user."""
    coll = _require_mongo_collection()
    doc = coll.find_one({"voice_session_id": voice_session_id})
    if doc is None:
        return {"voice_session_id": voice_session_id, "status": "ENDED", "ended": False}
    if doc.get("user_id") != user.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this voice session.")

    if doc.get("status") == "ENDED":
        return {"voice_session_id": voice_session_id, "status": "ENDED", "ended": True}

    now = _utc_now()
    coll.update_one(
        {"voice_session_id": voice_session_id, "user_id": user.user_id},
        {"$set": {"status": "ENDED", "ended_at": now, "updated_at": now}},
    )
    return {"voice_session_id": voice_session_id, "status": "ENDED", "ended": True}


@router.get("/sessions/{voice_session_id}/operations/{operation_id}")
def get_voice_operation_status(
    voice_session_id: str,
    operation_id: str,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Look up durable idempotency status for an operation scoped to the caller and session."""
    coll = _require_mongo_collection()
    session_doc = coll.find_one({"voice_session_id": voice_session_id})
    if session_doc is not None and session_doc.get("user_id") != user.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this voice session.")

    try:
        op = get_operation_status(
            user.user_id,
            operation_id,
            voice_session_id=voice_session_id,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    if op is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Operation not found.")
    return {"operation": op}


@router.get("/operations/{operation_id}")
def get_device_operation(operation_id: str, user: User = Depends(get_current_user)) -> dict[str, Any]:
    """Device speech has no RTC session. Only expose the owner's confirmation receipt."""
    if len(operation_id) > 128 or not operation_id.strip():
        raise HTTPException(422, "Invalid operation ID.")
    op = get_operation_status(user.user_id, operation_id)
    if not op or op.get("voice_session_id") or op.get("operation_type") != "confirm_draft":
        raise HTTPException(404, "Operation not found.")
    return {"operation_id": operation_id, "status": op["status"], "ticket_id": (op.get("result") or {}).get("ticket_id")}
