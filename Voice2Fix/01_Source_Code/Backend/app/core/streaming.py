"""Incremental sentence/phrase chunker for real-time streaming conversational replies.

Guarantees monotonic ordering, natural phrase boundaries, stateful hidden-tag stripping
across arbitrary chunk boundaries, Unicode/Devanagari punctuation preservation, and zero
silent truncation of speakable content.
"""

from __future__ import annotations

import re

_HARD_END_CHARS = frozenset(".!?।॥\n")
_SOFT_BREAK_CHARS = frozenset(",;:—–")
_ABBREVIATIONS = frozenset({"dr", "mr", "mrs", "ms", "st", "no", "vs", "rs", "dept", "ward", "sec"})
_HIDDEN_FIXED_TAGS = ("think", "analysis", "reasoning")
_MIN_SOFT_CLAUSE_CHARS = 48
_MAX_FORCE_FLUSH_CHARS = 180

_HIDDEN_BLOCK_RE = re.compile(
    r"(?is)<(think|analysis|reasoning|tool\w*)\b[^>]*>.*?(?:</\1\s*>|$)|\x60{3}.*?(?:\x60{3}|$)"
)
_HTML_TAG_RE = re.compile(r"</?[A-Za-z][A-Za-z0-9_-]*(?:\s+[^<>]*)?/?>")


def _matches_hidden_tag_name(name: str) -> bool:
    low = name.lower()
    if low in _HIDDEN_FIXED_TAGS:
        return True
    return low.startswith("tool") and all(ch.isalnum() or ch == "_" for ch in low)


def _is_hidden_tag_prefix(prefix: str) -> bool:
    low = prefix.lower()
    if not low:
        return True
    for fixed in _HIDDEN_FIXED_TAGS:
        if fixed.startswith(low):
            return True
    if "tool".startswith(low):
        return True
    if low.startswith("tool"):
        return all(ch.isalnum() or ch == "_" for ch in low)
    return False


def speakable(
    text: str,
    *,
    max_chars: int | None = None,
    max_clauses: int | None = None,
) -> list[str]:
    """Return sanitized public speech clauses without silently dropping text by default."""
    cleaned = _HIDDEN_BLOCK_RE.sub("", text)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"https?://\S+", "", cleaned)
    cleaned = _HTML_TAG_RE.sub("", cleaned)
    cleaned = re.sub(r"[*#_\x60]", "", cleaned)
    if re.search(r"^\s*[\{\[]|[{}]|\x22[^\x22]+\x22\s*:|(?im:^\s*(?:tool|analysis|reasoning)\s*:)", cleaned):
        return []
    cleaned = " ".join(cleaned.split())
    if not cleaned:
        return []
    if max_chars is not None and len(cleaned) > max_chars:
        trimmed = cleaned[:max_chars]
        ws = trimmed.rfind(" ")
        cleaned = trimmed[:ws] if ws > 0 else trimmed
    parts = [part for part in re.split(r"(?<=[.!?।॥])\s+", cleaned) if part]
    if max_clauses is not None:
        return parts[:max_clauses]
    return parts


def clean_speech_segment(text: str) -> str:
    """Strip markdown/URLs/hidden blocks into clean speakable text without truncating."""
    parts = speakable(text, max_chars=None, max_clauses=None)
    return " ".join(parts).strip()


class SentenceChunker:
    """Splits streamed LLM text deltas into completed phrases/sentences once each."""

    def __init__(
        self,
        *,
        min_soft_chars: int = _MIN_SOFT_CLAUSE_CHARS,
        max_clause_chars: int = _MAX_FORCE_FLUSH_CHARS,
    ) -> None:
        self._buf = ""
        self._tag_state = "TEXT"  # TEXT | MAYBE_OPEN | IN_OPEN_TAG | IN_HIDDEN | MAYBE_CLOSE
        self._active_tag: str | None = None
        self._tag_buf = ""
        self._open_prev_slash = False
        self._min_soft = max(24, min_soft_chars)
        self._max_clause = max(80, max_clause_chars)
        self.emitted_count = 0

    def _strip_hidden_tags(self, chunk: str) -> str:
        """Drop <think>, <analysis>, <reasoning>, and <tool...> blocks across arbitrary splits."""
        out: list[str] = []
        for ch in chunk:
            state = self._tag_state
            if state == "TEXT":
                if ch == "<":
                    self._tag_state = "MAYBE_OPEN"
                    self._tag_buf = "<"
                else:
                    out.append(ch)
            elif state == "MAYBE_OPEN":
                body = self._tag_buf[1:]
                if ch == ">":
                    if _matches_hidden_tag_name(body):
                        self._active_tag = body.lower()
                        self._tag_state = "IN_HIDDEN"
                    else:
                        out.append(self._tag_buf + ch)
                        self._tag_state = "TEXT"
                    self._tag_buf = ""
                elif ch.isspace():
                    if _matches_hidden_tag_name(body):
                        self._active_tag = body.lower()
                        self._tag_state = "IN_OPEN_TAG"
                        self._open_prev_slash = False
                    else:
                        out.append(self._tag_buf + ch)
                        self._tag_state = "TEXT"
                    self._tag_buf = ""
                elif ch == "/":
                    if _matches_hidden_tag_name(body):
                        self._active_tag = body.lower()
                        self._tag_state = "IN_OPEN_TAG"
                        self._open_prev_slash = True
                    else:
                        out.append(self._tag_buf + ch)
                        self._tag_state = "TEXT"
                    self._tag_buf = ""
                elif ch == "<":
                    out.append(self._tag_buf)
                    self._tag_buf = "<"
                else:
                    candidate = body + ch
                    if _is_hidden_tag_prefix(candidate):
                        self._tag_buf += ch
                    else:
                        out.append(self._tag_buf + ch)
                        self._tag_buf = ""
                        self._tag_state = "TEXT"
            elif state == "IN_OPEN_TAG":
                if ch == ">":
                    if self._open_prev_slash:
                        # Self-closing hidden tag like <tool_call />
                        self._active_tag = None
                        self._tag_state = "TEXT"
                    else:
                        self._tag_state = "IN_HIDDEN"
                    self._open_prev_slash = False
                elif ch == "/":
                    self._open_prev_slash = True
                elif not ch.isspace():
                    self._open_prev_slash = False
            elif state == "IN_HIDDEN":
                if ch == "<":
                    self._tag_state = "MAYBE_CLOSE"
                    self._tag_buf = "<"
            elif state == "MAYBE_CLOSE":
                expected = f"</{self._active_tag or ''}"
                if ch == ">":
                    stripped = self._tag_buf.rstrip()
                    if stripped.lower() == expected.lower():
                        self._active_tag = None
                        self._tag_state = "TEXT"
                    else:
                        self._tag_state = "IN_HIDDEN"
                    self._tag_buf = ""
                elif ch == "<":
                    self._tag_buf = "<"
                else:
                    next_buf = self._tag_buf + ch
                    if len(next_buf) <= len(expected) and expected.lower().startswith(next_buf.lower()):
                        self._tag_buf = next_buf
                    elif next_buf.lower().startswith(expected.lower()) and ch.isspace():
                        self._tag_buf = next_buf
                    else:
                        self._tag_buf = ""
                        self._tag_state = "IN_HIDDEN"
        return "".join(out)

    def _is_real_sentence_end(self, buf: str, idx: int) -> bool:
        ch = buf[idx]
        if ch in ("!", "?", "।", "॥", "\n"):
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
            if ws == -1:
                ws = buf.rfind(" ", 0, self._max_clause)
            if ws != -1:
                return ws + 1
            return self._max_clause
        return None

    def _emit_buffer_ready(self) -> list[str]:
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

    def push_visible(self, delta: str) -> tuple[str, list[str]]:
        """Filter once so display, history and speech share the same visible text."""
        visible = self._strip_hidden_tags(delta)
        if not visible:
            return "", []
        self._buf += visible
        return visible, self._emit_buffer_ready()

    def push(self, delta: str) -> list[str]:
        return self.push_visible(delta)[1]

    def finish_visible(self) -> str:
        """Return a trailing literal comparison sign, never an open private block."""
        trailing = ""
        if self._tag_state == "MAYBE_OPEN" and self._tag_buf:
            body = self._tag_buf[1:]
            if not _matches_hidden_tag_name(body):
                trailing = self._tag_buf
                self._buf += trailing
            self._tag_buf = ""
            self._tag_state = "TEXT"
        return trailing

    def flush(self) -> list[str]:
        """Flush any remaining trailing text at end-of-stream without dropping content."""
        self.finish_visible()
        in_hidden = self._tag_state in ("IN_HIDDEN", "IN_OPEN_TAG", "MAYBE_CLOSE")
        self._tag_buf = ""
        if in_hidden:
            self._active_tag = None
            self._tag_state = "TEXT"

        emitted: list[str] = []
        while self._buf.strip():
            cut = self._find_split_index()
            if cut is None:
                raw_seg = self._buf.strip()
                self._buf = ""
                cleaned = clean_speech_segment(raw_seg)
                if cleaned:
                    self.emitted_count += 1
                    emitted.append(cleaned)
                break
            raw_seg = self._buf[:cut].strip()
            self._buf = self._buf[cut:].lstrip()
            cleaned = clean_speech_segment(raw_seg)
            if cleaned:
                self.emitted_count += 1
                emitted.append(cleaned)
        self._buf = ""
        return emitted
