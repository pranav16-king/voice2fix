"""VoiceSession actor with synchronous superseding, bounded dedupe, and commit isolation.

Never stores or logs raw citizen speech or transcripts.
"""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any

MAX_FINAL_UTTERANCE_DEDUPE = 256


@dataclass(frozen=True)
class TurnKey:
    """Monotonic identity tuple scoping read-only work and streaming output to one turn."""

    voice_session_id: str
    epoch: int
    generation_id: int
    utterance_id: str


class VoiceSession:
    """Single-session actor coordinating cancellable read-only work vs durable commits."""

    def __init__(
        self,
        *,
        voice_session_id: str,
        user_id: str,
        chat_session_id: str,
        epoch: int = 0,
        max_dedupe: int = MAX_FINAL_UTTERANCE_DEDUPE,
    ) -> None:
        if not voice_session_id.strip():
            raise ValueError("voice_session_id is required.")
        if not user_id.strip():
            raise ValueError("user_id is required.")
        if not chat_session_id.strip():
            raise ValueError("chat_session_id is required.")
        if epoch < 0:
            raise ValueError("epoch must be non-negative.")

        self.voice_session_id = voice_session_id.strip()
        self.user_id = user_id.strip()
        self.chat_session_id = chat_session_id.strip()
        self.epoch = int(epoch)
        self.generation_id = 0
        self.closed = False
        self.last_supersede_reason: str | None = None

        self._max_dedupe = max(1, int(max_dedupe))
        self._final_utterances: OrderedDict[str, None] = OrderedDict()
        self._read_only_tasks: dict[str, asyncio.Task[Any]] = {}
        self._commit_tasks: set[asyncio.Task[Any]] = set()

    def current_turn_key(self, utterance_id: str) -> TurnKey:
        """Build a TurnKey at the session's current epoch and generation without bumping."""
        return TurnKey(
            voice_session_id=self.voice_session_id,
            epoch=self.epoch,
            generation_id=self.generation_id,
            utterance_id=utterance_id,
        )

    def begin_turn(self, utterance_id: str, *, reason: str = "new_turn") -> TurnKey:
        """Synchronously supersede prior read-only work and return a fresh TurnKey."""
        if self.closed:
            raise RuntimeError("Cannot begin a turn on a closed VoiceSession.")
        self.supersede(reason=reason)
        return self.current_turn_key(utterance_id)

    def is_current(self, key: TurnKey) -> bool:
        """Return True iff key matches this open session's active epoch and generation."""
        return (
            not self.closed
            and key.voice_session_id == self.voice_session_id
            and key.epoch == self.epoch
            and key.generation_id == self.generation_id
        )

    def supersede(self, reason: str = "superseded", *, bump_epoch: bool = False) -> int:
        """Synchronously invalidate current generation and cancel ONLY read-only tasks.

        In-flight durable commit tasks are intentionally preserved and never cancelled.
        """
        self.generation_id += 1
        if bump_epoch:
            self.epoch += 1
        self.last_supersede_reason = reason
        to_cancel = list(self._read_only_tasks.values())
        self._read_only_tasks.clear()
        for task in to_cancel:
            if not task.done():
                task.cancel()
        return self.generation_id

    def record_final_utterance(self, utterance_id: str) -> bool:
        """Record a finalized utterance id in a bounded LRU window.

        Returns True if newly recorded, False if it is a duplicate within the window.
        """
        uid = (utterance_id or "").strip()
        if not uid:
            raise ValueError("utterance_id must not be blank.")
        if uid in self._final_utterances:
            self._final_utterances.move_to_end(uid)
            return False
        self._final_utterances[uid] = None
        while len(self._final_utterances) > self._max_dedupe:
            self._final_utterances.popitem(last=False)
        return True

    def has_final_utterance(self, utterance_id: str) -> bool:
        """Return True if utterance_id is currently present in the bounded dedupe window."""
        return (utterance_id or "").strip() in self._final_utterances

    def register_read_only_task(
        self,
        name: str,
        task: asyncio.Task[Any],
        *,
        key: TurnKey | None = None,
    ) -> bool:
        """Track a cancellable read-only task (STT, LLM draft prose, RAG lookup).

        Cancels immediately and returns False if the session is closed or key is stale.
        """
        if self.closed or (key is not None and not self.is_current(key)):
            if not task.done():
                task.cancel()
            return False

        prev = self._read_only_tasks.pop(name, None)
        if prev is not None and prev is not task and not prev.done():
            prev.cancel()

        self._read_only_tasks[name] = task

        def _cleanup(done_task: asyncio.Task[Any]) -> None:
            if self._read_only_tasks.get(name) is done_task:
                self._read_only_tasks.pop(name, None)

        task.add_done_callback(_cleanup)
        return True

    def register_commit_task(self, task: asyncio.Task[Any]) -> asyncio.Task[Any]:
        """Track a non-cancellable durable write task (isolated from supersede/close)."""
        self._commit_tasks.add(task)
        task.add_done_callback(self._commit_tasks.discard)
        return task

    async def wait_for_commits(self) -> list[Any]:
        """Await all currently registered durable commit tasks without cancelling them."""
        pending = [t for t in self._commit_tasks if not t.done()]
        if not pending:
            return []
        return list(await asyncio.gather(*pending, return_exceptions=True))

    def close(self) -> None:
        """Idempotently close session and cancel read-only tasks without cancelling commits."""
        if self.closed:
            return
        self.closed = True
        self.supersede(reason="closed")

    def stats(self) -> dict[str, Any]:
        """Return non-PII diagnostic counters for observability."""
        return {
            "voice_session_id": self.voice_session_id,
            "epoch": self.epoch,
            "generation_id": self.generation_id,
            "closed": self.closed,
            "dedupe_count": len(self._final_utterances),
            "read_only_tasks": len(self._read_only_tasks),
            "commit_tasks": len(self._commit_tasks),
        }
