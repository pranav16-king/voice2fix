"""Deterministic offline acceptance tests for multilingual detection, Nanded locality normalization,
draft/response language separation, and C004/C010 routing & safety guardrails.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import get_session_factory, init_db, reset_engine_for_tests
import mongomock
from app.core.mongo import set_mongo_database_for_tests
from app.core.llm import reset_llm_client_for_tests
from app.core.multilingual import detect_language_with_confidence, detect_spoken_language
from app.core.nlp import (
    detect_possibly_sensitive,
    extract_duration_and_households,
    extract_taluka_and_locality,
)
from app.core.tracing import reset_tracing_for_tests
from app.core.translate import _MEM_CACHE
from app.db.models import CategoryMaster
from app.main import create_app
from app.services.events import clear_events_for_tests
from app.services.vector import reset_vector_store_for_tests
from seed.run import run_seed


def _offline_mock_translate(self: Any, text: str) -> str:
    """Deterministic local translator stub so tests never perform network calls."""
    tgt = getattr(self, "target", "en")
    out_lines: list[str] = []
    for line in text.splitlines():
        marker = ""
        for idx in range(10):
            cand = f"__TXT{idx}__"
            if line.startswith(cand):
                marker = cand
                break
        body = line[len(marker):] if marker else line
        if tgt == "mr":
            tr = (
                body.replace("Department:", "विभाग:")
                .replace("Category:", "प्रकार:")
                .replace("Location:", "ठिकाण:")
                .replace("Urgency:", "तातडी:")
            )
        elif tgt == "hi":
            tr = (
                body.replace("Department:", "विभाग:")
                .replace("Category:", "श्रेणी:")
                .replace("Location:", "स्थान:")
                .replace("Urgency:", "तात्कालिकता:")
            )
        else:
            tr = body
        out_lines.append(f"{marker}{tr}" if marker else tr)
    return "\n".join(out_lines)


@pytest.fixture()
def offline_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    db_file = tmp_path / "acceptance.db"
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
    for key in (
        "GROQ_API_KEY",
        "GROQ_API_KEY_INTAKE",
        "GROQ_API_KEY_POLICY",
        "GROQ_API_KEY_ARENA",
        "GROQ_API_KEY_PILLARS",
        "GROQ_API_KEY_SYNTH",
        "GROQ_API_KEY_EXTRA",
        "GROQ_API_KEY_EXTRA2",
        "GROQ_API_KEY_FALLBACK",
        "OPENROUTER_API_KEY",
        "OPENROUTER_API_KEY_2",
        "GEMINI_API_KEY",
    ):
        monkeypatch.setenv(key, "")
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-multilingual-acceptance-32b")
    monkeypatch.setattr("app.core.translate.GoogleTranslator.translate", _offline_mock_translate)

    _MEM_CACHE.clear()
    clear_events_for_tests()
    get_settings.cache_clear()
    reset_engine_for_tests()
    set_mongo_database_for_tests(mongomock.MongoClient()["test_multilingual_voice_acceptance"])
    reset_vector_store_for_tests()
    reset_tracing_for_tests()
    reset_llm_client_for_tests()
    init_db()
    run_seed(skip_vectors=True)
    return TestClient(create_app())


def _register_citizen(client: TestClient, email: str, preferred_language: str = "en") -> dict[str, str]:
    res = client.post(
        "/api/auth/register",
        json={
            "full_name": "Acceptance Citizen",
            "email": email,
            "password": "StrongPassword@123",
            "mobile_number": "9876511122",
            "preferred_language": preferred_language,
        },
    )
    assert res.status_code == 201
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_1_marathi_water_supply_c004_acceptance(offline_app: TestClient) -> None:
    hdrs = _register_citizen(offline_app, "mr.water@test.local", preferred_language="mr")
    text = (
        "नमस्कार, मी नांदेडच्या सिडको भागात राहतो. "
        "आमच्या कॉलनीमध्ये गेल्या चार दिवसांपासून पाणी आलेलं नाही. "
        "जवळपास पन्नास घरांना त्रास होत आहे. कृपया लवकर पाणीपुरवठा सुरू करा."
    )
    res = offline_app.post(
        "/api/chat/message",
        headers=hdrs,
        json={
            "text": text,
            "language": "mr",
            "source_mode": "VOICE",
            "verbatim_transcript": text,
        },
    )
    assert res.status_code == 200
    body = res.json()
    draft = body["draft"]
    analysis = body["analysis"]

    assert draft["language"] == "mr"
    assert draft["draft_language"] == "mr"
    assert draft["confirmed_speech_language"] == "mr"
    assert draft["detected_speech_language"] == "mr"
    assert draft["response_language"] == "mr"
    assert draft["verbatim_transcript"] == text
    assert draft["corrected_transcript"] == text
    assert draft["broad_location_taluka"] == "Nanded"
    assert draft["broad_location_locality"] == "CIDCO"
    assert draft["duration_text"] == "4 days"
    assert draft["affected_households"] == 50
    assert draft["category_id"] == "C004"
    assert draft["department_id"] == "D002"
    assert draft["urgency"] == "MEDIUM"
    assert draft["sla_days"] == 5
    assert analysis["duration_text"] == "4 days"
    assert analysis["affected_households"] == 50
    assert analysis["sla_days"] == 5
    assert "विभाग:" in body["bot_message"]


def test_3_english_ui_marathi_speech_separation(offline_app: TestClient) -> None:
    hdrs = _register_citizen(offline_app, "en.ui.mr.speech@test.local", preferred_language="en")
    mr_text = (
        "नमस्कार, मी नांदेडच्या सिडको भागात राहतो. "
        "आमच्या कॉलनीमध्ये गेल्या चार दिवसांपासून पाणी आलेलं नाही."
    )

    # response_language='same' must resolve to confirmed Marathi speech, NOT English UI hint.
    same_res = offline_app.post(
        "/api/chat/message",
        headers=hdrs,
        json={
            "text": mr_text,
            "language": "en",
            "response_language": "same",
            "source_mode": "VOICE",
            "verbatim_transcript": mr_text,
        },
    )
    assert same_res.status_code == 200
    same_body = same_res.json()
    assert same_body["draft"]["language"] == "mr"
    assert same_body["draft"]["draft_language"] == "mr"
    assert same_body["draft"]["response_language"] == "mr"
    assert same_body["analysis"]["response_language"] == "mr"
    assert same_body["analysis"]["detected_speech_language"] == "mr"
    assert same_body["analysis"]["confirmed_speech_language"] == "mr"
    assert "विभाग:" in same_body["bot_message"]

    # Explicit response_language='en' keeps draft.language='mr' while replying in English.
    en_reply_res = offline_app.post(
        "/api/chat/message",
        headers=hdrs,
        json={
            "text": mr_text,
            "language": "en",
            "response_language": "en",
            "source_mode": "VOICE",
            "verbatim_transcript": mr_text,
        },
    )
    assert en_reply_res.status_code == 200
    en_reply_body = en_reply_res.json()
    assert en_reply_body["draft"]["language"] == "mr"
    assert en_reply_body["draft"]["draft_language"] == "mr"
    assert en_reply_body["draft"]["confirmed_speech_language"] == "mr"
    assert en_reply_body["draft"]["response_language"] == "en"
    assert en_reply_body["analysis"]["response_language"] == "en"
    assert "Department:" in en_reply_body["bot_message"]
    assert "Department" in en_reply_body["speak_text"] or "routed to" in en_reply_body["speak_text"]

    # Verbatim transcript remains immutable across follow-up updates on the same draft.
    follow_res = offline_app.post(
        "/api/chat/message",
        headers=hdrs,
        json={
            "text": "जवळपास पन्नास घरांना त्रास होत आहे.",
            "session_id": en_reply_body["session_id"],
            "draft_id": en_reply_body["draft"]["draft_id"],
            "language": "en",
            "response_language": "en",
            "verbatim_transcript": "different follow-up transcript",
        },
    )
    assert follow_res.status_code == 200
    follow_draft = follow_res.json()["draft"]
    assert follow_draft["verbatim_transcript"] == mr_text
    assert follow_draft["language"] == "mr"
    assert follow_draft["affected_households"] == 50


def test_4_mixed_marathi_english_electric_hazard_c010(offline_app: TestClient) -> None:
    hdrs = _register_citizen(offline_app, "mixed.hazard@test.local", preferred_language="en")
    text = "शिवाजी नगर नांदेडमध्ये electric pole ची wire तुटून खाली पडली आहे. Please urgent action घ्या."

    res = offline_app.post(
        "/api/chat/message",
        headers=hdrs,
        json={
            "text": text,
            "language": "en",
            "response_language": "same",
            "source_mode": "VOICE",
            "verbatim_transcript": text,
        },
    )
    assert res.status_code == 200
    body = res.json()
    draft = body["draft"]

    assert draft["language"] == "mr"
    assert draft["broad_location_taluka"] == "Nanded"
    assert draft["broad_location_locality"] == "Shivaji Nagar"
    assert draft["category_id"] == "C010"
    assert draft["department_id"] == "D005"
    assert draft["urgency"] == "CRITICAL"
    assert draft["is_possibly_sensitive"] is True
    assert draft["sensitive"] is True
    assert draft["identity_hiding"] is True
    assert draft["auto_resolution_allowed"] is False
    assert draft["sla_days"] == 1
    assert draft["duration_text"] is None
    assert draft["affected_households"] is None

    # Confirm gate enforces Category Master sensitivity / identity hiding / no auto-resolution.
    conf = offline_app.post(
        f"/api/drafts/{draft['draft_id']}/confirm",
        headers=hdrs,
        json={"submit_anyway": True},
    )
    assert conf.status_code == 200
    conf_body = conf.json()
    assert conf_body["department_id"] == "D005"
    assert conf_body["sensitive"] is True
    assert conf_body["identity_hiding"] is True
    assert conf_body["restricted"] is True
    assert conf_body["sla_days"] == 1
    assert conf_body["policy"]["decision"] != "AUTO_RESOLVE"

    with get_session_factory()() as db:
        master = db.get(CategoryMaster, "C010")
        assert master is not None
        assert master.sensitive is True
        assert master.identity_hiding is True
        assert master.auto_resolution_allowed is False


@pytest.mark.parametrize(
    ("raw", "expected_locality"),
    [
        ("सिडको मध्ये पाणी नाही", "CIDCO"),
        ("इतवारा भागात कचरा आहे", "Itwara"),
        ("शिवाजी नगर नांदेड", "Shivaji Nagar"),
        ("तरोडा जवळ रस्ता खराब", "Taroda"),
        ("तरोड़ा रोड", "Taroda"),
        ("वजिराबाद चौकात दिवा बंद", "Vazirabad"),
        ("वजीराबाद मध्ये तक्रार", "Vazirabad"),
        ("Wazirabad water leakage", "Vazirabad"),
        ("Vazirabad streetlight issue", "Vazirabad"),
    ],
)
def test_nanded_locality_alias_normalization(
    offline_app: TestClient, raw: str, expected_locality: str
) -> None:
    with get_session_factory()() as db:
        _combined, _taluka, locality, _loc_id, _lat, _lng = extract_taluka_and_locality(db, raw)
    assert locality == expected_locality


@pytest.mark.parametrize(
    "generic_text",
    [
        "Colony",
        "Road",
        "Colony Mandi",
        "our colony has no water",
        "the road is broken",
        "raha hai to Humse Colony Mandi",
        "sir ko water issue",
    ],
)
def test_generic_locality_words_not_extracted(offline_app: TestClient, generic_text: str) -> None:
    with get_session_factory()() as db:
        _combined, _taluka, locality, _loc_id, _lat, _lng = extract_taluka_and_locality(db, generic_text)
    assert locality == ""


def test_language_detection_confidence_and_guards() -> None:
    lang_mr, conf_mr = detect_language_with_confidence(
        "शिवाजी नगर नांदेडमध्ये electric pole ची wire तुटून खाली पडली आहे. Please urgent action घ्या.",
        hint="en",
    )
    assert lang_mr == "mr"
    assert conf_mr >= 0.80

    lang_hi, conf_hi = detect_language_with_confidence(
        "मैं मेरे घर के सामने पानी की शिकायत कर रहा हूँ, कृपया जल्दी ठीक करें।",
        hint="en",
    )
    assert lang_hi == "hi"
    assert conf_hi >= 0.80

    # Common Hindi words ending in -ला/-ना must not flip to Marathi.
    assert detect_spoken_language("खुला तार से खतरा है", hint="hi") == "hi"
    assert detect_spoken_language("खुला तार", hint="hi") == "hi"

    # English phrases containing 'main' must stay English.
    assert detect_spoken_language("There is a large pothole near the main gate.", hint="en") == "en"
    assert detect_spoken_language("Main road water pipe leak in our ward", hint="en") == "en"

    # Romanized Marathi & Hindi disambiguation.
    assert detect_spoken_language("mi Nanded madhe rahto, paani nahiye", hint="en") == "mr"
    assert detect_spoken_language("main pareshan hoon pani nahin aa raha hai", hint="en") == "hi"

    # Sensitivity guard: electrical current triggers, plain 'currently' does not.
    assert detect_possibly_sensitive("live electric current in broken pole", "", None) is True
    assert detect_possibly_sensitive("Streetlight is currently not working in our ward", "", None) is False


def test_duration_and_households_extractor_no_invented_numbers() -> None:
    cases = [
        ("गेल्या चार दिवसांपासून जवळपास पन्नास घरांना त्रास", "4 days", 50),
        ("No water supply for 4 days affecting 50 households", "4 days", 50),
        ("चार दिन से पानी नहीं है, 20 घरों में समस्या", "4 days", 20),
        ("२ दिवसांपासून २५ घरे प्रभावित", "2 days", 25),
        ("Streetlight not working near Vazirabad", None, None),
    ]
    for raw, duration, count in cases:
        facts = extract_duration_and_households(raw)
        assert facts["duration_text"] == duration
        assert (facts["issue_duration"] or {}).get("display") == duration
        assert facts["affected_households"] == count
        assert facts["affected_people"] is None
        if count is None:
            assert not any(facts.values())
        else:
            assert facts["affected_households_unit"] in {"households", "houses", "homes"}
            assert facts["affected_scope"] == f"{count} {facts['affected_households_unit']}"


def test_roman_marathi_hindi_english_detection_and_switching() -> None:
    assert detect_spoken_language("Majhi complaint history dakhav", hint="en") == "mr"
    assert detect_spoken_language("magic grievance history ka", hint="en") == "mr"
    assert detect_spoken_language("Meri complaint ka status batao", hint="en") == "hi"
    assert detect_spoken_language("Show my grievance history", hint="mr") == "en"
    assert detect_spoken_language("Show my grievance history", hint="hi") == "en"
    # Neutral short follow-up preserves established conversation language.
    assert detect_spoken_language("CIDCO", hint="mr") == "mr"
    assert detect_spoken_language("CIDCO", hint="hi") == "hi"


def test_roman_marathi_stream_and_multilingual_draft_continuity(offline_app: TestClient) -> None:
    import json

    hdrs = _register_citizen(offline_app, "roman.mr@test.local", preferred_language="en")

    # 1. Roman Marathi ASR misrecognition ("magic grievance history ka") must stream Marathi reply.
    stream_res = offline_app.post(
        "/api/chat/stream",
        headers=hdrs,
        json={
            "text": "magic grievance history ka",
            "response_language": "same",
            "source_mode": "VOICE",
            "intent": "query",
        },
    )
    assert stream_res.status_code == 200
    events = [json.loads(line) for line in stream_res.text.splitlines() if line.strip()]
    start_ev = next(e for e in events if e["type"] == "start")
    done_ev = next(e for e in events if e["type"] == "done")
    assert start_ev["detected_language"] == "mr"
    assert start_ev["language"] == "mr"
    assert done_ev["data"]["analysis"]["detected_speech_language"] == "mr"
    assert done_ev["data"]["analysis"]["response_language"] == "mr"
    # Offline reply must be Marathi Devanagari, not English.
    assert "Voice2Fix" in done_ev["data"]["reply"] or "तक्रारी" in done_ev["data"]["reply"]
    assert "I am the Voice2Fix" not in done_ev["data"]["reply"]

    # 2. Explicit response_language='en' overrides auto reply language without altering detection.
    ov_res = offline_app.post(
        "/api/chat/stream",
        headers=hdrs,
        json={
            "text": "Majhi complaint history dakhav",
            "response_language": "en",
            "source_mode": "VOICE",
            "intent": "query",
        },
    )
    assert ov_res.status_code == 200
    ov_events = [json.loads(line) for line in ov_res.text.splitlines() if line.strip()]
    ov_start = next(e for e in ov_events if e["type"] == "start")
    assert ov_start["detected_language"] == "mr"
    assert ov_start["language"] == "en"

    # 3. Switching mr -> hi -> en within one active grievance draft preserves earlier facts.
    mr_start = offline_app.post(
        "/api/chat/message",
        headers=hdrs,
        json={
            "text": "सिडको नांदेडमध्ये गेल्या चार दिवसांपासून पाणी आलेलं नाही",
            "response_language": "same",
            "source_mode": "VOICE",
        },
    )
    assert mr_start.status_code == 200
    d1 = mr_start.json()["draft"]
    sess_id = mr_start.json()["session_id"]
    draft_id = d1["draft_id"]
    assert d1["broad_location_locality"] == "CIDCO"
    assert d1["duration_text"] == "4 days"

    hi_turn = offline_app.post(
        "/api/chat/message",
        headers=hdrs,
        json={
            "text": "मेरे पास 50 घरों में पानी की समस्या है",
            "session_id": sess_id,
            "draft_id": draft_id,
            "response_language": "same",
            "source_mode": "VOICE",
        },
    )
    assert hi_turn.status_code == 200
    d2 = hi_turn.json()["draft"]
    assert d2["draft_id"] == draft_id
    assert d2["broad_location_locality"] == "CIDCO"
    assert d2["duration_text"] == "4 days"
    assert d2["affected_households"] == 50

    en_turn = offline_app.post(
        "/api/chat/message",
        headers=hdrs,
        json={
            "text": "Please note the landmark is near the main water tank",
            "session_id": sess_id,
            "draft_id": draft_id,
            "response_language": "same",
            "source_mode": "VOICE",
        },
    )
    assert en_turn.status_code == 200
    d3 = en_turn.json()["draft"]
    assert d3["draft_id"] == draft_id
    assert d3["broad_location_locality"] == "CIDCO"
    assert d3["duration_text"] == "4 days"
    assert d3["affected_households"] == 50
