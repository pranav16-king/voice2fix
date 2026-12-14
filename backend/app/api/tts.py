"""Text-to-Speech API endpoints powered by k2-fsa/OmniVoice voice cloning."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.core.tts import (
    TTSUnavailableError,
    TTSValidationError,
    resolve_tts_audio_path,
    synthesize_speech,
    tts_health,
)

router = APIRouter(prefix="/api/tts", tags=["tts"])


class SpeakRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=1000)
    language: str | None = Field(default="en")
    speed: float = Field(default=1.0, ge=0.7, le=1.4)
    mode: str = Field(default="blocking", pattern="^(blocking|instant)$")


@router.get("/status")
def get_tts_status() -> dict[str, Any]:
    """Return OmniVoice model download, reference prompt, and cache readiness."""
    return tts_health()


@router.post("/speak")
async def synthesize_tts_post(body: SpeakRequest) -> dict[str, Any]:
    """Synthesize cloned speech audio cleanly off the event loop and return URL metadata."""
    try:
        result = await asyncio.to_thread(
            synthesize_speech,
            body.text,
            language=body.language,
            speed=body.speed,
            mode=body.mode,
        )
    except TTSValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except TTSUnavailableError as exc:
        return {
            "available": False,
            "ready": False,
            "pending": False,
            "provider": "client_tts",
            "audio_url": None,
            "detail": str(exc),
        }

    return {k: v for k, v in result.items() if k != "file_path"}


@router.get("/speak")
async def synthesize_tts_get(
    text: str = Query(..., min_length=1, max_length=1000),
    language: str | None = Query(default="en"),
    speed: float = Query(default=1.0, ge=0.7, le=1.4),
) -> FileResponse:
    """Synthesize (or reuse cached) cloned speech WAV and return it directly."""
    try:
        result = await asyncio.to_thread(
            synthesize_speech,
            text,
            language=language,
            speed=speed,
        )
    except TTSValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except TTSUnavailableError as exc:
        return {
            "available": False,
            "ready": False,
            "pending": False,
            "provider": "client_tts",
            "audio_url": None,
            "detail": str(exc),
        }

    return FileResponse(
        path=result["file_path"],
        media_type="audio/wav",
        filename=f"{result['cache_key']}.wav",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@router.get("/audio/{cache_key}")
def get_cached_tts_audio(cache_key: str) -> FileResponse:
    """Serve a previously synthesized OmniVoice WAV clip cleanly."""
    try:
        path = resolve_tts_audio_path(cache_key)
    except TTSValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return FileResponse(
        path=str(path),
        media_type="audio/wav",
        filename=path.name,
        headers={"Cache-Control": "public, max-age=86400"},
    )


@router.get("/audio/{cache_key}/status")
def get_cached_tts_status(cache_key: str) -> dict[str, bool]:
    """Report whether a background OmniVoice WAV has finished writing."""
    try:
        resolve_tts_audio_path(cache_key)
    except TTSValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except FileNotFoundError:
        return {"ready": False}
    return {"ready": True}
