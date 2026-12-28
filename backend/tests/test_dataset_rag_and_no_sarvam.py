"""Tests verifying Sarvam removal, automatic Qdrant dataset indexing, and vector-RAG category detection."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.agents.intake.agent import process_intake_message
from app.core.config import get_settings
from app.core.database import get_session_factory, init_db, reset_engine_for_tests
import mongomock
from app.core.mongo import set_mongo_database_for_tests
from app.core.llm import reset_llm_client_for_tests
from app.core.nlp import invalidate_gazetteer_cache
from app.core.security import hash_password
from app.core.tracing import reset_tracing_for_tests
from app.core.translate import _MEM_CACHE
from app.db.models import CategoryMaster, Department, GrievanceHistory, User
from app.main import create_app
from app.services import dataset_rag, grievance_index, vector
from app.services.events import clear_events_for_tests


@pytest.fixture()
def fresh_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "fresh_rag.db"
    qdrant_dir = tmp_path / "qdrant_fresh"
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
    monkeypatch.setenv("EMBEDDING_API_KEY", "")
    monkeypatch.setenv("EMBEDDING_MODEL", "")
    monkeypatch.setenv("EMBEDDING_API_URL", "")
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-rag-no-sarvam-32bytes")

    _MEM_CACHE.clear()
    invalidate_gazetteer_cache()
    clear_events_for_tests()
    get_settings.cache_clear()
    reset_engine_for_tests()
    set_mongo_database_for_tests(mongomock.MongoClient()["rag_test_db"])
    vector.reset_vector_store_for_tests()
    reset_tracing_for_tests()
    reset_llm_client_for_tests()
    init_db()

    app = create_app()
    with TestClient(app) as client:
        yield client

    invalidate_gazetteer_cache()
    clear_events_for_tests()
    vector.reset_vector_store_for_tests()
    reset_engine_for_tests()
    reset_tracing_for_tests()
    reset_llm_client_for_tests()


def test_health_and_voice_status_report_local_female_tts_and_no_sarvam(fresh_env: TestClient) -> None:
    health = fresh_env.get("/health")
    assert health.status_code == 200
    hbody = health.json()
    assert "sarvam" not in str(hbody).lower()
    assert hbody["tts"]["provider"] == "local_device"
    assert hbody["tts"]["server_tts_ready"] is False
    assert hbody["tts"]["realtime_duplex_ready"] is False
    assert hbody["tts"]["note"] == "device_tts_readiness_is_client_reported"

    # Legacy Sarvam /api/voice/status endpoint remains removed.
    status = fresh_env.get("/api/voice/status")
    assert status.status_code == 404


def test_empty_db_and_qdrant_auto_seed_and_index_all_datasets(fresh_env: TestClient) -> None:
    db = get_session_factory()()
    try:
        assert db.query(Department).count() == 0
        assert db.query(CategoryMaster).count() == 0
        assert db.query(GrievanceHistory).count() == 0
    finally:
        db.close()

    first = grievance_index.reconcile(history=True, seed_missing_sql=True)
    assert first["taxonomy"]["departments_written"] == 20
    assert first["taxonomy"]["categories_written"] == 30
    assert first["history"] == 800
    assert first["written"] == 800

    # Second reconcile is strictly idempotent.
    second = grievance_index.reconcile(history=True, seed_missing_sql=True)
    assert second["taxonomy"]["departments_written"] == 0
    assert second["taxonomy"]["departments_unchanged"] == 20
    assert second["taxonomy"]["categories_written"] == 0
    assert second["taxonomy"]["categories_unchanged"] == 30
    assert second["written"] == 0
    assert second["unchanged"] == 800

    assets = fresh_env.get("/api/assets")
    assert assets.status_code == 200
    abody = assets.json()
    assert abody["live_counts"] == {
        "departments": 20,
        "category_master": 30,
        "grievance_history": 800,
    }
    assert abody["vector_store"]["collections"] == {
        "departments_v1": 20,
        "category_master_v1": 30,
        "grievances_v1": 800,
    }


def test_ration_distribution_screenshot_regression_via_vector_rag_when_llm_returns_other(
    fresh_env: TestClient,
) -> None:
    # Start from empty SQL & empty Qdrant, auto-index all datasets.
    grievance_index.reconcile(history=True, seed_missing_sql=True)

    db = get_session_factory()()
    try:
        user = User(
            user_id="USR-CIT-RAG-TEST",
            full_name="RAG Test Citizen",
            email="ragtest@example.com",
            password_hash=hash_password("Pass@1234"),
            role="citizen",
            pseudonym="ANON-RAGTEST",
            preferred_language="en",
            is_active=True,
            email_verified=True,
        )
        db.add(user)
        db.commit()

        # Simulate an LLM returning 'Other' / 'Needs Review' / 'UNMAPPED'.
        fake_llm = MagicMock()
        fake_llm.generate_json.return_value = (
            {
                "language": "en",
                "category_id": "UNMAPPED",
                "category": "Other",
                "subcategory": "Needs Review",
                "description": "beneficiary reports an issue with ration distribution in Ardhapur Town.",
                "description_en": "beneficiary reports an issue with ration distribution in Ardhapur Town.",
                "broad_location_taluka": "Ardhapur",
                "broad_location_locality": "Ardhapur Town",
                "location": "Ardhapur Town, Ardhapur",
                "urgency": "MEDIUM",
                "missing_details": [],
                "is_possibly_sensitive": False,
                "sentiment": {"label": "NEGATIVE", "score": 0.6},
                "confidence": 0.35,
                "reasoning": "Uncertain.",
            },
            "mock-other-llm",
        )

        with patch("app.agents.intake.agent.get_llm_client", return_value=fake_llm):
            result = process_intake_message(
                db,
                user=user,
                text="beneficiary reports an issue with ration distribution in Ardhapur Town.",
                language_hint="en",
                intent_hint="grievance",
            )

        draft = result["draft"]
        assert draft["category_id"] == "C025"
        assert draft["category"] == "Food and Civil Supplies"
        assert draft["subcategory"] == "Ration shop service grievance"
        assert draft["department_id"] == "D015"
        assert draft["department"] == "Food and Civil Supplies Department"
        assert draft["broad_location_taluka"] == "Ardhapur"
        assert draft["broad_location_locality"] == "Ardhapur Town"
        assert draft["payload"]["category_match_source"] == "qdrant_rag"
    finally:
        db.close()


@pytest.mark.parametrize(
    ("query", "expected_category_id"),
    [
        ("Large pothole on the main road causing accidents near Shivaji Nagar", "C001"),
        ("Water pipeline leakage wasting drinking water in Itwara", "C003"),
        ("आमच्या भागात तीन दिवसांपासून पाणी आलेलं नाही", "C004"),
        ("Blocked drainage overflowing gutter near market road", "C008"),
        ("Streetlight not working on lane 4 making the road dark", "C009"),
        ("Exposed live electric wire sparking dangerously on the pole", "C010"),
        ("Harassment and women safety threat near bus stand", "C017"),
        ("Ration shop refusing to give foodgrain quota to beneficiary", "C025"),
    ],
)
def test_vector_rag_detects_multilingual_categories_accurately(
    fresh_env: TestClient,
    query: str,
    expected_category_id: str,
) -> None:
    grievance_index.reconcile(history=True, seed_missing_sql=True)
    db = get_session_factory()()
    try:
        candidates = dataset_rag.retrieve_category_candidates(db, query, query, limit=3)
        assert candidates, f"Expected RAG candidates for: {query}"
        assert candidates[0]["category_id"] == expected_category_id
    finally:
        db.close()


def test_unrelated_noise_stays_unmapped(fresh_env: TestClient) -> None:
    grievance_index.reconcile(history=True, seed_missing_sql=True)
    db = get_session_factory()()
    try:
        candidates = dataset_rag.retrieve_category_candidates(
            db, "xyzqwerty zzzzqqqq", "xyzqwerty zzzzqqqq", limit=3
        )
        assert candidates == [] or candidates[0]["fused_score"] < 0.45
    finally:
        db.close()
