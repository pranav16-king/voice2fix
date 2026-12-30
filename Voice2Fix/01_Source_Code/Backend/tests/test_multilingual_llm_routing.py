"""Tests for per-subagent .env API key routing, multi-key backup failover, live voice-to-text contract, and HI/MR/EN live analysis."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import init_db, reset_engine_for_tests
import mongomock
from app.core.mongo import set_mongo_database_for_tests
from app.core.llm import get_llm_client, reset_llm_client_for_tests
from app.core.tracing import reset_tracing_for_tests
from app.core.translate import _MEM_CACHE
from app.main import create_app
from app.services.events import clear_events_for_tests
from app.services.vector import reset_vector_store_for_tests
from seed.run import run_seed


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    db_file = tmp_path / "voice_routing.db"
    qdrant_dir = tmp_path / "qdrant"
    uploads_dir = tmp_path / "uploads"

    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("QDRANT_LOCAL_PATH", str(qdrant_dir))
    monkeypatch.setenv("QDRANT_URL", "")
    monkeypatch.setenv("QDRANT_API_KEY", "")
    monkeypatch.setenv("UPLOADS_DIR", str(uploads_dir))
    monkeypatch.setenv("MONGODB_URI", "")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "")
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-multilingual-voice-32b")

    _MEM_CACHE.clear()
    clear_events_for_tests()
    get_settings.cache_clear()
    reset_engine_for_tests()
    set_mongo_database_for_tests(mongomock.MongoClient()["test_multilingual_llm_routing"])
    reset_vector_store_for_tests()
    reset_tracing_for_tests()
    reset_llm_client_for_tests()
    init_db()
    run_seed(skip_vectors=True)
    return monkeypatch


def test_every_subagent_uses_dedicated_key_with_backup_chain(isolated_env: pytest.MonkeyPatch) -> None:
    isolated_env.setenv("GROQ_API_KEY_INTAKE", "gsk_intake_test")
    isolated_env.setenv("GROQ_API_KEY_ARENA", "gsk_arena_test")
    isolated_env.setenv("GROQ_API_KEY_PILLARS", "gsk_pillars_test")
    isolated_env.setenv("GROQ_API_KEY_SYNTH", "gsk_synth_test")
    isolated_env.setenv("GROQ_API_KEY_EXTRA", "gsk_extra_test")
    isolated_env.setenv("GROQ_API_KEY_EXTRA2", "gsk_extra2_test")
    isolated_env.setenv("GROQ_API_KEY_FALLBACK", "gsk_fallback_test")
    isolated_env.setenv("OPENROUTER_API_KEY", "sk-or-test-1")
    isolated_env.setenv("OPENROUTER_API_KEY_2", "sk-or-test-2")
    get_settings.cache_clear()
    reset_llm_client_for_tests()

    expected_primary = {
        "intake": ("GROQ_API_KEY_INTAKE", "gsk_intake_test"),
        "policy": ("GROQ_API_KEY_ARENA", "gsk_arena_test"),
        "rag": ("GROQ_API_KEY_PILLARS", "gsk_pillars_test"),
        "duplicate": ("GROQ_API_KEY_SYNTH", "gsk_synth_test"),
        "predictive": ("GROQ_API_KEY_EXTRA", "gsk_extra_test"),
        "action": ("GROQ_API_KEY_EXTRA2", "gsk_extra2_test"),
    }

    for agent_name, (env_slot, key_val) in expected_primary.items():
        client = get_llm_client(agent_name)
        chain = client.groq_key_chain()
        assert chain[0] == (env_slot, key_val)
        assert chain[1] == ("GROQ_API_KEY_FALLBACK", "gsk_fallback_test")
        assert len({k for _, k in chain}) == len(chain)  # deduplicated
        or_chain = client.openrouter_key_chain()
        assert [s for s, _ in or_chain] == ["OPENROUTER_API_KEY", "OPENROUTER_API_KEY_2"]

    health = get_llm_client().health()
    assert health["groq_unique_keys"] == 7
    assert health["openrouter_keys"] == 2
    assert set(health["agent_key_routing"].keys()) == set(expected_primary.keys())


def test_backup_failover_rotates_groq_then_openrouter(isolated_env: pytest.MonkeyPatch) -> None:
    isolated_env.setenv("GROQ_API_KEY_POLICY", "ignored")
    isolated_env.setenv("GROQ_API_KEY_ARENA", "gsk_primary_rate_limited")
    isolated_env.setenv("GROQ_API_KEY_FALLBACK", "gsk_backup_working")
    isolated_env.setenv("OPENROUTER_API_KEY", "sk-or-backup")
    get_settings.cache_clear()
    reset_llm_client_for_tests()

    attempted_keys: list[str] = []

    def fake_groq_sdk(api_key: str) -> MagicMock:
        mock = MagicMock()

        def create(**_kwargs):
            attempted_keys.append(api_key)
            if api_key == "gsk_primary_rate_limited":
                raise RuntimeError("429 Rate limit reached")
            resp = MagicMock()
            resp.choices = [MagicMock(message=MagicMock(content='{"fits": true, "confidence": 0.9}'))]
            return resp

        mock.chat.completions.create.side_effect = create
        return mock

    with patch("app.core.llm._get_groq_sdk", side_effect=fake_groq_sdk):
        parsed, model = get_llm_client("policy").generate_json("sys", "usr")
        assert parsed["fits"] is True
        assert attempted_keys == ["gsk_primary_rate_limited", "gsk_backup_working"]
        assert model == "openai/gpt-oss-120b"

    # Now fail ALL Groq keys -> verify OpenRouter backup activates cleanly
    or_attempts: list[str] = []

    def fake_groq_fail(api_key: str) -> MagicMock:
        mock = MagicMock()
        mock.chat.completions.create.side_effect = RuntimeError("429 Quota exceeded")
        return mock

    def fake_or_sdk(api_key: str) -> MagicMock:
        or_attempts.append(api_key)
        mock = MagicMock()
        resp = MagicMock()
        resp.model = "openrouter/auto"
        resp.choices = [MagicMock(message=MagicMock(content='{"fits": false, "confidence": 0.81}'))]
        mock.chat.completions.create.return_value = resp
        return mock

    with (
        patch("app.core.llm._get_groq_sdk", side_effect=fake_groq_fail),
        patch("app.core.llm._get_openrouter_sdk", side_effect=fake_or_sdk),
    ):
        parsed2, model2 = get_llm_client("policy").generate_json("sys", "usr")
        assert parsed2["fits"] is False
        assert model2 == "openrouter/auto"
        assert or_attempts == ["sk-or-backup"]

    # Dead 403 / Access denied keys must be disabled immediately and never retried on follow-up calls
    isolated_env.setenv("GROQ_API_KEY_INTAKE", "gsk_dead_403")
    isolated_env.setenv("GROQ_API_KEY_FALLBACK", "gsk_live_200")
    get_settings.cache_clear()
    reset_llm_client_for_tests()
    calls_403: list[tuple[str, str, int, str | None]] = []

    def fake_groq_403(api_key: str) -> MagicMock:
        mock = MagicMock()

        def create(**kwargs):
            calls_403.append((
                api_key,
                kwargs["model"],
                kwargs["max_tokens"],
                kwargs.get("reasoning_effort"),
            ))
            if api_key == "gsk_dead_403":
                raise RuntimeError("Error code: 403 - {'error': {'message': 'Access denied. Please check your network settings.'}}")
            resp = MagicMock()
            resp.choices = [MagicMock(message=MagicMock(content='{"intent": "query", "confidence": 0.9}'))]
            return resp

        mock.chat.completions.create.side_effect = create
        return mock

    with patch("app.core.llm._get_groq_sdk", side_effect=fake_groq_403):
        p1, m1 = get_llm_client("intake").generate_json("sys", "usr", max_tokens=180, fast_mode=True, prefer_structured=True)
        assert p1["intent"] == "query"
        assert m1 == "openai/gpt-oss-20b"
        p2, _ = get_llm_client("intake").generate_json("sys", "usr2", max_tokens=180, fast_mode=True, prefer_structured=True)
        assert p2["intent"] == "query"

    dead_hits = [c for c in calls_403 if c[0] == "gsk_dead_403"]
    live_hits = [c for c in calls_403 if c[0] == "gsk_live_200"]
    assert len(dead_hits) == 1
    assert len(live_hits) == 2
    assert all(tok >= 650 and reff == "low" for _, _, tok, reff in live_hits)


def test_audio_upload_endpoint_removed_and_empty_voice_text_rejected(isolated_env: pytest.MonkeyPatch) -> None:
    app = create_app()
    client = TestClient(app)

    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Voice Citizen",
            "email": "voice.citizen@test.local",
            "password": "StrongPassword@123",
            "mobile_number": "9876501234",
            "preferred_language": "mr",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    hdrs = {"Authorization": f"Bearer {token}"}

    # Audio-file store/send endpoint is removed in favor of live speech-to-text -> text chat messages
    removed = client.post("/api/chat/voice", headers=hdrs)
    assert removed.status_code in {404, 405}

    empty_voice = client.post(
        "/api/chat/message",
        headers=hdrs,
        json={"text": "", "language": "mr", "source_mode": "VOICE"},
    )
    assert empty_voice.status_code == 422


def test_multilingual_hi_mr_en_live_analysis_and_spoken_reply(isolated_env: pytest.MonkeyPatch) -> None:
    def _mock_google_translate(self: Any, text: str) -> str:
        tgt = getattr(self, "target", "en")
        out_lines = []
        for line in text.splitlines():
            m = None
            for idx in range(10):
                marker = f"__TXT{idx}__"
                if line.startswith(marker):
                    m = marker
                    break
            body = line[len(m):] if m else line
            if tgt == "en":
                if "खड्डे" in body or "विष्णुपुरी" in body:
                    tr = "Big potholes have appeared on the road near Vishnupuri Gate 4"
                elif "pipeline" in body or "paani" in body:
                    tr = "Water pipeline broke in Shivaji Nagar"
                else:
                    tr = body
            elif tgt == "hi":
                tr = (
                    body.replace("Department:", "विभाग:")
                    .replace("Category:", "श्रेणी:")
                    .replace("Location:", "स्थान:")
                    .replace("Urgency:", "तात्कालिकता:")
                )
            elif tgt == "mr":
                tr = (
                    body.replace("Department:", "विभाग:")
                    .replace("Category:", "प्रकार:")
                    .replace("Location:", "ठिकाण:")
                    .replace("Urgency:", "तातडी:")
                )
            else:
                tr = body
            out_lines.append(f"{m}{tr}" if m else tr)
        return "\n".join(out_lines)

    isolated_env.setattr("app.core.translate.GoogleTranslator.translate", _mock_google_translate)

    app = create_app()
    client = TestClient(app)

    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Pranav Khaire",
            "email": "multilang@test.local",
            "password": "StrongPassword@123",
            "mobile_number": "9876504321",
            "preferred_language": "en",
        },
    )
    assert reg.status_code == 201
    hdrs = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    # 1. Romanized Hindi spoken while UI is EN -> overrides to 'hi', routes to Water Supply, replies & speaks in Hindi
    hi_res = client.post(
        "/api/chat/message",
        headers=hdrs,
        json={"text": "Shivaji Nagar me paani ki pipeline toot gayi hai", "language": "en"},
    )
    assert hi_res.status_code == 200
    hi_body = hi_res.json()
    assert hi_body["analysis"]["detected_language"] == "hi"
    assert hi_body["draft"]["language"] == "hi"
    assert hi_body["draft"]["category_id"] == "C003"
    assert hi_body["analysis"]["department"]
    assert hi_body["speak_text"]
    assert "विभाग" in hi_body["bot_message"]

    # 2. Marathi Devanagari spoken -> detects 'mr', routes to Roads & Footpaths, replies & speaks in Marathi
    mr_res = client.post(
        "/api/chat/message",
        headers=hdrs,
        json={"text": "विष्णुपुरी गेट 4 जवळ रस्त्यावर मोठे खड्डे पडले आहेत", "language": "en"},
    )
    assert mr_res.status_code == 200
    mr_body = mr_res.json()
    assert mr_body["analysis"]["detected_language"] == "mr"
    assert mr_body["draft"]["language"] == "mr"
    assert mr_body["draft"]["category_id"] == "C001"
    assert "विभाग" in mr_body["bot_message"]
    assert mr_body["speak_text"]

    # 3. English message -> detects 'en', returns English analysis + spoken summary
    en_res = client.post(
        "/api/chat/message",
        headers=hdrs,
        json={"text": "Streetlight not working near Vazirabad Chowk", "language": "en"},
    )
    assert en_res.status_code == 200
    en_body = en_res.json()
    assert en_body["analysis"]["detected_language"] == "en"
    assert "Department:" in en_body["bot_message"]
    assert en_body["speak_text"]
    assert len(en_body["agent_steps"]) >= 3
    assert all(step.get("tool") and int(step.get("duration_ms") or 0) > 0 for step in en_body["agent_steps"])

    # 4. Intent pre-check endpoint: greeting -> query (no agent_steps); grievance -> draft + 200 confirm
    q_intent = client.post("/api/chat/intent", headers=hdrs, json={"text": "Hello assistant", "language": "en"})
    assert q_intent.status_code == 200
    assert q_intent.json()["is_grievance"] is False

    q_msg = client.post(
        "/api/chat/message",
        headers=hdrs,
        json={"text": "Hello assistant", "language": "en", "intent": "query"},
    )
    assert q_msg.status_code == 200
    q_body = q_msg.json()
    assert q_body["intent"] == "query"
    assert q_body["draft"] is None
    assert q_body["agent_steps"] == []

    conf = client.post(
        f"/api/drafts/{en_body['draft']['draft_id']}/confirm",
        headers=hdrs,
        json={"submit_anyway": True},
    )
    assert conf.status_code == 200
    assert conf.json()["ticket_id"].startswith("GRV-")
