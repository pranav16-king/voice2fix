"""Versioned voice event envelope (v1) and monotonic sequence/epoch validator."""

from __future__ import annotations

import threading
import time
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class VoiceEventEnvelope(BaseModel):
    """Canonical v1 envelope for real-time voice control and transcript events."""

    model_config = ConfigDict(extra="forbid")

    version: Literal["v1"] = "v1"
    voice_session_id: str = Field(min_length=1, max_length=64)
    epoch: int = Field(ge=0)
    seq: int = Field(ge=0)
    event_type: str = Field(min_length=1, max_length=64)
    turn_id: str | None = Field(default=None, max_length=64)
    utterance_id: str | None = Field(default=None, max_length=64)
    generation_id: int | None = Field(default=None, ge=0)
    ts_ms: int = Field(default_factory=lambda: int(time.time() * 1000), ge=0)
    payload: dict[str, Any] = Field(default_factory=dict)

    @field_validator("voice_session_id", "event_type")
    @classmethod
    def _reject_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be blank.")
        return cleaned


class SequenceTracker:
    """Rejects wrong-session, stale-epoch, duplicate, and out-of-order voice events."""

    def __init__(self, voice_session_id: str, *, initial_epoch: int = 0) -> None:
        if not voice_session_id or not voice_session_id.strip():
            raise ValueError("voice_session_id is required.")
        if initial_epoch < 0:
            raise ValueError("initial_epoch must be non-negative.")
        self.voice_session_id = voice_session_id.strip()
        self._epoch = int(initial_epoch)
        self._last_seq: int | None = None
        self._lock = threading.Lock()

    @property
    def epoch(self) -> int:
        with self._lock:
            return self._epoch

    @property
    def last_seq(self) -> int | None:
        with self._lock:
            return self._last_seq

    def advance_epoch(self, new_epoch: int | None = None) -> int:
        """Advance session epoch synchronously and reset sequence cursor for the new epoch."""
        with self._lock:
            if new_epoch is None:
                self._epoch += 1
            else:
                if new_epoch <= self._epoch:
                    raise ValueError(f"New epoch {new_epoch} must exceed current epoch {self._epoch}.")
                self._epoch = int(new_epoch)
            self._last_seq = None
            return self._epoch

    def accept(self, envelope: VoiceEventEnvelope) -> tuple[bool, str | None]:
        """Validate and advance cursor for envelope; returns (accepted, reject_reason)."""
        with self._lock:
            if envelope.voice_session_id != self.voice_session_id:
                return False, "wrong_session"
            if envelope.epoch < self._epoch:
                return False, "stale_epoch"
            if envelope.epoch > self._epoch:
                self._epoch = envelope.epoch
                self._last_seq = envelope.seq
                return True, None
            if self._last_seq is not None:
                if envelope.seq == self._last_seq:
                    return False, "duplicate_seq"
                if envelope.seq < self._last_seq:
                    return False, "out_of_order_seq"
            self._last_seq = envelope.seq
            return True, None
