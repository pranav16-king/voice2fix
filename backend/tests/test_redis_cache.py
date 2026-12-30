"""Unit tests for L1+L2 Redis cache, SHA-256 LLM key cooldowns, fail-open behavior, and secret-free health."""

from __future__ import annotations

import json
import time
from typing import Any
from unittest.mock import patch

from app.core import redis_cache
from app.core.llm import LLMClient


class _FakeRedis:
    def __init__(self) -> None:
        self.store: dict[str, str] = {}
        self.published: list[tuple[str, str]] = []
        self.fail = False

    def ping(self) -> bool:
        if self.fail:
            raise ConnectionError("redis down")
        return True

    def get(self, key: str) -> str | None:
        if self.fail:
            raise ConnectionError("redis down")
        return self.store.get(key)

    def setex(self, key: str, _ttl: int, value: str) -> bool:
        if self.fail:
            raise ConnectionError("redis down")
        self.store[key] = value
        return True

    def mget(self, keys: list[str]) -> list[str | None]:
        return [self.get(key) for key in keys]


    def set(self, key: str, value: str, *, nx: bool = False, ex: int | None = None) -> bool:
        if self.fail:
            raise ConnectionError("redis down")
        if nx and key in self.store:
            return False
        self.store[key] = value
        return True

    def delete(self, *keys: str) -> int:
        cnt = 0
        for k in keys:
            if k in self.store:
                self.store.pop(k)
                cnt += 1
        return cnt

    def publish(self, channel: str, payload: str) -> int:
        self.published.append((channel, payload))
        return 1


def test_translation_batch_keeps_order_and_duplicates_across_cache_layers(monkeypatch):
    from app.core import translate

    redis_cache.reset_for_tests()
    fake = _FakeRedis()
    redis_cache.set_client_for_tests(fake)
    monkeypatch.setattr(translate, "_MEM_CACHE", translate._MEM_CACHE.copy())
    translate._MEM_CACHE.clear()
    hot = translate.make_cache_key("en", "mr", "first")
    cold = translate.make_cache_key("en", "mr", "second")
    redis_cache.cache_set_json("translate", hot, {"t": "A"}, async_l2=False)
    fake.store[redis_cache.full_key("translate", cold)] = '{"t":"B"}'
    try:
        with patch.object(fake, "mget", wraps=fake.mget) as get_many:
            output = translate.translate_texts(["second", "first", "", "second"], source="en", target="mr")
            get_many.assert_called_once_with([redis_cache.full_key("translate", cold)])
        assert output["translations"] == ["B", "A", "", "B"]
        assert output["cache_hits"] == 4
        fake.fail = True
        assert redis_cache.cache_get_many_json("translate", [hot, cold, "missing"]) == {
            hot: {"t": "A"}, cold: {"t": "B"}
        }
    finally:
        redis_cache.reset_for_tests()


def test_l1_and_l2_read_through_and_invalidation():
    redis_cache.reset_for_tests()
    fake = _FakeRedis()
    redis_cache.set_client_for_tests(fake)

    # Seed L2 only (simulate another worker or post-restart cache)
    fk = redis_cache.full_key("intent", "abc")
    fake.store[fk] = json.dumps({"intent": "query", "confidence": 0.95})
    hit1 = redis_cache.cache_get_json("intent", "abc")
    assert hit1 == {"intent": "query", "confidence": 0.95}
    assert redis_cache.health()["l2_hits"] == 1

    # Second read hits L1 directly (<0.1ms) without another L2 hit
    hit2 = redis_cache.cache_get_json("intent", "abc")
    assert hit2 == hit1
    assert redis_cache.health()["l1_hits"] == 1

    # Sync write + delete
    redis_cache.cache_set_json("master_categories", "all:all", {"total": 30}, ttl_s=60, async_l2=False)
    assert redis_cache.cache_get_json("master_categories", "all:all") == {"total": 30}
    redis_cache.cache_delete("master_categories", "all:all")
    assert redis_cache.cache_get_json("master_categories", "all:all", allow_l2=False) is None
    redis_cache.reset_for_tests()


def test_cooldown_hashes_secret_keys_and_reorders_llm_pool():
    redis_cache.reset_for_tests()
    fake = _FakeRedis()
    redis_cache.set_client_for_tests(fake)

    secret_a = "gsk_TEST_FAKE_KEY_AAA"
    secret_b = "gsk_TEST_FAKE_KEY_BBB"
    redis_cache.mark_key_cooldown("groq", secret_a, ttl_s=30)
    time.sleep(0.05)

    # Raw secret key must NEVER appear in Redis store keys or values
    assert all(secret_a not in k and secret_a not in v for k, v in fake.store.items())
    assert redis_cache.is_key_in_cooldown("groq", secret_a) is True
    assert redis_cache.is_key_in_cooldown("groq", secret_b) is False

    # Verify LLMClient deprioritizes cooled key instead of dropping entire pool
    class _StubSettings:
        groq_api_key_intake = secret_a
        groq_api_key_fallback = secret_b
        groq_api_key_extra = None
        groq_api_key_extra2 = None
        groq_api_key = None
        groq_api_key_arena = None
        groq_api_key_pillars = None
        groq_api_key_synth = None
        openrouter_api_key = None
        openrouter_api_key_2 = None

    client = LLMClient(agent_name="intake", settings=_StubSettings())  # type: ignore[arg-type]
    ordered = [slot for slot, _ in client.groq_key_chain("intake")]
    assert ordered == ["GROQ_API_KEY_FALLBACK", "GROQ_API_KEY_INTAKE"]
    redis_cache.reset_for_tests()


def test_fail_open_when_redis_unreachable_and_health_hides_credentials():
    redis_cache.reset_for_tests()
    fake = _FakeRedis()
    fake.fail = True
    redis_cache.set_client_for_tests(fake)

    assert redis_cache.cache_get_json("intent", "missing") is None
    redis_cache.cache_set_json("intent", "k1", {"intent": "grievance"}, ttl_s=60, async_l2=False)
    assert redis_cache.cache_get_json("intent", "k1") == {"intent": "grievance"}
    assert redis_cache.cache_set_if_absent("idem", "op1", {"status": "PENDING"}, ttl_s=30) is None

    summary = redis_cache.health(ping=True)
    assert summary["reachable"] is False
    dump = json.dumps(summary).lower()
    assert "redis://" not in dump
    assert "password" not in dump
    redis_cache.reset_for_tests()
