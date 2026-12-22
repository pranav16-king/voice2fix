"""Thread-safe process-local voice admission and usage guardrails. No audio or text retained."""
from dataclasses import dataclass, field
import threading
from time import monotonic

from .provider import VoiceError

_WINDOW_S = 3600.0
_MAX_ACCOUNTS = 4096
_EVICT_INTERVAL_S = 60.0
_lock = threading.Lock()
_last_evict_at = 0.0


@dataclass
class Usage:
    since: float = field(default_factory=monotonic)
    starts: int = 0
    pcm: int = 0
    chars: int = 0
    active: bool = False

    def _reset_if_expired_locked(self, now: float) -> None:
        if now - self.since >= _WINDOW_S:
            self.since = now
            self.starts = 0
            self.pcm = 0
            self.chars = 0

    def reserve(self, pcm: int = 0, chars: int = 0):
        with _lock:
            self._reset_if_expired_locked(monotonic())
            if self.pcm + pcm > 32000 * 600 or self.chars + chars > 4000:
                raise VoiceError("rate_limit")
            self.pcm += pcm
            self.chars += chars


_accounts: dict[str, Usage] = {}


def _evict_expired_locked(now: float) -> None:
    global _last_evict_at
    if len(_accounts) < 3500 and (now - _last_evict_at) < _EVICT_INTERVAL_S:
        return
    _last_evict_at = now
    for uid, current in list(_accounts.items()):
        if not current.active and (now - current.since) >= _WINDOW_S:
            del _accounts[uid]


def get_budget(user: str) -> Usage:
    """Return per-user hourly budget counter without claiming an exclusive WS slot."""
    now = monotonic()
    with _lock:
        _evict_expired_locked(now)
        if len(_accounts) >= _MAX_ACCOUNTS and user not in _accounts:
            raise VoiceError("rate_limit")
        usage = _accounts.setdefault(user, Usage(since=now))
        usage._reset_if_expired_locked(now)
        return usage


def claim(user: str) -> Usage:
    now = monotonic()
    with _lock:
        _evict_expired_locked(now)
        if len(_accounts) >= _MAX_ACCOUNTS and user not in _accounts:
            raise VoiceError("rate_limit")
        usage = _accounts.setdefault(user, Usage(since=now))
        usage._reset_if_expired_locked(now)
        if usage.active:
            raise VoiceError("busy")
        if usage.starts >= 60:
            raise VoiceError("rate_limit")
        usage.starts += 1
        usage.active = True
        return usage

