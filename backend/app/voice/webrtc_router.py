"""Authenticated SmallWebRTC signaling endpoints for Pipecat + Gemini Live."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from aiortc.sdp import candidate_from_sdp
from fastapi import APIRouter, Depends, HTTPException
from pipecat.pipeline.task import PipelineTask
from pipecat.transports.smallwebrtc.connection import SmallWebRTCConnection
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings
from app.core.database import get_session_factory
from app.core.rbac import get_current_user
from app.db.models import ChatSession, User

from .config import CONFIG, clamp_silence_ms, recognition_locale
from .pipecat_pipeline import build_webrtc_pipeline
from .provider import VoiceError
from .usage import Usage, get_budget
from .vocabulary import load_civic_keyterms

router = APIRouter()
log = logging.getLogger("voice2fix.voice.webrtc")

MAX_WEBRTC_PEERS = 16
MAX_SDP_BYTES = 65536
MAX_ICE_CANDIDATES = 64


class WebRTCOfferRequest(BaseModel):
    sdp: str = Field(..., min_length=16, max_length=MAX_SDP_BYTES)
    type: str = Field(default="offer", max_length=16)
    chat_session_id: str | None = Field(default=None, max_length=64)
    speech_language: str = Field(default="auto", max_length=16)
    pause_ms: int | None = Field(default=None, ge=500, le=3000)
    allow_interruptions: bool = True


class WebRTCIceCandidate(BaseModel):
    candidate: str = Field(default="", max_length=2048)
    sdp_mid: str | None = Field(default=None, max_length=64)
    sdp_mline_index: int | None = Field(default=None, ge=0, le=64)


class WebRTCPatchRequest(BaseModel):
    pc_id: str = Field(..., min_length=1, max_length=128)
    candidates: list[WebRTCIceCandidate] = Field(default_factory=list, max_length=MAX_ICE_CANDIDATES)


@dataclass
class _PeerEntry:
    connection: SmallWebRTCConnection
    task: PipelineTask
    user_id: str
    usage: Usage
    seen_candidates: set[tuple[str, str | None, int | None]] = None  # type: ignore[assignment]
    runner_task: asyncio.Task[Any] | None = None

    def __post_init__(self) -> None:
        if self.seen_candidates is None:
            self.seen_candidates = set()


_peers_lock = asyncio.Lock()
_active_peers: dict[str, _PeerEntry] = {}


def _gemini_api_key() -> str:
    raw = str(get_settings().gemini_api_key or "").strip()
    return "" if raw in ("", "your_api_key_here") else raw


def _verify_chat_owner(user_id: str, chat_session_id: str) -> None:
    with get_session_factory()() as db:
        existing = db.get(ChatSession, chat_session_id)
        if existing and existing.user_id != user_id:
            raise HTTPException(status_code=403, detail="forbidden")


def _prune_closed_peers_locked() -> None:
    stale_ids: list[str] = []
    for pc_id, entry in _active_peers.items():
        if entry.runner_task is not None and entry.runner_task.done():
            stale_ids.append(pc_id)
    for pc_id in stale_ids:
        _active_peers.pop(pc_id, None)


async def _cleanup_peer(pc_id: str, entry: _PeerEntry) -> None:
    async with _peers_lock:
        current = _active_peers.get(pc_id)
        if current is entry:
            _active_peers.pop(pc_id, None)
    try:
        await entry.task.cancel()
    except Exception:
        pass
    try:
        await entry.connection.disconnect()
    except Exception:
        pass


@router.post("/api/voice/webrtc/offer")
async def webrtc_offer(
    body: WebRTCOfferRequest,
    current_user: User = Depends(get_current_user),
):
    """Accept an authenticated WebRTC SDP offer and spawn a Pipecat Gemini Live session."""
    api_key = _gemini_api_key()
    if not CONFIG.enabled or not api_key:
        raise HTTPException(status_code=503, detail="Gemini Live voice is not configured.")
    if CONFIG.pilot_users and current_user.user_id not in CONFIG.pilot_users:
        raise HTTPException(status_code=503, detail="Voice pilot is disabled for this account.")
    if body.type.strip().lower() != "offer":
        raise HTTPException(status_code=400, detail="Expected SDP offer.")
    if len(body.sdp.encode("utf-8")) > MAX_SDP_BYTES:
        raise HTTPException(status_code=413, detail="SDP offer exceeds 64 KB limit.")
    session_id = (body.chat_session_id or "").strip() or f"WEBRTC-{uuid4().hex[:12].upper()}"
    if body.chat_session_id:
        await run_in_threadpool(_verify_chat_owner, current_user.user_id, session_id)

    try:
        usage = get_budget(current_user.user_id)
        usage.reserve(pcm=0, chars=0)
    except VoiceError as exc:
        status_code = 429 if exc.code == "rate_limit" else 503
        raise HTTPException(status_code=status_code, detail=exc.code) from None

    async with _peers_lock:
        _prune_closed_peers_locked()
        if len(_active_peers) >= MAX_WEBRTC_PEERS:
            raise HTTPException(
                status_code=429,
                detail="webrtc_capacity_reached",
                headers={"Retry-After": "2"},
            )

    settings = get_settings()
    ice_servers = list(CONFIG.ice_servers(settings.webrtc_ice_servers))
    connection = SmallWebRTCConnection(ice_servers=ice_servers)
    speech_lang = recognition_locale(body.speech_language)
    silence_ms = clamp_silence_ms(body.pause_ms, CONFIG.silence_ms)
    keyterms = await run_in_threadpool(load_civic_keyterms)

    try:
        await connection.initialize(sdp=body.sdp, type="offer")
        answer = connection.get_answer()
        if not isinstance(answer, dict) or not answer.get("sdp") or not answer.get("pc_id"):
            raise RuntimeError("Missing WebRTC SDP answer")
        pc_id = str(answer["pc_id"])

        candidate_models = [settings.gemini_live_model]
        if settings.gemini_live_fallback_model and settings.gemini_live_fallback_model != settings.gemini_live_model:
            candidate_models.append(settings.gemini_live_fallback_model)
        last_build_exc: Exception | None = None
        selected_model = settings.gemini_live_model
        task = runner = None
        for cand_model in candidate_models:
            try:
                task, runner = build_webrtc_pipeline(
                    connection,
                    api_key=api_key,
                    user_id=current_user.user_id,
                    session_id=session_id,
                    speech_lang=speech_lang,
                    silence_ms=silence_ms,
                    allow_interruptions=body.allow_interruptions,
                    keyterms=keyterms,
                    user_name=str(getattr(current_user, "full_name", "") or ""),
                    model=cand_model,
                )
                selected_model = cand_model
                break
            except Exception as build_exc:
                last_build_exc = build_exc
                log.warning("webrtc_pipeline_init_retry model=%s type=%s", cand_model, type(build_exc).__name__)
        if task is None or runner is None:
            raise last_build_exc or RuntimeError("Failed to initialize WebRTC pipeline")
    except Exception as exc:
        log.warning("webrtc_offer_failed type=%s", type(exc).__name__)
        try:
            await connection.disconnect()
        except Exception:
            pass
        raise HTTPException(status_code=503, detail="webrtc_init_failed") from None

    entry = _PeerEntry(
        connection=connection,
        task=task,
        user_id=current_user.user_id,
        usage=usage,
    )

    async def _run_and_cleanup() -> None:
        try:
            await runner.run(task)
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            log.warning("webrtc_pipeline_error type=%s", type(exc).__name__)
        finally:
            await _cleanup_peer(pc_id, entry)

    async def _on_peer_closed(_conn: SmallWebRTCConnection) -> None:
        await _cleanup_peer(pc_id, entry)

    for event_name in ("disconnected", "closed", "failed"):
        connection.add_event_handler(event_name, _on_peer_closed)

    async with _peers_lock:
        _prune_closed_peers_locked()
        if len(_active_peers) >= MAX_WEBRTC_PEERS:
            await connection.disconnect()
            raise HTTPException(
                status_code=429,
                detail="webrtc_capacity_reached",
                headers={"Retry-After": "2"},
            )
        _active_peers[pc_id] = entry

    entry.runner_task = asyncio.create_task(_run_and_cleanup(), name=f"pipecat-webrtc-{pc_id[:8]}")
    return {
        "sdp": answer["sdp"],
        "type": answer["type"],
        "pc_id": pc_id,
        "ice_servers": ice_servers,
        "framework": CONFIG.framework,
        "provider": CONFIG.provider,
        "model": selected_model,
        "vad": "silero",
    }


@router.patch("/api/voice/webrtc/offer")
async def webrtc_patch(
    body: WebRTCPatchRequest,
    current_user: User = Depends(get_current_user),
):
    """Apply trickled ICE candidates to an existing authenticated SmallWebRTC peer."""
    async with _peers_lock:
        entry = _active_peers.get(body.pc_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Peer connection not found.")
    if entry.user_id != current_user.user_id:
        raise HTTPException(status_code=403, detail="forbidden")
    accepted = 0
    try:
        for item in body.candidates:
            sig = (item.candidate.strip(), item.sdp_mid, item.sdp_mline_index)
            if sig in entry.seen_candidates:
                continue
            entry.seen_candidates.add(sig)
            if item.candidate:
                candidate = candidate_from_sdp(item.candidate)
                candidate.sdpMid = item.sdp_mid
                candidate.sdpMLineIndex = item.sdp_mline_index
            else:
                candidate = None
            await entry.connection.add_ice_candidate(candidate)
            accepted += 1
    except Exception as exc:
        log.warning("webrtc_ice_patch_error type=%s", type(exc).__name__)
        raise HTTPException(status_code=400, detail="invalid_ice_candidate") from None
    return {"pc_id": body.pc_id, "accepted": accepted}


@router.delete("/api/voice/webrtc/offer/{pc_id}")
async def webrtc_hangup(
    pc_id: str,
    current_user: User = Depends(get_current_user),
):
    """Explicit owner-only hangup to release SmallWebRTC peer resources immediately."""
    async with _peers_lock:
        entry = _active_peers.get(pc_id)
    if entry is None:
        return {"pc_id": pc_id, "closed": False}
    if entry.user_id != current_user.user_id:
        raise HTTPException(status_code=403, detail="forbidden")
    await _cleanup_peer(pc_id, entry)
    return {"pc_id": pc_id, "closed": True}
