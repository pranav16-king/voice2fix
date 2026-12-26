"""Regression tests for the centralized priority engine, unified analysis snapshot,
draft-to-ticket consistency, RAG-before-policy confidence, and operational AI summary.
"""

from __future__ import annotations

from pathlib import Path

import mongomock
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import get_session_factory, init_db, reset_engine_for_tests
from app.core.llm import reset_llm_client_for_tests
from app.core.mongo import set_mongo_database_for_tests
from app.core.priority import (
    DEFAULT_PRIORITY_THRESHOLDS,
    build_operational_summary,
    compute_priority,
)
from app.core.tracing import reset_tracing_for_tests
from app.db.models import CategoryMaster, Draft, Ticket
from app.main import create_app
from app.services.events import clear_events_for_tests
from app.services.vector import reset_vector_store_for_tests
from seed.run import run_seed


@pytest.fixture()
def offline_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("QDRANT_LOCAL_PATH", str(tmp_path / "qdrant"))
    monkeypatch.setenv("QDRANT_URL", "")
    monkeypatch.setenv("QDRANT_API_KEY", "")
    monkeypatch.setenv("UPLOADS_DIR", str(tmp_path / "uploads"))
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
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-priority-snapshot-32bytes")

    clear_events_for_tests()
    get_settings.cache_clear()
    reset_engine_for_tests()
    set_mongo_database_for_tests(mongomock.MongoClient()["test_priority_snapshot"])
    reset_vector_store_for_tests()
    reset_tracing_for_tests()
    reset_llm_client_for_tests()
    init_db()
    run_seed(skip_vectors=True)
    return TestClient(create_app())


def _register_citizen(client: TestClient, email: str) -> dict[str, str]:
    res = client.post(
        "/api/auth/register",
        json={
            "full_name": "Priority Test Citizen",
            "email": email,
            "password": "StrongPassword@123",
            "mobile_number": "9876500112",
            "preferred_language": "en",
        },
    )
    assert res.status_code == 201
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_c003_water_pipeline_priority_and_photo_invariance(offline_client: TestClient) -> None:
    with get_session_factory()() as db:
        master = db.get(CategoryMaster, "C003")
        assert master is not None
        text = (
            "There is a water pipeline leakage near the government school in Ardhapur Town. "
            "Water has been continuously flowing on the road for the last three days. "
            "Please repair the pipeline."
        )
        base = compute_priority(
            master_row=master,
            urgency="MEDIUM",
            text_en=text,
            location="Near government school in Ardhapur Town, Nanded",
            duration_text="3 days",
            affected_households=None,
        )
        with_photo = compute_priority(
            master_row=master,
            urgency="MEDIUM",
            text_en=text,
            location="Near government school in Ardhapur Town, Nanded",
            duration_text="3 days",
            affected_households=None,
            has_verified_evidence=True,
        )

    assert base["priority"] == "MEDIUM"
    assert base["priority_score"] == 50.0
    assert base["safety_risk"] == "LOW"
    assert base["urgency"] == "MEDIUM"
    assert base["thresholds"] == DEFAULT_PRIORITY_THRESHOLDS
    assert "Number of people affected" in base["unknown_factors"]
    assert base["factors"]["excludes_group_count"] is True
    # Attaching a photo must never inflate priority score or label.
    assert with_photo["priority_score"] == base["priority_score"]
    assert with_photo["priority"] == base["priority"]

    summary = build_operational_summary(
        category="Water Supply",
        subcategory="Pipeline leakage",
        location="Near government school in Ardhapur Town, Nanded",
        taluka="Ardhapur",
        locality="Ardhapur Town",
        landmark="government school",
        duration_text="3 days",
        affected_households=None,
        description_en=text,
        priority_result=base,
    )
    assert summary != text
    assert "Water Supply (Pipeline leakage)" in summary
    assert "3 days" in summary
    assert "People affected not specified." in summary


def test_critical_safety_override_and_separate_concepts(offline_client: TestClient) -> None:
    with get_session_factory()() as db:
        master = db.get(CategoryMaster, "C010")
        assert master is not None
        res = compute_priority(
            master_row=master,
            urgency="HIGH",
            text_en="Live exposed wire hanging near children on the street.",
            location="Shivaji Nagar, Nanded",
        )
    assert res["priority"] == "CRITICAL"
    assert res["safety_risk"] == "CRITICAL"
    assert res["priority_score"] >= DEFAULT_PRIORITY_THRESHOLDS["critical_min"]


def test_draft_and_submitted_ticket_share_exact_snapshot_and_summary(offline_client: TestClient) -> None:
    hdrs = _register_citizen(offline_client, "snap.citizen@test.local")
    raw_text = (
        "There is a water pipeline leakage near the government school in Ardhapur Town. "
        "Water has been continuously flowing on the road for the last three days. "
        "Please repair the pipeline."
    )
    draft_res = offline_client.post(
        "/api/chat/message",
        headers=hdrs,
        json={"text": raw_text, "source_mode": "VOICE"},
    )
    assert draft_res.status_code == 200
    draft = draft_res.json()["draft"]
    assert draft["category_id"] == "C003"
    assert draft["department"] == "Water Supply Department"
    assert draft["priority"] == draft["analysis_snapshot"]["priority"]
    assert draft["priority_score"] == draft["analysis_snapshot"]["priority_score"]
    assert draft["ai_summary"] != raw_text
    assert draft["priority"] == "MEDIUM"
    assert 35.0 <= draft["priority_score"] < 60.0

    # Confirm draft -> submitted ticket MUST keep exact same reviewed priority & operational summary.
    confirm_res = offline_client.post(
        f"/api/drafts/{draft['draft_id']}/confirm",
        headers=hdrs,
        json={"submit_anyway": True, "expected_version": draft["version"]},
    )
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    ticket = body["ticket"]
    assert body["priority_band"] == draft["priority"]
    assert body["priority_score"] == draft["priority_score"]
    assert ticket["priority"] == draft["priority"]
    assert ticket["priority_score"] == draft["priority_score"]
    assert ticket["department"] == "Water Supply Department"
    assert ticket["ai_summary"] != raw_text
    assert ticket["summary_en"] == ticket["ai_summary"]
    assert body["policy"]["confidence"]["intake"] == draft["confidence"]
    assert body["policy"]["priority_reassessed"] is False
    assert ticket["analysis_snapshot"]["confidence"]["policy_evaluated"] is True
    assert "sla_policy" in ticket["analysis_snapshot"]

    # Idempotent re-confirm must return the exact same ticket without changing priority.
    repeat = offline_client.post(
        f"/api/drafts/{draft['draft_id']}/confirm",
        headers=hdrs,
        json={"submit_anyway": True},
    )
    assert repeat.status_code == 200
    assert repeat.json()["already_submitted"] is True
    assert repeat.json()["ticket_id"] == body["ticket_id"]

    with get_session_factory()() as db:
        t_row = db.get(Ticket, body["ticket_id"])
        d_row = db.get(Draft, draft["draft_id"])
        assert t_row is not None and d_row is not None
        assert t_row.priority_band == "MEDIUM"
        assert t_row.priority_score == draft["priority_score"]
        assert t_row.analysis_snapshot_json.get("policy_version")
        assert d_row.payload_json.get("analysis_snapshot", {}).get("priority") == "MEDIUM"


def test_decoupled_6_class_sentiment(offline_client: TestClient) -> None:
    from app.core.nlp import compute_sentiment

    assert compute_sentiment(
        "There is a water pipeline leakage near the government school.",
        "There is a water pipeline leakage near the government school.",
        urgency="HIGH",
    )["label"] == "NEUTRAL"
    assert compute_sentiment(
        "",
        "तीन दिवस झाले पण अजून कोणी पाईपलाईन दुरुस्त करायला आलेलं नाही.",
    )["label"] == "NEGATIVE"
    s_strong = compute_sentiment(
        "I have complained five times, but nobody is taking action!",
        "मैंने पांच बार complaint की है, फिर भी कोई action नहीं ले रहा है!",
    )
    assert s_strong["label"] == "STRONGLY_NEGATIVE"
    assert "anger" in s_strong["indicators"]
    assert compute_sentiment("", "Thank you, माझी complaint resolve झाली.")["label"] == "POSITIVE"
    assert compute_sentiment("", "Road repair अच्छा हुआ, पण drainage चा problem अजून आहे.")["label"] == "MIXED"
    # Calm report of a critical hazard stays NEUTRAL (never coupled to urgency!).
    assert compute_sentiment("Live electric wire near school.", "School के पास live electric wire पड़ी है।", urgency="CRITICAL")["label"] == "NEUTRAL"
    s_fear = compute_sentiment("", "मला खूप भीती वाटते, कोणी तरी मला धमकी देत आहे.")
    assert s_fear["label"] == "NEGATIVE"
    assert "fear" in s_fear["indicators"]
    assert compute_sentiment("", "आमच्या area मध्ये ते... म्हणजे... काहीतरी problem आहे.")["label"] == "UNKNOWN"

    # Sentiment never alters priority score for the same factual complaint.
    with get_session_factory()() as db:
        master = db.get(CategoryMaster, "C009")
        calm = compute_priority(master_row=master, urgency="MEDIUM", text_en="Please repair the streetlight near my house.", location="CIDCO")
        angry = compute_priority(master_row=master, urgency="MEDIUM", text_en="I am extremely angry! Please repair the streetlight near my house.", location="CIDCO")
    assert calm["priority_score"] == angry["priority_score"]
    assert calm["priority"] == angry["priority"]


def test_affected_numeric_and_text_scope(offline_client: TestClient) -> None:
    from app.core.nlp import extract_duration_and_households, parse_affected_input
    from app.core.priority import build_operational_summary

    # Numeric counts across English, Marathi, Hindi (strictly separates people vs households)
    p3 = parse_affected_input("3 person")
    assert p3["affected_people"]["count"] == 3
    assert p3["affected_people"]["display"] == "3 people"
    assert p3["affected_households"] is None

    p_mar = extract_duration_and_households("संपूर्ण कॉलनी मध्ये तीन दिवसांपासून पाणी नाही")
    assert p_mar["affected_households"] is None
    assert p_mar["affected_scope"] == "Complete colony"
    assert p_mar["affected_scope_tier"] == "wide"

    # Typos like "complete colouany" and "complete schoole"
    p_col = parse_affected_input("complete colouany")
    assert p_col["affected_households"] is None
    assert p_col["affected_scope"] == "Complete colony"
    assert p_col["affected_scope_tier"] == "wide"

    p_sch = parse_affected_input("complete schoole")
    assert p_sch["affected_households"] is None
    assert p_sch["affected_scope"] == "Complete school"
    assert p_sch["affected_scope_tier"] == "institutional"

    # Plain landmark "near the government school" must NOT trigger affected scope!
    p_landmark = extract_duration_and_households(
        "There is a water pipeline leakage near the government school in Ardhapur Town."
    )
    assert p_landmark["affected_households"] is None
    assert p_landmark["affected_scope"] is None

    with get_session_factory()() as db:
        master = db.get(CategoryMaster, "C003")
        base = compute_priority(master_row=master, urgency="MEDIUM", text_en="Water leakage.", location="Ardhapur")
        three = compute_priority(master_row=master, urgency="MEDIUM", text_en="Water leakage.", location="Ardhapur", affected_scope="3 person")
        colony = compute_priority(master_row=master, urgency="MEDIUM", text_en="Water leakage.", location="Ardhapur", affected_scope="complete colouany")
        school = compute_priority(master_row=master, urgency="MEDIUM", text_en="Water leakage.", location="Ardhapur", affected_scope="complete schoole")

    assert three["affected_people"]["count"] == 3
    assert three["affected_people"]["display"] == "3 people"
    assert three["affected_households"] is None
    assert colony["affected_households"] is None
    assert colony["affected_scope"] == "Complete colony"
    assert colony["priority_score"] > three["priority_score"] > base["priority_score"]
    assert school["priority_score"] > three["priority_score"]
    assert "Affected: Complete colony." in build_operational_summary(
        category="Water Supply",
        subcategory="Pipeline leakage",
        location="Ardhapur",
        affected_scope=colony["affected_scope"],
        priority_result=colony,
    )
