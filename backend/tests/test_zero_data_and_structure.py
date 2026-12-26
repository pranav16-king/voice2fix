"""Verify modular per-agent folder structure, zero-row schema startup, and real zero-data calculations."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.agents.predictive import compute_duration_baselines, generate_bottleneck_insights, assess_ticket_risk
from app.core.config import get_settings
from app.core.database import get_session_factory, init_db, reset_engine_for_tests
import mongomock
from app.core.mongo import set_mongo_database_for_tests
from app.core.llm import reset_llm_client_for_tests
from app.core.tracing import reset_tracing_for_tests
from app.db.models import CategoryMaster, Department, GrievanceHistory, Incident, Ticket, User
from app.main import create_app
from app.services.events import clear_events_for_tests
from app.services.vector import reset_vector_store_for_tests


def test_per_agent_folder_structure() -> None:
    agents_root = Path(__file__).resolve().parents[1] / "app" / "agents"
    top_py = {p.name for p in agents_root.glob("*.py")}
    assert top_py == {"__init__.py"}
    agent_dirs = {p.name for p in agents_root.iterdir() if p.is_dir() and not p.name.startswith("__")}
    assert agent_dirs == {"action", "duplicate", "intake", "policy", "predictive", "rag"}
    for name in agent_dirs:
        assert (agents_root / name / "__init__.py").is_file()
        assert (agents_root / name / "agent.py").is_file()


def test_empty_schema_startup_and_real_zero_data_calculations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "empty_schema.db"
    qdrant_dir = tmp_path / "qdrant"
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("QDRANT_LOCAL_PATH", str(qdrant_dir))
    monkeypatch.setenv("QDRANT_URL", "")
    monkeypatch.setenv("MONGODB_URI", "")
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-empty-schema-check-32b")

    get_settings.cache_clear()
    reset_engine_for_tests()
    set_mongo_database_for_tests(mongomock.MongoClient()["test_zero_data_and_structure"])
    reset_vector_store_for_tests()
    reset_tracing_for_tests()
    reset_llm_client_for_tests()
    clear_events_for_tests()

    app = create_app()
    with TestClient(app) as client:
        # 1. Startup must keep all tables empty (pure schema, zero demo data)
        h = client.get("/api/health").json()
        assert h["status"] == "ok"
        assert h["counts"] == {"categories": 0, "tickets": 0, "incidents": 0}

        status_res = client.get("/api/auth/setup-status").json()
        assert status_res["staff_initialized"] is False
        assert status_res["users_count"] == 0
        assert status_res["departments_count"] == 0

        # 2. Predictive baselines on empty DB return zero fake samples
        db = get_session_factory()()
        try:
            assert db.query(User).count() == 0
            assert db.query(Department).count() == 0
            assert db.query(CategoryMaster).count() == 0
            assert db.query(GrievanceHistory).count() == 0
            assert db.query(Ticket).count() == 0
            assert db.query(Incident).count() == 0

            baselines = compute_duration_baselines(db)
            assert baselines["global"]["n"] == 0
            assert baselines["global"]["durations"] == []
            assert baselines["global"]["breach_rate"] == 0.0
            assert baselines["global"]["p50"] == 0.0
            assert baselines["global"]["p90"] == 0.0

            assert generate_bottleneck_insights(db, persist=False) == []

            now = datetime.now(timezone.utc)
            sample_open = Ticket(
                ticket_id="GRV-TEST-0001",
                user_id="USR-1",
                citizen_pseudonym="ANON-1",
                category_id="UNMAPPED",
                category="Water Supply",
                subcategory="Leakage",
                department_id="D002",
                department="Water Supply Department",
                status="RECEIVED",
                urgency="MEDIUM",
                description="Test complaint",
                description_scrubbed="Test complaint",
                summary_en="Test complaint",
                language="en",
                location="Nanded",
                location_id="UNKNOWN",
                sla_days=4,
                sla_deadline=now + timedelta(days=2),
                created_at=now - timedelta(days=2),
            )
            risk_res = assess_ticket_risk(db, sample_open, now=now, persist=False, create_alerts=False)
            assert risk_res["sample_size_n"] == 0
            assert risk_res["low_data"] is True
            assert "INSUFFICIENT_EVIDENCE" in risk_res["basis_text"]
            assert "n=0 compatible resolved" in risk_res["basis_text"]
        finally:
            db.close()

        # 3. Real initial Admin bootstrap succeeds once and blocks repeat initialization
        boot = client.post(
            "/api/auth/bootstrap-admin",
            json={
                "full_name": "Municipal Admin",
                "email": "municipal.admin@example.org",
                "password": "StrongPassword!123",
                "mobile_number": "9876543210",
                "preferred_language": "en",
            },
        )
        assert boot.status_code == 201
        assert boot.json()["user"]["role"] == "admin"

        second = client.post(
            "/api/auth/bootstrap-admin",
            json={
                "full_name": "Another Admin",
                "email": "another@example.org",
                "password": "StrongPassword!123",
                "mobile_number": "9876543211",
                "preferred_language": "en",
            },
        )
        assert second.status_code == 409
