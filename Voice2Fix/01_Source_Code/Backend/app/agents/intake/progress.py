"""Short-lived, per-worker progress snapshots. Never store complaint text or GPS."""
from collections import OrderedDict
from threading import Lock
from time import monotonic

_entries: OrderedDict[tuple[str, str], tuple[float, str, dict[str, int]]] = OrderedDict()
_lock = Lock()
_TTL_SECONDS = 180
_LIMIT = 1024


def publish(user_id: str, request_id: str | None, stage: str, **durations: int) -> None:
    if not request_id:
        return
    with _lock:
        key = user_id, request_id
        _entries[key] = monotonic(), stage, durations
        _entries.move_to_end(key)
        while len(_entries) > _LIMIT:
            _entries.popitem(last=False)


def snapshot(user_id: str, request_id: str) -> dict:
    with _lock:
        key = user_id, request_id
        record = _entries.get(key)
        if not record:
            return {}
        started, stage, durations = record
        elapsed = monotonic() - started
        if elapsed > _TTL_SECONDS:
            del _entries[key]
            return {}
        return {"stage": stage, "elapsed_ms": int(elapsed * 1000), "durations": durations.copy()}
