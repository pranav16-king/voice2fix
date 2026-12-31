"""Exotel turn ordering, provider rotation and cache isolation. No network access."""

import asyncio
import base64
import json
import threading
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.calling import formatter, stream, tts
from app.core import llm, redis_cache
from app.voice.stt import groq


@pytest.fixture(autouse=True)
def isolate(monkeypatch):
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("GROQ_API_KEY", "")
    llm.get_settings.cache_clear()
    redis_cache.reset_for_tests()
    llm.reset_llm_client_for_tests()
    yield
    llm.reset_llm_client_for_tests()
    redis_cache.reset_for_tests()
    llm.get_settings.cache_clear()


def test_phone_turn_uses_fastest_key_then_gemini_then_openrouter(monkeypatch):
    client = llm.LLMClient()
    monkeypatch.setattr(client, "groq_key_chain", lambda *_: [("a", "slow"), ("b", "fast")])
    monkeypatch.setattr(client, "gemini_key_chain", lambda: [("c", "third")])
    monkeypatch.setattr(client, "openrouter_key_chain", lambda: [("d", "last")])
    monkeypatch.setattr(client.settings, "llm_provider", "auto")
    model = client.settings.groq_fast_llm_model
    llm._record_latency("groq", "fast", model, 150)
    llm._record_latency("groq", "slow", model, 900)
    order = []

    def busy(**kw):
        assert 0 < kw["timeout"] <= 2
        order.append(kw["api_key"])
        raise RuntimeError("429")

    def offline(key, **kw):
        order.append(key)
        raise TimeoutError()

    def working(key):
        order.append(key)
        client = MagicMock()
        client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content='{"valid":true}'))], model="auto"
        )
        return client

    monkeypatch.setattr(client, "_call_groq_json", busy)
    monkeypatch.setattr(client, "_get_gemini_sdk", offline)
    monkeypatch.setattr(llm, "_get_openrouter_sdk", working)
    with llm.calling_turn_budget():
        result, _ = client.generate_json("Return JSON", "Test", fast_mode=True)
    assert result == {"valid": True}
    assert order == ["fast", "slow", "third", "last"]
    assert redis_cache.is_key_in_cooldown(f"groq:{model}", "fast")
    assert not redis_cache.is_key_in_cooldown("groq_stt", "fast")
    assert llm._call_deadline.get() is None


def test_speech_failure_tries_next_key_and_isolates_cooldown(monkeypatch):
    calls = []

    def sdk(key):
        def transcribe(**kwargs):
            calls.append(key)
            assert kwargs["timeout"] <= 3
            if key == "first":
                raise TimeoutError()
            return SimpleNamespace(text="No water supply", language="english", segments=[])
        return SimpleNamespace(audio=SimpleNamespace(transcriptions=SimpleNamespace(create=transcribe)))

    monkeypatch.setattr(groq, "_get_groq_sdk", sdk)
    for _ in range(2):
        hyp = groq._sync_groq_transcribe(
            audio_bytes=b"audio", filename="input.wav", mime_type="audio/wav", lang_param="en", prompt="",
            key_chain=[("a", "first"), ("b", "second")], duration_s=1, t0=groq.time.perf_counter(),
            models=groq.GROQ_MODELS, is_final=False,
        )
        assert hyp.text == "No water supply"
    assert calls == ["first", "second", "second"]
    assert redis_cache.is_key_in_cooldown("groq_stt", "first")
    assert not redis_cache.is_key_in_cooldown("groq", "first")


def test_shared_cooldown_uses_fingerprint_and_expires(monkeypatch):
    db = MagicMock()
    pipe = db.pipeline.return_value
    pipe.execute.return_value = [1000]
    monkeypatch.setattr(redis_cache, "get_redis_client", lambda: db)
    clock = MagicMock(return_value=10)
    monkeypatch.setattr(redis_cache, "time", SimpleNamespace(monotonic=clock))
    fp = llm._latency_fingerprint("groq", "test-secret")
    redis_cache.refresh_key_cooldowns([fp])
    assert "test-secret" not in repr(pipe.pttl.call_args)
    assert redis_cache.is_key_in_cooldown("groq", "test-secret")
    clock.return_value = 12
    assert not redis_cache.is_key_in_cooldown("groq", "test-secret")


def test_safe_audio_only(monkeypatch):
    for text in ["CancelledError", "asyncio.CancelledError: task failed", "CancellationError", "HTTP 503"]:
        assert formatter.safe_spoken_text(text, "hi") == formatter.format_voice_retry_prompt("hi")
    assert tts._is_l2_safe_text(formatter.format_language_menu())
    assert tts._is_l2_safe_text(formatter.format_language_selected("mr", has_open_draft=True))
    assert not tts._is_l2_safe_text(formatter.format_language_selected("en", profile_name="Private Caller"))
    assert not tts._is_l2_safe_text("Your harassment complaint is ready")
    monkeypatch.setattr(tts, "cache_get_json", lambda *_: {"v": 1, "rate": "bad"})
    assert tts._l2_get_pcm("broken", sample_rate=8000) is None


def test_speech_during_dtmf_is_drained_in_order(monkeypatch):
    entered = threading.Event()
    release = threading.Event()
    calls = []
    spoken = []
    start = {"event": "start", "stream_sid": "s", "from": "test", "media_format": {"sample_rate": 16000}}
    # A DC step is intentionally removed by the phone high-pass filter.
    import numpy as np
    tone = 6000 * np.sin(2 * np.pi * 440 * np.arange(512 * 12) / 16000)
    audio = base64.b64encode(tone.astype("<i2").tobytes() + bytes(1024 * 34)).decode()
    frames = [
        start, start,
        {"event": "dtmf", "dtmf": {"digit": 3}, "sequence_number": 1},
        {"event": "dtmf", "dtmf": {"digit": 0}, "sequence_number": 2},
        {"event": "media", "media": {"payload": audio}, "sequence_number": 3},
        {"event": "media", "media": {"payload": audio}, "sequence_number": 3},
        {"event": "media", "media": {"payload": audio}, "sequence_number": 4},
        {"event": "dtmf", "dtmf": {"digit": "2"}, "sequence_number": 5},
    ]
    completed = threading.Event()

    async def receive():
        if len(frames) == 4:
            assert await asyncio.to_thread(entered.wait, 2)
        if frames:
            return json.dumps(frames.pop(0))
        release.set()
        assert await asyncio.to_thread(completed.wait, 2)
        return '{"event":"stop"}'

    async def send(payload):
        if json.loads(payload).get("mark", {}).get("name", "").startswith("dtmf:2:"):
            completed.set()

    def turn(**kwargs):
        calls.append(kwargs.get("dtmf_digit") or kwargs["text"])
        if calls[-1] == "0":
            entered.set()
            assert release.wait(2)
        else:
            assert release.is_set()
        return {"reply": "Ready"}

    async def chunks(text, **kwargs):
        spoken.append(text)
        yield bytes(320)

    monkeypatch.setattr(stream, "get_settings", lambda: SimpleNamespace(
        app_env="test", voice_max_turn_seconds=20, exotel_webhook_token=""))
    monkeypatch.setattr(stream, "_ECHO_GUARD_S", 0)
    monkeypatch.setattr(stream, "SileroVADSession", lambda **_: SimpleNamespace(
        is_onnx=True, reset=lambda: None, score_frame=lambda f: float(np.max(np.abs(f)) > 0.05)))
    monkeypatch.setattr(stream, "session_scope", nullcontext)
    monkeypatch.setattr(stream, "_run_record_sync", lambda _: None)
    monkeypatch.setattr(stream, "_select_language_sync", lambda **_: (None, False))
    monkeypatch.setattr(stream, "_run_turn_sync", turn)
    monkeypatch.setattr(stream, "calling_tts_available", lambda: True)
    monkeypatch.setattr(stream, "iter_pcm16_chunks", chunks)
    transcript = SimpleNamespace(
        text="No water supply", language="en", error=None, confidence=.9, speech_ratio=.7, vad_has_speech=True)
    recognize = AsyncMock(side_effect=[asyncio.CancelledError(), transcript])
    monkeypatch.setattr(stream.GroqWhisperSTT, "transcribe_utterance", recognize)
    ws = SimpleNamespace(query_params={}, headers={}, accept=AsyncMock(), receive_text=receive, send_text=send)
    asyncio.run(stream.handle_exotel_stream(ws))
    assert recognize.await_count == 2
    assert calls == ["0", "No water supply", "2"]
    assert spoken.count(formatter.format_language_menu()) <= 1
    assert formatter.format_voice_retry_prompt("en") not in spoken
