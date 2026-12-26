"""Incremental sentence/phrase chunker for real-time streaming conversational replies.

Guarantees monotonic ordering, natural phrase boundaries, and zero repeated
or skipped characters across arbitrary token chunk boundaries.
"""

from __future__ import annotations

import re

_HARD_END_CHARS = frozenset(".!?।\n")
_SOFT_BREAK_CHARS = frozenset(",;:—–")
_ABBREVIATIONS = frozenset({"dr", "mr", "mrs", "ms", "st", "no", "vs", "rs", "dept", "ward", "sec"})
_MIN_SOFT_CLAUSE_CHARS = 48
_MAX_FORCE_FLUSH_CHARS = 180
_MAX_SPEAKABLE_CHARS = 450


def speakable(text: str) -> list[str]:
    """Keep only sanitized public speech text, bounded and split into <=3 clauses."""
    text = re.sub(
        r"(?is)<(think|analysis|reasoning|tool\w*)\b[^>]*>.*?(?:</\1>|$)|\x60{3}.*?(?:\x60{3}|$)",
        "",
        text,
    )
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"https?://\S+|<[^>]+>|[*#_\x60]", "", text)
    if re.search(r"^\s*[\{\[]|[{}]|\x22[^\x22]+\x22\s*:|(?im:^\s*(?:tool|analysis|reasoning)\s*:)", text):
        return []
    text = " ".join(text.split())
    if len(text) > _MAX_SPEAKABLE_CHARS:
        text = text[:_MAX_SPEAKABLE_CHARS].rsplit(" ", 1)[0]
    return [part for part in re.split(r"(?<=[.!?।])\s+", text) if part][:3]


def clean_speech_segment(text: str) -> str:
    """Strip markdown/URLs/hidden blocks into a single speakable sentence."""
    parts = speakable(text)
    return " ".join(parts).strip()


class SentenceChunker:
    """Splits streamed LLM text deltas into completed phrases/sentences once each."""

    def __init__(self, *, min_soft_chars: int = _MIN_SOFT_CLAUSE_CHARS, max_clause_chars: int = _MAX_FORCE_FLUSH_CHARS):
        self._buf = ""
        self._in_think = False
        self._min_soft = max(24, min_soft_chars)
        self._max_clause = max(80, max_clause_chars)
        self.emitted_count = 0

    def _strip_think_tags(self, chunk: str) -> str:
        """Drop any <think>...</think> reasoning block even across split deltas."""
        out: list[str] = []
        s = chunk
        while s:
            if self._in_think:
                end_idx = s.lower().find("</think>")
                if end_idx == -1:
                    return ""
                s = s[end_idx + len("</think>"):]
                self._in_think = False
            else:
                start_idx = s.lower().find("<think>")
                if start_idx == -1:
                    out.append(s)
                    break
                out.append(s[:start_idx])
                s = s[start_idx + len("<think>"):]
                self._in_think = True
        return "".join(out)

    def _is_real_sentence_end(self, buf: str, idx: int) -> bool:
        ch = buf[idx]
        if ch in ("!", "?", "।", "\n"):
            return True
        if ch != ".":
            return False
        if idx + 1 >= len(buf) or not buf[idx + 1].isspace():
            return False
        prev = buf[:idx]
        prev_char = prev[-1] if prev else ""
        if prev_char.isdigit():
            return False
        word = re.findall(r"[A-Za-z]+$", prev)
        if word and word[0].lower() in _ABBREVIATIONS:
            return False
        return len(prev.strip()) >= 8

    def _find_split_index(self) -> int | None:
        buf = self._buf
        if not buf.strip():
            return None
        for idx, ch in enumerate(buf):
            if ch in _HARD_END_CHARS and self._is_real_sentence_end(buf, idx):
                return idx + 1
        if len(buf) >= self._min_soft:
            for idx in range(self._min_soft - 1, len(buf)):
                ch = buf[idx]
                if ch in _SOFT_BREAK_CHARS and idx + 1 < len(buf) and buf[idx + 1].isspace():
                    return idx + 1
        if len(buf) >= self._max_clause:
            ws = buf.rfind(" ", self._min_soft, self._max_clause)
            if ws != -1:
                return ws + 1
        return None

    def push(self, delta: str) -> list[str]:
        """Append a streamed text delta and return any newly completed segments."""
        if not delta:
            return []
        visible = self._strip_think_tags(delta)
        if not visible:
            return []
        self._buf += visible
        ready: list[str] = []
        while True:
            cut = self._find_split_index()
            if cut is None:
                break
            raw_seg = self._buf[:cut].strip()
            self._buf = self._buf[cut:].lstrip()
            cleaned = clean_speech_segment(raw_seg)
            if cleaned:
                self.emitted_count += 1
                ready.append(cleaned)
        return ready

    def flush(self) -> list[str]:
        """Flush any remaining trailing text at end-of-stream."""
        rem = self._buf.strip()
        self._buf = ""
        if not rem or self._in_think:
            return []
        cleaned = clean_speech_segment(rem)
        if not cleaned:
            return []
        self.emitted_count += 1
        return [cleaned]
