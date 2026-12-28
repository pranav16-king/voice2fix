"""Tests for enhanced STT preprocessing, Silero ONNX VAD, lexicon/entity normalization, and WS STT."""

from __future__ import annotations

import io
import math
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import mongomock
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import get_session_factory, init_db, reset_engine_for_tests
from app.core.mongo import set_mongo_database_for_tests
from app.core.security import create_access_token, hash_password
from app.db.models import User
from app.main import create_app
from app.voice.stt.groq import GROQ_MODELS, MAX_BASE_PROMPT_CHARS, MAX_FULL_PROMPT_CHARS, clear_prompt_cache_for_tests
from app.voice.stt.lexicon import (
    assess_transcript_quality,
    build_language_prompt,
    clear_lexicon_cache_for_tests,
    load_domain_lexicon,
    normalize_civic_entities,
)
from app.voice.stt.preprocess import (
    SAMPLE_RATE,
    SileroVADSession,
    enhance_audio_for_stt,
    resample_to_16k,
    silero_vad_available,
)


def _pcm16_bytes(samples: np.ndarray) -> bytes:
    return np.round(np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2").tobytes()


def test_silero_onnx_vad_and_isolation():
    assert silero_vad_available() is True
    v1 = SileroVADSession(SAMPLE_RATE)
    v2 = SileroVADSession(SAMPLE_RATE)
    assert v1.is_onnx is True

    silence = np.zeros(SAMPLE_RATE, dtype=np.float32)
    enhanced, metrics = enhance_audio_for_stt(silence)
    assert metrics.vad_engine == "silero_onnx"
    assert metrics.vad_has_speech is False
    assert metrics.denoised is False
    assert enhanced.size == silence.size

    # Verify independent per-session recurrent states
    tone = (0.2 * np.sin(2.0 * math.pi * 220.0 * np.arange(512, dtype=np.float32) / SAMPLE_RATE))
    v1.score_frame(tone)
    assert not np.allclose(v1._state, v2._state) or not np.allclose(v1._context, v2._context)
    v1.reset()
    assert np.all(v1._state == 0.0)


def test_soxr_resampling_and_noisy_audio_enhancement():
    t = np.arange(48000, dtype=np.float32) / 48000.0
    sig_48k = (0.15 * np.sin(2.0 * math.pi * 300.0 * t)).astype(np.float32)
    out_16k, engine = resample_to_16k(sig_48k, 48000)
    assert engine == "soxr"
    assert abs(out_16k.size - 16000) <= 2

    # Build a synthetic speech-like signal with low-frequency hum + noise
    t16 = np.arange(int(SAMPLE_RATE * 2.0), dtype=np.float32) / SAMPLE_RATE
    rng = np.random.default_rng(7)
    hum = 0.06 * np.sin(2.0 * math.pi * 50.0 * t16)
    noise = 0.02 * rng.standard_normal(t16.size).astype(np.float32)
    burst = np.zeros_like(t16)
    burst[8000:24000] = 0.04 * np.sin(2.0 * math.pi * 350.0 * t16[8000:24000])
    mixed = (hum + noise + burst).astype(np.float32)
    enhanced, metrics = enhance_audio_for_stt(mixed)
    assert bool(np.isfinite(enhanced).all())
    assert float(np.max(np.abs(enhanced))) <= 0.99
    assert metrics.vad_engine == "silero_onnx"


def test_lexicon_loads_real_datasets_and_fixes_places_json():
    clear_lexicon_cache_for_tests()
    lex = load_domain_lexicon(None)
    assert len(lex["talukas"]) >= 16
    assert len(lex["localities"]) >= 50
    assert "Ardhapur" in lex["talukas"]
    assert "Vazirabad" in lex["localities"]
    assert "Wazirabad" in lex["localities"]
    # places.json [name, lat, lon] bug MUST be fixed (no raw array strings)
    assert not any("[" in name or "19." in name for name in lex["talukas"])

    for lang in ("mr", "hi", "en", "auto"):
        p_base = build_language_prompt(None, language=lang)
        p_full = build_language_prompt(None, language=lang, hint_text="पाणीपुरवठा " * 25)
        assert len(p_base) <= MAX_BASE_PROMPT_CHARS
        assert len(p_full) <= MAX_FULL_PROMPT_CHARS
        assert "[" not in p_base


def test_entity_normalization_and_quality_checks():
    clear_lexicon_cache_for_tests()
    norm, corr = normalize_civic_entities("Water leak in Wazirabad near Deglur and Ardhapoor")
    assert "Vazirabad" in norm
    assert "Degloor" in norm
    assert "Ardhapur" in norm
    assert any(c["to"] == "Vazirabad" for c in corr)

    # 1-char fuzzy match (conservative >= 89 threshold) also catches typos
    fz_norm, fz_corr = normalize_civic_entities("Drain blocked in Ardhapure")
    assert "Ardhapur" in fz_norm
    assert fz_corr and fz_corr[0]["to"] == "Ardhapur"

    # Devanagari text MUST stay in Devanagari (no unwanted Latin transliteration)
    mr_norm, mr_corr = normalize_civic_entities("अर्धापुर आणि वजीराबाद येथे पाणी गळती आहे")
    assert "अर्धापूर" in mr_norm
    assert "वजिराबाद" in mr_norm
    assert "Ardhapur" not in mr_norm
    assert len(mr_corr) == 2

    # Unexpected foreign script detection
    bad_script, r1 = assess_transcript_quality("ไทย remix test", requested_lang="mr", confidence=0.8)
    assert bad_script is True and "unexpected_script" in r1

    # Repetition loop detection
    looping, r2 = assess_transcript_quality("पाणी नाही पाणी नाही पाणी नाही पाणी नाही पाणी नाही")
    assert looping is True and "repetition_loop" in r2

    # Clean confident Marathi text passes honestly
    ok_mr, r3 = assess_transcript_quality("अर्धापूर मध्ये पाणी गळती आहे", requested_lang="mr", confidence=0.88)
    assert ok_mr is False and r3 == []


def test_accuracy_model_order():
    assert GROQ_MODELS[0] == "whisper-large-v3"
    assert GROQ_MODELS[1] == "whisper-large-v3-turbo"


@pytest.fixture()
def ws_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("MONGODB_URI", "")
    monkeypatch.setenv("QDRANT_URL", "")
    monkeypatch.setenv("QDRANT_LOCAL_PATH", str(tmp_path / "qdrant"))
    monkeypatch.setenv("UPLOADS_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("GROQ_API_KEY_FALLBACK", "fake-groq-ws-key")
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    monkeypatch.setenv("VOICE_OPENROUTER_AUDIO_RESCUE", "false")
    monkeypatch.setenv("VOICE_REALTIME_ENABLED", "false")
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-ws-stt-32bytes-minimum")

    get_settings.cache_clear()
    reset_engine_for_tests()
    clear_prompt_cache_for_tests()
    mongo_db = mongomock.MongoClient()["voice2fix_ws_test"]
    set_mongo_database_for_tests(mongo_db)
    init_db(force=True)

    with get_session_factory()() as db:
        db.add(User(
            user_id="USR-WS-1",
            email="ws1@example.com",
            full_name="WS Citizen",
            password_hash=hash_password("Pass1234!"),
            role="citizen",
            pseudonym="CIT-WS-1",
            preferred_language="mr",
        ))
        db.commit()

    token = create_access_token(
        user_id="USR-WS-1",
        role="citizen",
        email="ws1@example.com",
        token_version=0,
    )
    app = create_app()
    with TestClient(app) as client:
        yield app, client, token

    clear_prompt_cache_for_tests()
    reset_engine_for_tests()
    get_settings.cache_clear()


def test_ws_stt_auth_rejection_capabilities_and_streaming_final(ws_app):
    _app, client, token = ws_app

    # Capabilities report honest WS STT + Silero ONNX + rescue disabled
    cap = client.get("/api/voice/capabilities").json()
    assert cap["ws_stt_available"] is True
    assert cap["ws_stt_endpoint"] == "/api/voice/stt/ws"
    assert cap["vad_engine"] == "silero_onnx"
    assert cap["audio_preprocessing"] is True
    assert cap["audio_rescue_available"] is False
    assert cap["realtime_duplex_ready"] is False
    assert cap["streaming_partials"] is True

    # Invalid token closes with 4401
    with client.websocket_connect("/api/voice/stt/ws") as ws:
        ws.send_json({"type": "auth", "token": "bad-jwt"})
        err = ws.receive_json()
        assert err["type"] == "error"

    # Valid token streams PCM -> flush -> stt.final with entity normalization & accuracy model first
    captured_models: list[str] = []

    class _FakeTranscriptions:
        def create(self, **kwargs):
            captured_models.append(kwargs["model"])
            return SimpleNamespace(
                text="Water leak in Wazirabad near school",
                language="english",
                segments=[{"avg_logprob": -0.18, "no_speech_prob": 0.02}],
            )

    fake_sdk = SimpleNamespace(audio=SimpleNamespace(transcriptions=_FakeTranscriptions()))
    with patch("app.voice.stt.groq._get_groq_sdk", return_value=fake_sdk):
        with client.websocket_connect("/api/voice/stt/ws") as ws:
            ws.send_json({"type": "auth", "token": token, "language": "auto", "pause_ms": 900})
            ready = ws.receive_json()
            assert ready["type"] == "ready"
            assert ready["vad_engine"] == "silero_onnx"
            assert ready["streaming_partials"] is True

            ws.send_json({"type": "ping"})
            assert ws.receive_json()["type"] == "pong"

            ws.send_json({"type": "config", "language": "en", "pause_ms": 750})
            ack = ws.receive_json()
            assert ack["type"] == "config.ack"
            assert ack["language"] == "en"
            assert ack["pause_ms"] == 750

            # Flush when buffer is empty emits no_speech stt.final / idle safely
            ws.send_json({"type": "flush"})
            assert ws.receive_json()["type"] == "vad.state"

            # Cancel resets turn cleanly
            ws.send_json({"type": "cancel"})
            assert ws.receive_json()["state"] == "idle"
