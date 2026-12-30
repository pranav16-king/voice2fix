"""Streaming STT protocol and normalized hypothesis contract."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable


@dataclass(frozen=True)
class Hypothesis:
    """Normalized STT transcription result with honest nullable confidence scores."""

    text: str
    language: str
    is_final: bool = True
    confidence: float | None = None
    language_confidence: float | None = None
    provider: str = ""
    model: str = ""
    key_slot: str | None = None
    latency_ms: int = 0
    fallback_used: bool = False
    error: str | None = None
    duration_s: float | None = None
    verbatim_text: str | None = None
    normalized_text: str | None = None
    corrections: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    snr_db: float | None = None
    speech_ratio: float | None = None
    vad_has_speech: bool | None = None
    vad_engine: str | None = None
    denoised: bool = False
    needs_clarification: bool = False
    clarification_reasons: tuple[str, ...] = field(default_factory=tuple)
    audio_rescue_used: bool = False


@runtime_checkable
class StreamingSTT(Protocol):
    """Protocol implemented by utterance and streaming STT adapters."""

    async def transcribe_utterance(
        self,
        audio_bytes: bytes,
        *,
        filename: str = "utterance.webm",
        content_type: str | None = None,
        language: str = "auto",
        hint_text: str = "",
    ) -> Hypothesis:
        """Transcribe a bounded audio utterance."""
        ...

    def transcribe_stream(
        self,
        chunks: AsyncIterator[bytes],
        *,
        language: str = "auto",
        hint_text: str = "",
    ) -> AsyncIterator[Hypothesis]:
        """Yield partial/final hypotheses for a live audio byte stream."""
        ...
