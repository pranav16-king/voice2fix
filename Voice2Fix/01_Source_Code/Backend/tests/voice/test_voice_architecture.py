"""Comprehensive offline pytest suite for Voice2Fix backend voice architecture."""

from __future__ import annotations

import asyncio
import io
import math
import struct
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import mongomock
import numpy as np
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.chat import _ensure_chat_session
from app.core.config import get_settings
from app.core.database import get_session_factory, init_db, reset_engine_for_tests
from app.core.llm import LLMClient
from app.core.mongo import set_mongo_database_for_tests
from app.core.mongo_orm import DuplicateRecordError
from app.core.rbac import get_current_user
from app.core.security import hash_password
from app.core.streaming import SentenceChunker
from app.db.models import ChatSession, User
from app.main import create_app
from app.voice.operations import (
    OperationConflictError,
    get_operation_status,
    mark_committed,
    mark_failed,
    reserve_operation,
)
from app.voice.protocol import SequenceTracker, VoiceEventEnvelope
from app.voice.session import TurnKey, VoiceSession
from app.voice.stt import Hypothesis, StreamingSTT
from app.voice.stt.groq import (
    MAX_AUDIO_BYTES,
    MAX_FULL_PROMPT_CHARS,
    AudioValidationError,
    GroqWhisperSTT,
    build_domain_prompt,
    clear_prompt_cache_for_tests,
    to_wav,
    validate_audio_header,
)
from app.voice.tts import AudioChunk, SpeechPhrase, TTSAdapter
from app.voice.turn import VoiceIntent


def _make_wav_bytes(
    *,
    sample_rate: int = 16000,
    channels: int = 1,
    duration_s: float = 0.5,
    freq_hz: float = 440.0,
) -> bytes:
    n_frames = int(sample_rate * duration_s)
    t = np.arange(n_frames, dtype=np.float32) / float(sample_rate)
    mono = (0.25 * np.sin(2.0 * math.pi * freq_hz * t) * 32767.0).astype("<i2")
    if channels > 1:
        frames = np.repeat(mono[:, None], channels, axis=1).reshape(-1)
    else:
        frames = mono
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(frames.tobytes())
    return buf.getvalue()


@pytest.fixture()
def voice_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("MONGODB_URI", "")
    monkeypatch.setenv("QDRANT_URL", "")
    monkeypatch.setenv("QDRANT_LOCAL_PATH", str(tmp_path / "qdrant"))
    monkeypatch.setenv("UPLOADS_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("VOICE_REALTIME_ENABLED", "false")
    monkeypatch.setenv("LIVEKIT_URL", "")
    monkeypatch.setenv("LIVEKIT_API_KEY", "")
    monkeypatch.setenv("LIVEKIT_API_SECRET", "")
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-voice-architecture-32bytes")

    get_settings.cache_clear()
    reset_engine_for_tests()
    mongo_db = mongomock.MongoClient()["voice2fix_voice_test"]
    set_mongo_database_for_tests(mongo_db)
    init_db(force=True)
    clear_prompt_cache_for_tests()

    with get_session_factory()() as db:
        u1 = User(
            user_id="USR-V-1",
            email="voice1@example.com",
            full_name="Voice Citizen One",
            password_hash=hash_password("Pass1234!"),
            role="citizen",
            pseudonym="CIT-V-1",
            preferred_language="mr",
        )
        u2 = User(
            user_id="USR-V-2",
            email="voice2@example.com",
            full_name="Voice Citizen Two",
            password_hash=hash_password("Pass1234!"),
            role="citizen",
            pseudonym="CIT-V-2",
            preferred_language="en",
        )
        db.add(u1)
        db.add(u2)
        db.add(ChatSession(session_id="SES-V-1", user_id="USR-V-1", title="Test"))
        db.commit()

    app = create_app()
    with TestClient(app) as client:
        yield app, client, mongo_db

    clear_prompt_cache_for_tests()
    reset_engine_for_tests()
    get_settings.cache_clear()


def _user_stub(user_id: str, role: str = "citizen", lang: str = "mr"):
    return SimpleNamespace(
        user_id=user_id,
        email=f"{user_id.lower()}@example.com",
        full_name="Test User",
        role=role,
        pseudonym=f"ANON-{user_id}",
        preferred_language=lang,
    )


# ---------------------------------------------------------------------------
# 1. Routes, auth, capabilities, and honest /api/health
# ---------------------------------------------------------------------------


def test_routers_mounted_auth_required_and_capabilities_honest(voice_app):
    _app, client, _mongo_db = voice_app

    # Unauthenticated calls must fail with 401
    r_stt = client.post(
        "/api/stt/transcribe",
        files={"file": ("test.wav", _make_wav_bytes(), "audio/wav")},
    )
    assert r_stt.status_code == 401

    r_sess = client.post("/api/voice/sessions", json={"chat_session_id": "SES-V-1"})
    assert r_sess.status_code == 401

    r_resume = client.post("/api/voice/sessions/VS-123/resume")
    assert r_resume.status_code == 401

    r_del = client.delete("/api/voice/sessions/VS-123")
    assert r_del.status_code == 401

    r_op = client.get("/api/voice/sessions/VS-123/operations/OP-1")
    assert r_op.status_code == 401

    # Capabilities endpoint returns honest booleans and zero secret values
    r_cap = client.get("/api/voice/capabilities")
    assert r_cap.status_code == 200
    body = r_cap.json()
    assert body["livekit"]["ready"] is False
    assert body["livekit"]["enabled"] is False
    assert body["livekit"]["configured"] is False
    assert body["gemini_tts"]["ready"] is False
    assert body["tts"]["server_tts_ready"] is False
    assert body["tts"]["note"] == "device_tts_readiness_is_client_reported"
    assert body["realtime_duplex_ready"] is False
    assert body["stt"]["engine"] == "groq_whisper"
    assert set(body["languages"]) == {"mr", "hi", "en"}
    assert body["limits"]["max_upload_bytes"] == MAX_AUDIO_BYTES
    serialized = str(body).lower()
    assert "api_key" not in serialized
    assert "api_secret" not in serialized
    assert "livekit_url" not in serialized
    assert "sarvam" not in serialized


def test_health_reports_honest_tts_without_hardcoded_ready_true(voice_app):
    _app, client, _mongo_db = voice_app
    for path in ("/health", "/api/health"):
        res = client.get(path)
        assert res.status_code == 200
        tts = res.json()["tts"]
        assert tts["provider"] == "local_device"
        assert tts["server_tts_ready"] is False
        assert tts["note"] == "device_tts_readiness_is_client_reported"
        assert tts["realtime_duplex_ready"] is False
        assert "ready" not in tts


def test_voice_sessions_ownership_and_503_when_livekit_absent(voice_app, caplog):
    app, client, mongo_db = voice_app

    # Wrong owner gets 403
    app.dependency_overrides[get_current_user] = lambda: _user_stub("USR-V-2")
    try:
        r_forbidden = client.post("/api/voice/sessions", json={"chat_session_id": "SES-V-1"})
        assert r_forbidden.status_code == 403
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    # Owner gets honest 503 when LiveKit absent
    app.dependency_overrides[get_current_user] = lambda: _user_stub("USR-V-1")
    try:
        r_503 = client.post("/api/voice/sessions", json={"chat_session_id": "SES-V-1"})
        assert r_503.status_code == 503
        # The deployment reason belongs in diagnostics, never in a caller-facing message.
        detail = r_503.json()["detail"].lower()
        assert "try again" in detail and "livekit" not in detail and "voice_realtime_enabled" not in detail
        assert "livekit" in caplog.text.lower() or "voice_realtime_enabled" in caplog.text.lower()

        # Idempotent DELETE on absent session
        r_del1 = client.delete("/api/voice/sessions/VS-MISSING")
        assert r_del1.status_code == 200
        assert r_del1.json()["status"] == "ENDED"

        # Seed a session doc and verify resume 503 + idempotent delete + ownership check
        mongo_db["voice_sessions"].insert_one({
            "voice_session_id": "VS-TEST-1",
            "user_id": "USR-V-1",
            "chat_session_id": "SES-V-1",
            "status": "ACTIVE",
            "epoch": 0,
            "language": "mr",
            "transport": "livekit",
        })
        assert client.post("/api/voice/sessions/VS-TEST-1/resume").status_code == 503
        r_del2 = client.delete("/api/voice/sessions/VS-TEST-1")
        assert r_del2.status_code == 200
        assert r_del2.json()["ended"] is True
        r_del3 = client.delete("/api/voice/sessions/VS-TEST-1")
        assert r_del3.status_code == 200
        assert r_del3.json()["status"] == "ENDED"
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    # Another user cannot delete or view operations on USR-V-1's session
    app.dependency_overrides[get_current_user] = lambda: _user_stub("USR-V-2")
    try:
        assert client.delete("/api/voice/sessions/VS-TEST-1").status_code == 403
        assert client.get("/api/voice/sessions/VS-TEST-1/operations/OP-1").status_code == 403
    finally:
        app.dependency_overrides.pop(get_current_user, None)


# ---------------------------------------------------------------------------
# 2. Bounded upload & audio validation & Groq Whisper adapter
# ---------------------------------------------------------------------------


def test_stt_bounded_upload_and_malformed_audio_rejection(voice_app):
    app, client, _mongo_db = voice_app
    app.dependency_overrides[get_current_user] = lambda: _user_stub("USR-V-1")
    try:
        # Empty payload -> 400
        r_empty = client.post("/api/stt/transcribe", files={"file": ("empty.wav", b"", "audio/wav")})
        assert r_empty.status_code == 400

        # Malformed non-audio bytes -> 400
        r_bad = client.post(
            "/api/stt/transcribe",
            files={"file": ("fake.wav", b"not real audio data" * 60, "audio/wav")},
        )
        assert r_bad.status_code == 400

        # Oversized payload (> 15 MB) -> 413
        oversized = b"RIFF" + struct.pack("<I", MAX_AUDIO_BYTES + 1024) + b"WAVE" + b"\x00" * (MAX_AUDIO_BYTES + 2048)
        r_big = client.post("/api/stt/transcribe", files={"file": ("big.wav", oversized, "audio/wav")})
        assert r_big.status_code == 413
    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_to_wav_alignment_duration_and_prompt_bounds():
    valid_wav = _make_wav_bytes(sample_rate=48000, channels=2, duration_s=0.4)
    out_wav, dur = to_wav(valid_wav, max_duration_s=5.0)
    assert validate_audio_header(out_wav) == "wav"
    assert 0.35 <= dur <= 0.45
    with wave.open(io.BytesIO(out_wav), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getframerate() == 16000
        assert wf.getsampwidth() == 2

    # Too long duration rejected
    long_wav = _make_wav_bytes(sample_rate=16000, channels=1, duration_s=1.2)
    with pytest.raises(AudioValidationError):
        to_wav(long_wav, max_duration_s=0.8)

    # Misaligned WAV data chunk rejected
    good = _make_wav_bytes(sample_rate=16000, channels=1, duration_s=0.1)
    # Append 1 stray byte and bump RIFF + data sizes by 1 (odd size violates 2-byte PCM16 alignment)
    data_idx = good.index(b"data")
    orig_data_size = struct.unpack_from("<I", good, data_idx + 4)[0]
    bad_wav = bytearray(good + b"\x00")
    struct.pack_into("<I", bad_wav, 4, len(bad_wav) - 8)
    struct.pack_into("<I", bad_wav, data_idx + 4, orig_data_size + 1)
    with pytest.raises(AudioValidationError):
        to_wav(bytes(bad_wav), max_duration_s=5.0)

    # Misaligned raw PCM16 rejected
    with pytest.raises(AudioValidationError):
        to_wav(b"\x01\x02\x03", raw_pcm=True, sample_rate=16000, channels=1)

    # Compact prompt <= 260 chars even with long hint
    clear_prompt_cache_for_tests()
    prompt = build_domain_prompt(None, hint_text="नांदेड पाणीपुरवठा " * 30)
    assert len(prompt) <= MAX_FULL_PROMPT_CHARS


def test_groq_stt_no_keyword_override_no_phrase_deletion_and_retry_on_bad_request(voice_app):
    app, client, _mongo_db = voice_app

    class BadRequestError(Exception):
        pass

    calls: list[dict] = []

    class _FakeAudioTranscriptions:
        def create(self, **kwargs):
            calls.append(kwargs)
            if len(calls) == 1:
                raise BadRequestError("prompt too long")
            return SimpleNamespace(
                text="धन्यवाद",
                language="hindi",
                segments=[{"avg_logprob": -0.25, "no_speech_prob": 0.05}],
            )

    fake_sdk = SimpleNamespace(audio=SimpleNamespace(transcriptions=_FakeAudioTranscriptions()))
    fake_llm = SimpleNamespace(groq_key_chain=lambda _agent="intake": [("GROQ_API_KEY_FALLBACK", "fake-key-value")])
    app.dependency_overrides[get_current_user] = lambda: _user_stub("USR-V-1")
    try:
        with (
            patch("app.voice.stt.groq.get_llm_client", return_value=fake_llm),
            patch("app.voice.stt.groq._get_groq_sdk", return_value=fake_sdk),
        ):
            res = client.post(
                "/api/stt/transcribe",
                files={"file": ("clip.wav", _make_wav_bytes(duration_s=0.3), "audio/wav")},
                data={"language": "auto", "hint_text": "test"},
            )
        assert res.status_code == 200
        body = res.json()
        # Phrase NOT deleted by blanket hallucination regex
        assert body["text"] == "धन्यवाद"
        # Language NOT overwritten by keyword list; uses provider-reported language
        assert body["language"] == "hi"
        assert body["language_confidence"] is None
        assert body["confidence"] is not None
        assert body["fallback_used"] is True
        # First call had prompt, second retry had NO prompt and NO language
        assert "prompt" in calls[0]
        assert "prompt" not in calls[1]
        assert "language" not in calls[1]
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    # Confirm protocol conformance
    assert isinstance(GroqWhisperSTT(), StreamingSTT)
    assert Hypothesis(text="ok", language="en").language_confidence is None
    assert SpeechPhrase(text="hi", language="en").seq == 0
    assert AudioChunk(data=b"").encoding == "pcm_s16le"
    assert hasattr(TTSAdapter, "synthesize")


# ---------------------------------------------------------------------------
# 3. Protocol, SequenceTracker, VoiceSession, VoiceIntent
# ---------------------------------------------------------------------------


def test_protocol_envelope_and_sequence_tracker():
    env0 = VoiceEventEnvelope(
        voice_session_id="VS-1",
        epoch=0,
        seq=0,
        event_type="partial_transcript",
        payload={"ok": True},
    )
    tracker = SequenceTracker("VS-1", initial_epoch=0)
    assert tracker.accept(env0) == (True, None)
    # Duplicate seq rejected
    assert tracker.accept(env0) == (False, "duplicate_seq")

    env1 = VoiceEventEnvelope(voice_session_id="VS-1", epoch=0, seq=2, event_type="final_transcript")
    assert tracker.accept(env1) == (True, None)
    # Out-of-order seq rejected
    env_old_seq = VoiceEventEnvelope(voice_session_id="VS-1", epoch=0, seq=1, event_type="partial_transcript")
    assert tracker.accept(env_old_seq) == (False, "out_of_order_seq")

    # Wrong session rejected
    env_wrong = VoiceEventEnvelope(voice_session_id="VS-OTHER", epoch=0, seq=3, event_type="ping")
    assert tracker.accept(env_wrong) == (False, "wrong_session")

    # Epoch bump resets seq cursor and rejects stale epoch
    env_new_ep = VoiceEventEnvelope(voice_session_id="VS-1", epoch=1, seq=0, event_type="resume")
    assert tracker.accept(env_new_ep) == (True, None)
    env_stale_ep = VoiceEventEnvelope(voice_session_id="VS-1", epoch=0, seq=99, event_type="late")
    assert tracker.accept(env_stale_ep) == (False, "stale_epoch")

    # Invalid version / extra field rejected
    with pytest.raises(ValidationError):
        VoiceEventEnvelope(version="v2", voice_session_id="VS-1", epoch=0, seq=0, event_type="x")
    with pytest.raises(ValidationError):
        VoiceEventEnvelope(voice_session_id="VS-1", epoch=0, seq=0, event_type="x", unexpected=1)


def test_voice_session_supersede_dedupe_and_non_cancellable_commits():
    async def _run():
        sess = VoiceSession(
            voice_session_id="VS-ACT-1",
            user_id="USR-V-1",
            chat_session_id="SES-V-1",
            max_dedupe=3,
        )
        k1 = sess.begin_turn("UTT-1")
        assert isinstance(k1, TurnKey)
        assert sess.is_current(k1) is True

        cancelled_ro = asyncio.Event()
        commit_done = asyncio.Event()

        async def _ro_work():
            try:
                await asyncio.sleep(10)
            except asyncio.CancelledError:
                cancelled_ro.set()
                raise

        async def _commit_work():
            await asyncio.sleep(0.03)
            commit_done.set()
            return "committed"

        ro_task = asyncio.create_task(_ro_work())
        c_task = asyncio.create_task(_commit_work())
        assert sess.register_read_only_task("llm", ro_task, key=k1) is True
        sess.register_commit_task(c_task)
        # Yield once so ro_task enters its try/await block before synchronous supersede
        await asyncio.sleep(0)

        # Synchronous supersede invalidates k1 and cancels read-only task, NOT commit task
        new_gen = sess.supersede("barge_in")
        assert new_gen > k1.generation_id
        assert sess.is_current(k1) is False
        assert ro_task.cancelled() or ro_task.cancelling() > 0
        assert c_task.cancelled() is False

        # Stale TurnKey task registration rejected immediately
        stale_task = asyncio.create_task(asyncio.sleep(10))
        assert sess.register_read_only_task("stale", stale_task, key=k1) is False

        # Wait for read-only cancellation & commit completion
        await asyncio.gather(ro_task, stale_task, return_exceptions=True)
        results = await sess.wait_for_commits()
        assert cancelled_ro.is_set() is True
        assert commit_done.is_set() is True
        assert results == ["committed"]

        # Bounded LRU dedupe window (max=3)
        assert sess.record_final_utterance("U1") is True
        assert sess.record_final_utterance("U1") is False
        assert sess.record_final_utterance("U2") is True
        assert sess.record_final_utterance("U3") is True
        assert sess.record_final_utterance("U4") is True  # evicts U1
        assert sess.has_final_utterance("U1") is False
        assert sess.has_final_utterance("U4") is True

        # close() cancels read-only tasks but preserves commit task
        c2 = asyncio.create_task(_commit_work())
        sess.register_commit_task(c2)
        sess.close()
        sess.close()  # idempotent
        assert c2.cancelled() is False
        await sess.wait_for_commits()

    asyncio.run(_run())


def test_voice_intent_schema_validation():
    vi = VoiceIntent(
        intent="draft_action",
        action="patch_draft",
        language="MR",
        confidence=0.88,
        requires_confirmation=True,
        target_draft_id="DRF-1",
        fields_mentioned=["location"],
        reason="Citizen updated location",
    )
    assert vi.language == "mr"
    assert vi.confidence == 0.88

    with pytest.raises(ValidationError):
        VoiceIntent(intent="bogus", language="en")
    with pytest.raises(ValidationError):
        VoiceIntent(intent="query", confidence=1.5)
    with pytest.raises(ValidationError):
        VoiceIntent(intent="query", extra_field="nope")


# ---------------------------------------------------------------------------
# 4. SentenceChunker: split hidden tags, Devanagari, decimals, no truncation
# ---------------------------------------------------------------------------


def test_sentence_chunker_split_tags_unicode_and_no_truncation():
    chunker = SentenceChunker()
    raw = (
        "<think>secret plan</think>"
        "<analysis>hidden notes</analysis>"
        '<tool_call id="1">{"x": 1}</tool_call>'
        "<reasoning>chain</reasoning>"
        "Dr. Rao checked Ward. 5 at 10.30 for ₹123.50. "
        "तुमची तक्रार सुरू आहे। नमो नमः॥ "
    )
    segs: list[str] = []
    # Push ONE character at a time to stress arbitrary chunk boundaries
    for ch in raw:
        segs.extend(chunker.push(ch))
    segs.extend(chunker.flush())
    joined = " ".join(segs)
    for forbidden in ("secret", "hidden", "chain", "tool_call", '"x"'):
        assert forbidden not in joined
    assert "Dr. Rao checked Ward. 5 at 10.30 for ₹123.50." in joined
    assert "तुमची तक्रार सुरू आहे।" in joined
    assert "नमो नमः॥" in joined

    # Long text (> 450 chars, > 3 clauses) MUST NOT be silently truncated
    long_sentences = [
        f"Clause number {i} explains your municipal water grievance verification status clearly."
        for i in range(1, 10)
    ]
    long_text = " ".join(long_sentences)
    assert len(long_text) > 700
    c2 = SentenceChunker()
    out_segs = c2.push(long_text) + c2.flush()
    rebuilt = " ".join(out_segs)
    assert "Clause number 1 " in rebuilt
    assert "Clause number 9 " in rebuilt
    assert len(out_segs) == 9


# ---------------------------------------------------------------------------
# 5. Durable MongoDB idempotency (operations.py)
# ---------------------------------------------------------------------------


def test_operations_atomic_idempotency_conflict_and_auth_isolation(voice_app):
    app, client, mongo_db = voice_app

    r1 = reserve_operation(
        "USR-V-1",
        "OP-CONFIRM-1",
        voice_session_id="VS-OP-1",
        operation_type="confirm_draft",
        payload={"draft_id": "DRF-1", "submit_anyway": True},
        draft_version=2,
    )
    assert r1["is_duplicate"] is False
    assert r1["state"] == "PENDING"

    # Same payload/version -> duplicate match, not committed yet
    r2 = reserve_operation(
        "USR-V-1",
        "OP-CONFIRM-1",
        voice_session_id="VS-OP-1",
        operation_type="confirm_draft",
        payload={"draft_id": "DRF-1", "submit_anyway": True},
        draft_version=2,
    )
    assert r2["is_duplicate"] is True
    assert r2["already_committed"] is False

    # Conflicting payload rejected
    with pytest.raises(OperationConflictError):
        reserve_operation(
            "USR-V-1",
            "OP-CONFIRM-1",
            voice_session_id="VS-OP-1",
            payload={"draft_id": "DRF-OTHER"},
            draft_version=2,
        )

    # Conflicting draft_version rejected
    with pytest.raises(OperationConflictError):
        reserve_operation(
            "USR-V-1",
            "OP-CONFIRM-1",
            voice_session_id="VS-OP-1",
            payload={"draft_id": "DRF-1", "submit_anyway": True},
            draft_version=3,
        )

    # Commit returns existing result on subsequent reserve and cannot be overwritten by mark_failed
    committed = mark_committed("USR-V-1", "OP-CONFIRM-1", result={"ticket_id": "GRV-999"})
    assert committed["status"] == "COMMITTED"
    after_fail_attempt = mark_failed("USR-V-1", "OP-CONFIRM-1", error_code="late_err")
    assert after_fail_attempt["status"] == "COMMITTED"
    assert after_fail_attempt["result"] == {"ticket_id": "GRV-999"}

    r3 = reserve_operation(
        "USR-V-1",
        "OP-CONFIRM-1",
        voice_session_id="VS-OP-1",
        payload={"draft_id": "DRF-1", "submit_anyway": True},
        draft_version=2,
    )
    assert r3["already_committed"] is True
    assert r3["result"] == {"ticket_id": "GRV-999"}

    # Another user cannot read operation
    assert get_operation_status("USR-V-2", "OP-CONFIRM-1", voice_session_id="VS-OP-1") is None

    # API endpoint respects user scoping
    mongo_db["voice_sessions"].insert_one({
        "voice_session_id": "VS-OP-1",
        "user_id": "USR-V-1",
        "chat_session_id": "SES-V-1",
        "status": "ACTIVE",
        "epoch": 0,
    })
    app.dependency_overrides[get_current_user] = lambda: _user_stub("USR-V-1")
    try:
        ok = client.get("/api/voice/sessions/VS-OP-1/operations/OP-CONFIRM-1")
        assert ok.status_code == 200
        assert ok.json()["operation"]["result"] == {"ticket_id": "GRV-999"}
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    app.dependency_overrides[get_current_user] = lambda: _user_stub("USR-V-2")
    try:
        denied = client.get("/api/voice/sessions/VS-OP-1/operations/OP-CONFIRM-1")
        assert denied.status_code == 403
    finally:
        app.dependency_overrides.pop(get_current_user, None)


# ---------------------------------------------------------------------------
# 6. chat._ensure_chat_session race & chat_stream incomplete failure reporting
# ---------------------------------------------------------------------------


def test_ensure_chat_session_handles_duplicate_record_race(voice_app):
    _app, _client, _mongo_db = voice_app
    with get_session_factory()() as db:
        owner = db.get(User, "USR-V-1")
        other = db.get(User, "USR-V-2")
        assert owner is not None and other is not None

        # Simulate concurrent insert winning commit by raising DuplicateRecordError once
        real_commit = db.commit
        rolled_back = {"done": False}
        real_rollback = db.rollback

        def _commit_race():
            if not rolled_back["done"]:
                with get_session_factory()() as other_db:
                    other_db.add(ChatSession(session_id="SES-RACE-1", user_id="USR-V-1", title="Winner"))
                    other_db.commit()
                raise DuplicateRecordError("concurrent insert")
            real_commit()

        def _track_rollback():
            rolled_back["done"] = True
            real_rollback()

        with patch.object(db, "commit", side_effect=_commit_race), patch.object(db, "rollback", side_effect=_track_rollback):
            winner = _ensure_chat_session(db, owner, "SES-RACE-1")
        assert rolled_back["done"] is True
        assert winner.session_id == "SES-RACE-1"
        assert winner.user_id == "USR-V-1"

        # Same race when another user owns the winning session -> 403
        rolled_back2 = {"done": False}

        def _commit_race_other():
            if not rolled_back2["done"]:
                with get_session_factory()() as other_db:
                    other_db.add(ChatSession(session_id="SES-RACE-2", user_id="USR-V-2", title="Other"))
                    other_db.commit()
                raise DuplicateRecordError("concurrent insert")
            real_commit()

        def _track_rollback2():
            rolled_back2["done"] = True
            real_rollback()

        with (
            patch.object(db, "commit", side_effect=_commit_race_other),
            patch.object(db, "rollback", side_effect=_track_rollback2),
        ):
            with pytest.raises(Exception) as exc_info:
                _ensure_chat_session(db, owner, "SES-RACE-2")
            assert getattr(exc_info.value, "status_code", None) == 403


def test_chat_stream_reports_incomplete_error_and_llm_closes_stream(voice_app):
    import json

    app, client, _mongo_db = voice_app

    closed = {"flag": False}

    class _FakeBrokenStream:
        def __iter__(self):
            yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="Partial reply "))])
            raise RuntimeError("mid-stream disconnect")

        def close(self):
            closed["flag"] = True

    fake_sdk = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(create=lambda **_kw: _FakeBrokenStream())
        )
    )
    settings = get_settings()
    settings_copy = settings.model_copy(update={"groq_api_key_intake": "fake-key", "llm_provider": "groq"})
    llm = LLMClient(agent_name="intake", settings=settings_copy)

    with patch("app.core.llm._get_groq_sdk", return_value=fake_sdk):
        events = list(llm.stream_text_events("sys", "user"))
    assert closed["flag"] is True
    assert events[0][0] == "delta"
    assert events[-1][0] == "error"
    assert events[-1][1] == "RuntimeError"

    # Verify /api/chat/stream emits incomplete error and NEVER falsely emits 'done'
    class _FailingLLM:
        def stream_text_events(self, *_a, **_kw):
            yield "delta", "Half sentence ", "mock-stream"
            yield "error", "TimeoutError", "mock-stream"

    app.dependency_overrides[get_current_user] = lambda: _user_stub("USR-V-1")
    try:
        with patch("app.api.chat.get_llm_client", return_value=_FailingLLM()):
            resp = client.post(
                "/api/chat/stream",
                json={
                    "text": "hello",
                    "intent": "query",
                    "session_id": "SES-V-1",
                    "voice_session_id": "VS-1",
                    "utterance_id": "UTT-1",
                    "generation_id": 1,
                    "operation_id": "OP-CHAT-1",
                    "expected_version": 1,
                },
            )
        assert resp.status_code == 200
        frames = [json.loads(line) for line in resp.text.splitlines() if line.strip()]
        types = [f["type"] for f in frames]
        assert "done" not in types
        assert types[-1] == "error"
        assert frames[-1]["incomplete"] is True
        assert frames[-1]["partial"] is True
    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_utterance_rest_silence_format_and_timeout(voice_app):
    app, client, _ = voice_app
    app.dependency_overrides[get_current_user] = lambda: _user_stub("USR-V-1")
    url = "/api/stt/transcribe"

    def post(audio):
        return client.post(url, files={"file": ("private-recording.mp4", audio, "video/mp4")},
                           data={"language": "mr"})

    with patch("app.voice.stt.groq._sync_groq_transcribe") as provider:
        silence = post(_make_wav_bytes(freq_hz=0))
        assert silence.status_code == 200
        assert silence.json()["no_speech"] and silence.json()["is_final"]
        assert "key_slot" not in silence.json()
        provider.assert_not_called()
    with patch.object(LLMClient, "groq_key_chain", return_value=[]):
        assert post(_make_wav_bytes()).status_code == 503
    with patch.object(GroqWhisperSTT, "transcribe_utterance", side_effect=TimeoutError("secret")):
        response = post(_make_wav_bytes())
        assert response.status_code == 504
        assert "secret" not in response.text
    assert post(b"fLaC" + bytes(64)).status_code == 400
    assert post(_make_wav_bytes(duration_s=65)).status_code == 400


def test_decode_compressed_and_bound_duration():
    import soundfile as sf
    from app.voice.stt.groq import _normalize_upload

    buf = io.BytesIO()
    sf.write(buf, np.linspace(-0.1, 0.1, 24000, dtype=np.float32), 48000, format="FLAC")
    data = buf.getvalue()
    wav, duration = _normalize_upload(data, "flac", 2)
    assert duration == pytest.approx(0.5, abs=0.01)
    with wave.open(io.BytesIO(wav)) as wf:
        assert (wf.getnchannels(), wf.getframerate(), wf.getsampwidth()) == (1, 16000, 2)
    with pytest.raises(AudioValidationError):
        _normalize_upload(data, "flac", 0.25)


def test_versioned_confirmation_replay_and_voice_review(voice_app):
    from app.db.models import Draft, Ticket

    app, client, _ = voice_app
    app.dependency_overrides[get_current_user] = lambda: _user_stub("USR-V-1")
    draft_id = "DRF-VOICE-1"
    with get_session_factory()() as db:
        db.add(Draft(draft_id=draft_id, session_id="SES-V-1", user_id="USR-V-1",
                     version=2, status="DRAFT_READY", description="Broken streetlight",
                     category_id="C009", location="CIDCO, Nanded", language="en"))
        db.commit()

    turn = {"text": "Submit this draft", "draft_id": draft_id, "session_id": "SES-V-1",
            "expected_version": 2, "source_mode": "VOICE"}
    decision = {"intent": "confirm", "action": "submit_draft", "confidence": 1.0}
    with patch.object(LLMClient, "generate_json", return_value=(decision, "fixture")):
        review = client.post("/api/chat/message", json=turn)
        assert review.status_code == 200 and review.json()["requires_confirmation"]
        assert not review.json().get("draft_action")
        assert client.post("/api/chat/message", json={**turn, "expected_version": 1}).status_code == 409

    path = f"/api/drafts/{draft_id}/confirm"
    op = "confirm:DRF-VOICE-1:2"
    receipt = f"/api/voice/operations/{op}"
    payload = {"confirmed_by_citizen": True, "operation_id": op, "expected_version": 2}
    assert client.post(path, json={**payload, "confirmed_by_citizen": False}).status_code == 422
    assert client.post(path, json={"operation_id": op}).status_code == 422
    assert client.get(receipt).status_code == 404

    def commit(db, **kwargs):
        db.add(Ticket(ticket_id="GRV-1", draft_id=draft_id, user_id="USR-V-1"))
        db.commit()
        return {"ticket_id": "GRV-1", "status": "RECEIVED"}

    with patch("app.api.chat.confirm_draft_and_run_pipeline", side_effect=commit) as pipeline, (
        patch("app.api.chat._serialize_ticket_for_caller", return_value={"ticket_id": "GRV-1"})
    ):
        assert client.post(path, json=payload).status_code == 200
        replay = client.post(path, json=payload)
        assert replay.status_code == 200 and replay.json()["already_submitted"]
        assert replay.json()["ticket_id"] == "GRV-1"
        assert client.post(path, json={**payload, "expected_version": 3}).status_code == 409
        pipeline.assert_called_once()
    assert client.get(receipt).json() == {"status": "COMMITTED", "ticket_id": "GRV-1", "operation_id": op}
    app.dependency_overrides[get_current_user] = lambda: _user_stub("USR-V-2")
    assert client.get(receipt).status_code == 404
    assert client.post(path, json=payload).status_code == 403


def test_voice_operation_session_and_action_cannot_be_rebound():
    db = mongomock.MongoClient()["rebind"]
    reserve_operation("user", "id", operation_type="confirm", db=db)
    with pytest.raises(OperationConflictError):
        reserve_operation("user", "id", operation_type="cancel", db=db)
    with pytest.raises(OperationConflictError):
        reserve_operation("user", "id", operation_type="confirm", voice_session_id="second", db=db)


def test_partial_voice_rejected_before_intake_and_missing_done_not_persisted(voice_app):
    import json

    app, client, _ = voice_app
    app.dependency_overrides[get_current_user] = lambda: _user_stub("USR-V-1")
    turn = {"text": "Do not submit", "session_id": "SES-V-1", "intent": "query", "source_mode": "VOICE"}
    for path in ("/api/chat/message", "/api/chat/stream"):
        assert client.post(path, json={**turn, "is_final": False}).status_code == 422
    with patch("app.api.chat.get_llm_client") as llm, patch("app.api.chat._persist_chat_turn") as persist:
        llm.return_value.stream_text_events.return_value = iter([("delta", "Partial reply", "fixture")])
        res = client.post("/api/chat/stream", json={**turn, "is_final": True})
        events = list(map(json.loads, res.text.splitlines()))
        assert [event["type"] for event in events] == ["start", "delta", "error"]
        assert events[-1]["incomplete"] is True
        persist.assert_not_called()


def test_asr_no_speech_requires_acoustic_evidence_and_language_is_not_guessed():
    from app.voice.stt.groq import _normalize_lang_param, _normalize_language, _provider_silence

    assert _normalize_lang_param("mr-IN") == "mr"
    assert _normalize_lang_param("hidden") is None
    assert _normalize_language("unknown", None) == "unknown"
    assert not _provider_silence(SimpleNamespace(text="Submit", segments=[]))
    assert _provider_silence(SimpleNamespace(segments=[{"no_speech_prob": 0.94}]))
    assert not _provider_silence(SimpleNamespace(segments=[
        {"no_speech_prob": 0.94}, {"no_speech_prob": 0.01}
    ]))


def test_cancelled_sdk_holds_capacity_until_worker_returns(monkeypatch):
    import threading
    from app.voice.stt import groq

    started, release = threading.Event(), threading.Event()

    def blocking(**kwargs):
        started.set()
        release.wait(5)
        raise TimeoutError()

    async def check():
        sem = asyncio.Semaphore(1)
        monkeypatch.setattr(groq, "_get_loop_semaphore", lambda: sem)
        monkeypatch.setattr(groq, "_sync_groq_transcribe", blocking)
        monkeypatch.setattr(LLMClient, "groq_key_chain", lambda *_: [("slot", "fixture")])
        task = asyncio.create_task(GroqWhisperSTT().transcribe_utterance(_make_wav_bytes(), prompt_override=""))
        try:
            assert await asyncio.to_thread(started.wait, 4)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert sem.locked()
        finally:
            release.set()
        await asyncio.wait_for(sem.acquire(), timeout=2)

    asyncio.run(check())


def test_rate_limit_per_user_and_recovery(monkeypatch):
    from fastapi import HTTPException
    from app.api import stt

    monkeypatch.setattr(stt, "_recent", {})
    with patch.object(stt, "time", SimpleNamespace(monotonic=lambda: 1000.0)):
        for _ in range(30):
            stt._admit("a")
        with pytest.raises(HTTPException) as err:
            stt._admit("a")
        assert err.value.status_code == 429
        stt._admit("b")
    with patch.object(stt, "time", SimpleNamespace(monotonic=lambda: 1061.0)):
        stt._admit("a")


def test_private_reasoning_never_reaches_delta_done_history_or_speech(voice_app):
    import json

    app, client, _ = voice_app
    app.dependency_overrides[get_current_user] = lambda: _user_stub("USR-V-1")
    with patch("app.api.chat.get_llm_client") as llm, patch("app.api.chat._persist_chat_turn") as persist:
        llm.return_value.stream_text_events.return_value = iter([
            ("delta", "<thi", "fixture"),
            ("delta", "nk>private-payload</th", "fixture"),
            ("delta", "ink>Visible answer.", "fixture"),
            ("done", "", "fixture"),
        ])
        res = client.post("/api/chat/stream", json={"text": "hello", "intent": "query", "session_id": "SES-V-1"})
        assert res.status_code == 200 and "private-payload" not in res.text
        events = list(map(json.loads, res.text.splitlines()))
        assert events[-1]["data"]["reply"] == "Visible answer."
        assert persist.call_args.kwargs["response"]["reply"] == "Visible answer."
        assert "".join(e["text"] for e in events if e["type"] == "delta") == "Visible answer."
        assert [e["text"] for e in events if e["type"] == "sentence"] == ["Visible answer."]
