"""Thread-safe L1 (in-process LRU TTL) + L2 (Redis) cache, key cooldowns, and pub/sub helper.

Design choices driven by real Redis Cloud WAN latency measurements (~300 ms/cmd RTT):
- Hot reads hit L1 in <0.1 ms; cold starts, multi-worker replicas, and post-restart
  reads warm from L2 Redis without hitting MongoDB, GoogleTranslator, or LLM APIs.
- L2 writes/deletes/publishes run on a bounded daemon worker thread so conversational
  AI responses and all 6 agents NEVER block waiting on remote Redis round-trips.
- Fails open cleanly to L1-only when Redis is disabled, unconfigured, unreachable,
  or running under isolated unit tests (`APP_ENV=test` unless `ALLOW_LIVE_REDIS_IN_TESTS=1`).
- Never stores, logs, or exposes `REDIS_URL`, credentials, or raw API keys (only SHA-256 hashes).
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import queue
import threading
import time
from collections import OrderedDict
from collections.abc import Iterable
from typing import Any

logger = logging.getLogger("voice2fix.redis")

_LOCK = threading.Lock()
_CLIENT: Any = None
_CLIENT_URL: str | None = None
_INIT_FAILED_UNTIL: float = 0.0
_WRITER_STARTED = False
_WRITE_QUEUE: queue.Queue[tuple[str, tuple[Any, ...]]] = queue.Queue(maxsize=1024)

_L1: OrderedDict[str, tuple[float, str]] = OrderedDict()
_L1_COOLDOWNS: dict[str, float] = {}

_STATS: dict[str, int] = {
    "l1_hits": 0,
    "l2_hits": 0,
    "misses": 0,
    "writes": 0,
    "write_drops": 0,
    "errors": 0,
}

_MAX_L1_DEFAULT = 4096
_PREFIX_DEFAULT = "v2f"
_RETRY_BACKOFF_S = 30.0


def _settings_safe():
    from app.core.config import get_settings

    return get_settings()


def _key_prefix() -> str:
    try:
        return (_settings_safe().redis_key_prefix or _PREFIX_DEFAULT).strip() or _PREFIX_DEFAULT
    except Exception:
        return _PREFIX_DEFAULT


def full_key(namespace: str, key: str) -> str:
    return f"{_key_prefix()}:{namespace}:{key}"


def hash_value(raw: str) -> str:
    return hashlib.sha256((raw or "").encode("utf-8")).hexdigest()


def _is_enabled() -> bool:
    try:
        s = _settings_safe()
        if not bool(getattr(s, "redis_enabled", True)):
            return False
        if not (getattr(s, "redis_url", None) or "").strip():
            return False
        if s.app_env.strip().lower() == "test" and os.environ.get("ALLOW_LIVE_REDIS_IN_TESTS") != "1":
            return _CLIENT is not None  # allow injected fake client in tests
        return True
    except Exception:
        return False


def _ensure_writer_thread() -> None:
    global _WRITER_STARTED
    with _LOCK:
        if _WRITER_STARTED:
            return
        _WRITER_STARTED = True
    t = threading.Thread(target=_writer_loop, name="redis-async-writer", daemon=True)
    t.start()


def _writer_loop() -> None:
    while True:
        try:
            op, args = _WRITE_QUEUE.get()
        except Exception:
            continue
        try:
            client = get_redis_client()
            if client is None:
                continue
            if op == "setex":
                k, ttl_s, payload = args
                client.setex(k, max(1, int(ttl_s)), payload)
            elif op == "delete":
                client.delete(*args)
            elif op == "publish":
                channel, payload = args
                client.publish(channel, payload)
        except Exception as exc:
            _inc("errors")
            logger.debug("Async Redis %s skipped: %s", op, type(exc).__name__)


def _enqueue(op: str, *args: Any) -> None:
    _ensure_writer_thread()
    try:
        _WRITE_QUEUE.put_nowait((op, args))
    except queue.Full:
        _inc("write_drops")


def _inc(field: str) -> None:
    with _LOCK:
        _STATS[field] = _STATS.get(field, 0) + 1


def get_redis_client() -> Any | None:
    """Return shared lazy Redis client or None when disabled/unavailable (never raises)."""
    global _CLIENT, _CLIENT_URL, _INIT_FAILED_UNTIL
    if _CLIENT is not None and _CLIENT_URL == "__TEST__":
        return _CLIENT
    if not _is_enabled():
        return None
    now = time.monotonic()
    with _LOCK:
        if now < _INIT_FAILED_UNTIL:
            return None
    try:
        s = _settings_safe()
        url = (getattr(s, "redis_url", None) or "").strip()
        timeout_s = float(getattr(s, "redis_socket_timeout_s", 2.0) or 2.0)
        with _LOCK:
            if _CLIENT is not None and _CLIENT_URL == url:
                return _CLIENT
        import redis

        client = redis.Redis.from_url(
            url,
            socket_connect_timeout=timeout_s,
            socket_timeout=timeout_s,
            retry_on_timeout=False,
            health_check_interval=30,
            decode_responses=True,
        )
        with _LOCK:
            _CLIENT = client
            _CLIENT_URL = url
        return client
    except Exception as exc:
        _inc("errors")
        with _LOCK:
            _INIT_FAILED_UNTIL = time.monotonic() + _RETRY_BACKOFF_S
        logger.warning("Redis initialization failed (%s); continuing with L1 fallback.", type(exc).__name__)
        return None


def _l1_get(key: str) -> str | None:
    now = time.monotonic()
    with _LOCK:
        entry = _L1.get(key)
        if entry is None:
            return None
        expires_at, payload = entry
        if now >= expires_at:
            _L1.pop(key, None)
            return None
        _L1.move_to_end(key)
        return payload


def _l1_set(key: str, payload: str, ttl_s: int) -> None:
    try:
        max_entries = int(getattr(_settings_safe(), "redis_l1_max_entries", _MAX_L1_DEFAULT))
    except Exception:
        max_entries = _MAX_L1_DEFAULT
    expires_at = time.monotonic() + max(1, int(ttl_s))
    with _LOCK:
        _L1[key] = (expires_at, payload)
        _L1.move_to_end(key)
        while len(_L1) > max_entries:
            _L1.popitem(last=False)


def _l1_del(*keys: str) -> None:
    with _LOCK:
        for k in keys:
            _L1.pop(k, None)


def cache_get_json(namespace: str, key: str, *, allow_l2: bool = True) -> Any | None:
    """Read JSON from L1 (<0.1ms) then L2 Redis, warming L1 on L2 hit."""
    fk = full_key(namespace, key)
    raw = _l1_get(fk)
    if raw is not None:
        _inc("l1_hits")
        try:
            return json.loads(raw)
        except Exception:
            _l1_del(fk)
    if allow_l2:
        client = get_redis_client()
        if client is not None:
            try:
                l2_raw = client.get(fk)
                if l2_raw is not None:
                    _inc("l2_hits")
                    _l1_set(fk, l2_raw, 120)
                    return json.loads(l2_raw)
            except Exception as exc:
                _inc("errors")
                logger.debug("Redis GET failed (%s)", type(exc).__name__)
    _inc("misses")
    return None


def cache_get_many_json(namespace: str, keys: Iterable[str]) -> dict[str, Any]:
    """Resolve local hits first and fetch all remaining keys in one Redis round trip."""
    hits: dict[str, Any] = {}
    missing: dict[str, str] = {}
    for key in dict.fromkeys(keys):
        fk = full_key(namespace, key)
        raw = _l1_get(fk)
        if raw is not None:
            try:
                hits[key] = json.loads(raw)
                _inc("l1_hits")
                continue
            except ValueError:
                _l1_del(fk)
        missing[key] = fk
    if not missing:
        return hits
    client = get_redis_client()
    if client is not None:
        try:
            values = client.mget(list(missing.values()))
            for (key, fk), raw in zip(missing.items(), values):
                if raw is None:
                    continue
                try:
                    hits[key] = json.loads(raw)
                except ValueError:
                    continue
                _l1_set(fk, raw, 120)
                _inc("l2_hits")
        except Exception as exc:
            _inc("errors")
            logger.debug("Redis MGET failed (%s)", type(exc).__name__)
    for key in missing:
        if key not in hits:
            _inc("misses")
    return hits


def cache_set_json(namespace: str, key: str, value: Any, *, ttl_s: int = 300, async_l2: bool = True) -> None:
    """Write JSON to L1 synchronously and L2 Redis asynchronously (non-blocking)."""
    try:
        payload = json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)
    except Exception:
        return
    fk = full_key(namespace, key)
    _l1_set(fk, payload, ttl_s)
    _inc("writes")
    if not _is_enabled() and _CLIENT_URL != "__TEST__":
        return
    if async_l2:
        _enqueue("setex", fk, ttl_s, payload)
    else:
        client = get_redis_client()
        if client is not None:
            try:
                client.setex(fk, max(1, int(ttl_s)), payload)
            except Exception:
                _inc("errors")


def cache_delete(namespace: str, *keys: str) -> None:
    if not keys:
        return
    fks = [full_key(namespace, k) for k in keys]
    _l1_del(*fks)
    if not _is_enabled() and _CLIENT_URL != "__TEST__":
        return
    _enqueue("delete", *fks)


def cache_set_if_absent(namespace: str, key: str, value: Any, *, ttl_s: int = 60) -> bool | None:
    """Atomic SET NX EX helper for distributed coordination; returns None if Redis unavailable."""
    client = get_redis_client()
    if client is None:
        return None
    fk = full_key(namespace, key)
    try:
        payload = json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)
        ok = bool(client.set(fk, payload, nx=True, ex=max(1, int(ttl_s))))
        if ok:
            _l1_set(fk, payload, ttl_s)
        return ok
    except Exception:
        _inc("errors")
        return None


def mark_key_cooldown(provider: str, secret_key: str, *, ttl_s: int = 30) -> None:
    """Mark a throttled/failing provider API key on cooldown using SHA-256 hash only."""
    if not secret_key:
        return
    fp = hash_value(f"{provider}:{secret_key}")[:24]
    fk = full_key("cooldown", fp)
    with _LOCK:
        _L1_COOLDOWNS[fp] = time.monotonic() + max(1, int(ttl_s))
    if _is_enabled() or _CLIENT_URL == "__TEST__":
        _enqueue("setex", fk, ttl_s, "1")


def refresh_key_cooldowns(fingerprints: Iterable[str]) -> None:
    """Fetch remaining TTLs in one background round trip. Never block the request path."""
    client = get_redis_client()
    keys = list(dict.fromkeys(fingerprints))
    if client is None or not keys:
        return
    start = time.monotonic()
    try:
        pipe = client.pipeline(transaction=False)
        for fp in keys:
            pipe.pttl(full_key("cooldown", fp))
        remaining = pipe.execute()
        with _LOCK:
            for fp, ms in zip(keys, remaining):
                if ms > 0:
                    _L1_COOLDOWNS[fp] = max(_L1_COOLDOWNS.get(fp, 0), start + ms / 1000)
    except Exception:
        _inc("errors")


def is_key_in_cooldown(provider: str, secret_key: str) -> bool:
    """Check local cooldowns, including those refreshed from Redis."""
    if not secret_key:
        return False
    fp = hash_value(f"{provider}:{secret_key}")[:24]
    now = time.monotonic()
    with _LOCK:
        exp = _L1_COOLDOWNS.get(fp)
        if exp is not None:
            if now < exp:
                return True
            _L1_COOLDOWNS.pop(fp, None)
    return False


def publish_json(channel: str, payload: dict[str, Any]) -> None:
    """Fire-and-forget Redis Pub/Sub publish for multi-worker SSE fan-out."""
    if not _is_enabled() and _CLIENT_URL != "__TEST__":
        return
    try:
        encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), default=str)
    except Exception:
        return
    _enqueue("publish", full_key("pubsub", channel), encoded)


def health(*, ping: bool = False) -> dict[str, Any]:
    """Return secret-free Redis health summary."""
    try:
        s = _settings_safe()
        configured = bool((getattr(s, "redis_url", None) or "").strip())
        enabled = bool(getattr(s, "redis_enabled", True)) and configured
    except Exception:
        configured = False
        enabled = False

    reachable = False
    latency_ms: float | None = None
    if enabled and (ping or _CLIENT is not None):
        client = get_redis_client()
        if client is not None:
            t0 = time.perf_counter()
            try:
                reachable = bool(client.ping())
                latency_ms = round((time.perf_counter() - t0) * 1000, 1)
            except Exception:
                _inc("errors")
                reachable = False

    with _LOCK:
        stats = dict(_STATS)
        l1_entries = len(_L1)
    return {
        "configured": configured,
        "enabled": enabled,
        "reachable": reachable,
        "mode": "l1_plus_redis" if (enabled and reachable) else ("l1_plus_redis_configured" if enabled else "l1_only"),
        "ping_ms": latency_ms,
        "l1_entries": l1_entries,
        "write_queue_depth": _WRITE_QUEUE.qsize(),
        **stats,
    }


def set_client_for_tests(fake_client: Any | None) -> None:
    global _CLIENT, _CLIENT_URL, _INIT_FAILED_UNTIL
    with _LOCK:
        _CLIENT = fake_client
        _CLIENT_URL = "__TEST__" if fake_client is not None else None
        _INIT_FAILED_UNTIL = 0.0
        _L1.clear()
        _L1_COOLDOWNS.clear()


def reset_for_tests() -> None:
    global _CLIENT, _CLIENT_URL, _INIT_FAILED_UNTIL
    with _LOCK:
        _CLIENT = None
        _CLIENT_URL = None
        _INIT_FAILED_UNTIL = 0.0
        _L1.clear()
        _L1_COOLDOWNS.clear()
        for k in _STATS:
            _STATS[k] = 0
