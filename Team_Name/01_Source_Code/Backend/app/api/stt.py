"""High-accuracy multilingual Speech-to-Text endpoint delegating to app.voice.stt.groq.

Reads uploads in bounded chunks (<= 15 MB enforced during streaming), validates basic
audio magic bytes, requires authentication, and returns honest nullable confidence fields.
Zero Sarvam AI.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from app.core.database import get_db
from app.core.mongo_orm import Session
from app.core.rbac import get_current_user
from app.db.models import User
from app.voice.stt.groq import (
    MAX_AUDIO_BYTES,
    AudioValidationError,
    GroqWhisperSTT,
    STTUnavailableError,
    validate_audio_header,
)

router = APIRouter(prefix="/api/stt", tags=["stt"])

_UPLOAD_CHUNK_BYTES = 64 * 1024
_recent: dict[str, deque[float]] = {}
_rate_lock = threading.Lock()


def _admit(user_id: str) -> None:
    """Bound short-turn upload bursts per authenticated user in this worker."""
    now = time.monotonic()
    with _rate_lock:
        if len(_recent) >= 2048:
            for uid in [uid for uid, q in _recent.items() if not q or q[-1] <= now - 60]:
                del _recent[uid]
        if len(_recent) >= 4096 and user_id not in _recent:
            raise HTTPException(429, "Voice server busy.", headers={"Retry-After": "5"})
        q = _recent.setdefault(user_id, deque())
        while q and q[0] <= now - 60:
            q.popleft()
        if len(q) >= 30:
            raise HTTPException(429, "Too many voice turns.", headers={"Retry-After": str(max(1, int(q[0]+61-now)))})
        q.append(now)


async def _read_bounded_upload(file: UploadFile, max_bytes: int = MAX_AUDIO_BYTES) -> bytes:
    """Read an uploaded audio file in bounded chunks, aborting immediately past max_bytes."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(_UPLOAD_CHUNK_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="Audio file exceeds 15 MB limit.",
            )
        chunks.append(chunk)
    return b"".join(chunks)


@router.post("/transcribe")
async def transcribe_audio(
    file: UploadFile = File(...),
    language: str = Form(default="auto", max_length=16),
    hint_text: str = Form(default="", max_length=260),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Transcribe a short citizen utterance using Groq Whisper Large v3 / Turbo."""
    _admit(user.user_id)

    audio_bytes = await _read_bounded_upload(file, MAX_AUDIO_BYTES)
    if not audio_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Audio payload is empty.")

    try:
        detected_fmt = validate_audio_header(audio_bytes)
    except AudioValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    adapter = GroqWhisperSTT(db=db)
    try:
        hyp = await adapter.transcribe_utterance(
            audio_bytes,
            filename=f"utterance.{detected_fmt}",
            language=language,
            hint_text=hint_text,
        )
    except AudioValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except TimeoutError as exc:
        raise HTTPException(504, "Speech recognition timed out.") from exc
    except STTUnavailableError as exc:
        raise HTTPException(503, "Speech recognition unavailable.") from exc

    payload: dict[str, Any] = {
        "text": hyp.text,
        "verbatim_transcript": hyp.verbatim_text if hyp.verbatim_text is not None else hyp.text,
        "normalized_text": hyp.normalized_text if hyp.normalized_text is not None else hyp.text,
        "corrections": list(hyp.corrections),
        "language": hyp.language,
        "provider": hyp.provider,
        "model": hyp.model,
        "confidence": hyp.confidence,
        "language_confidence": hyp.language_confidence,
        "latency_ms": hyp.latency_ms,
        "fallback_used": hyp.fallback_used,
        "snr_db": hyp.snr_db,
        "speech_ratio": hyp.speech_ratio,
        "vad_has_speech": hyp.vad_has_speech,
        "vad_engine": hyp.vad_engine,
        "denoised": hyp.denoised,
        "needs_clarification": hyp.needs_clarification,
        "clarification_reasons": list(hyp.clarification_reasons),
        "audio_rescue_used": hyp.audio_rescue_used,
    }
    payload["is_final"] = hyp.is_final
    payload["no_speech"] = not hyp.text and not hyp.error
    if hyp.error:
        payload["error"] = hyp.error
    return payload
