"""TTS adapter protocol and phrase/chunk data contracts."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class SpeechPhrase:
    """Single sanitized phrase queued for synthesis."""

    text: str
    language: str
    turn_key: str | None = None
    seq: int = 0
    is_final: bool = False
    voice: str | None = None


@dataclass(frozen=True)
class AudioChunk:
    """Encoded or PCM audio chunk emitted by a server-side TTS adapter."""

    data: bytes
    sample_rate: int = 24000
    channels: int = 1
    encoding: str = "pcm_s16le"
    seq: int = 0
    is_last: bool = False


@runtime_checkable
class TTSAdapter(Protocol):
    """Protocol implemented by server-side streaming TTS adapters."""

    provider_name: str

    def is_available(self) -> bool:
        """Return True only when required SDKs and credentials are configured."""
        ...

    def synthesize(self, phrase: SpeechPhrase) -> AsyncIterator[AudioChunk]:
        """Yield audio chunks for a sanitized SpeechPhrase."""
        ...
