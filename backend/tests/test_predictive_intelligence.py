"""Comprehensive tests for Agent 05 Predictive Intelligence upgrade (zero custom ML training)."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.agents.predictive import (
    assess_ticket_risk,
    build_predictive_summary,
    get_historical_profiles,
    get_pipeline_status,
    invalidate_prediction_cache,
    normalize_locality,
    predict_recurrence_cohorts,
    run_backtest,
    run_full_prediction_pipeline,
)
from app.agents.predictive.explainer import generate_prediction_explanation
from app.agents.predictive.retrieval import retrieve_hybrid_evidence
from app.agents.predictive.stats import (
    compute_sla_prediction,
    estimate_resolution_time,
    fit_kaplan_meier,
    km_survival_at,
    select_compatible_cohort,
)
from app.core.config import get_settings
from app.core.database import get_session_factory, init_db, reset_engine_for_tests
import mongomock
from app.core.mongo import set_mongo_database_for_tests
from app.core.llm import reset_llm_client_for_tests
from app.core.security import hash_password
from app.core.tracing import reset_tracing_for_tests
from app.core.translate import _MEM_CACHE
from app.db.models import CategoryMaster, Department, Incident, Ticket, User
from app.main import create_app
from app.services.events import clear_events_for_tests
from app.services.vector import reset_vector_store_for_tests
from seed.run import run_seed


@pytest.fixture()
def seeded_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "pred_intel.db"
    qdrant_dir = tmp_path / "qdrant"
    uploads_dir = tmp_path / "uploads"

    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("QDRANT_LOCAL_PATH", str(qdrant_dir))
    monkeypatch.setenv("QDRANT_URL", "")
    monkeypatch.setenv("QDRANT_API_KEY", "")
    monkeypatch.setenv("UPLOADS_DIR", str(uploads_dir))
    monkeypatch.setenv("MONGODB_URI", "")
    monkeypatch.setenv("CLOUDINARY_URL", "")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "")
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-for-predictive-suite-32bytes")

    _MEM_CACHE.clear()
    invalidate_prediction_cache()
    clear_events_for_tests()
    get_settings.cache_clear()
    reset_engine_for_tests()
    set_mongo_database_for_tests(mongomock.MongoClient()["test_predictive_intelligence"])
    reset_vector_store_for_tests()
    reset_tracing_for_tests()
    reset_llm_client_for_tests()
    init_db()
    run_seed(skip_vectors=True, include_test_fixtures=True)

    app = create_app()
    with TestClient(app) as tc:
        yield tc

    invalidate_prediction_cache()
    clear_events_for_tests()
    reset_vector_store_for_tests()
    reset_engine_for_tests()
    reset_tracing_for_tests()
    reset_llm_client_for_tests()
    get_settings.cache_clear()
    _MEM_CACHE.clear()


def test_locality_normalization_and_km_math() -> None:
    assert normalize_locality("Vazirabad") == "vazirabad"
    assert normalize_locality("Wazirabad") == "vazirabad"
    assert normalize_locality("  Wazirabad, ") == "vazirabad"
    assert normalize_locality("Deglur") == normalize_locality("Degloor")

    # Right-censored KM check: 1 unresolved censored at day 4 must stay in risk set up to day 4
    curve = fit_kaplan_meier([(2, True), (4, False), (6, True), (10, True)])
    assert km_survival_at(curve, 0) == 1.0
    assert km_survival_at(curve, 2) == pytest.approx(0.75, abs=0.001)
    assert km_survival_at(curve, 6) == pytest.approx(0.375, abs=0.001)


def test_fallbacks_c014_c027_d009_and_sla_states(seeded_env: TestClient) -> None:
    db = get_session_factory()()
    try:
        profiles = get_historical_profiles(db, include_live=True, force_refresh=True)
        assert profiles["district"]["total"] >= 800
        assert profiles["district"]["resolved"] >= 496
        assert profiles["district"]["unresolved"] >= 304

        # C014 (4 resolved) and C027 (7 resolved) MUST trigger fallback beyond subcategory
        for cid in ("C014", "C027"):
            m = db.get(CategoryMaster, cid)
            assert m is not None
            _, fb = select_compatible_cohort(
                profiles,
                category_id=cid,
                category=m.category,
                department_id=m.responsible_department_id,
                sla_days=m.sla_days,
            )
            assert fb != "subcategory"

        # D009 has 0 historical rows — must not crash
        d009_stats = profiles["departments_stats"].get("D009")
        assert d009_stats is None

        citizen = db.query(User).filter(User.role == "citizen").first()
        cat = db.get(CategoryMaster, "C001")
        assert citizen is not None and cat is not None
        now = datetime.now(timezone.utc)

        overdue_t = Ticket(
            ticket_id="T-OVERDUE",
            user_id=citizen.user_id,
            citizen_pseudonym="C1",
            category_id=cat.category_id,
            category=cat.category,
            subcategory=cat.subcategory,
            department_id=cat.responsible_department_id,
            department=cat.responsible_department,
            status="ASSIGNED",
            urgency="HIGH",
            description="x",
            description_scrubbed="x",
            sla_days=3,
            created_at=now - timedelta(days=5),
            sla_deadline=now - timedelta(days=2),
        )
        res_ok = Ticket(
            ticket_id="T-RES-OK",
            user_id=citizen.user_id,
            citizen_pseudonym="C1",
            category_id=cat.category_id,
            category=cat.category,
            subcategory=cat.subcategory,
            department_id=cat.responsible_department_id,
            department=cat.responsible_department,
            status="RESOLVED",
            urgency="MEDIUM",
            description="x",
            description_scrubbed="x",
            sla_days=5,
            created_at=now - timedelta(days=3),
            resolved_at=now - timedelta(days=1),
            sla_deadline=now + timedelta(days=2),
        )
        res_late = Ticket(
            ticket_id="T-RES-LATE",
            user_id=citizen.user_id,
            citizen_pseudonym="C1",
            category_id=cat.category_id,
            category=cat.category,
            subcategory=cat.subcategory,
            department_id=cat.responsible_department_id,
            department=cat.responsible_department,
            status="RESOLVED",
            urgency="MEDIUM",
            description="x",
            description_scrubbed="x",
            sla_days=2,
            created_at=now - timedelta(days=5),
            resolved_at=now - timedelta(days=1),
            sla_deadline=now - timedelta(days=3),
        )
        assert compute_sla_prediction(ticket=overdue_t, profiles=profiles, now=now)["sla_state"] == "ALREADY_BREACHED"
        assert compute_sla_prediction(ticket=overdue_t, profiles=profiles, now=now)["predicted_breach_risk"] is None
        assert compute_sla_prediction(ticket=res_ok, profiles=profiles, now=now)["sla_state"] == "RESOLVED_WITHIN_SLA"
        assert compute_sla_prediction(ticket=res_late, profiles=profiles, now=now)["sla_state"] == "RESOLVED_AFTER_SLA"

        # Conditional resolution time for a ticket already open 10 days never returns total < 10d
        est = estimate_resolution_time(
            category_id=cat.category_id,
            category=cat.category,
            department_id=cat.responsible_department_id,
            sla_days=cat.sla_days,
            age_days=10.0,
            created_at=now - timedelta(days=10),
            profiles=profiles,
        )
        if est["status"] == "ESTIMATED":
            assert est["expected_total_days_range"][0] >= 10.0
            assert est["guaranteed_deadline"] is False
    finally:
        db.close()


def test_leak_free_backtest_qdrant_degradation_and_explainer_guard(seeded_env: TestClient) -> None:
    db = get_session_factory()()
    try:
        # Chronological backtest (no future leakage, computes Brier + MAE + coverage)
        bt = run_backtest(db)
        assert bt["status"] == "OK"
        assert bt["evaluated_cases"] > 0
        assert "brier_score" in bt
        assert "baseline_comparison" in bt
        assert "resolution_evaluation" in bt
        assert bt["recurrence_evaluation"]["status"] == "INSUFFICIENT_GROUND_TRUTH"

        # Future-data leakage guard on profiles
        past_cutoff = date(2025, 1, 1)
        past_prof = get_historical_profiles(db, as_of=past_cutoff, include_live=False, force_refresh=True)
        assert past_prof["observation_cutoff"] == "2025-01-01"
        assert all(r["submission_date"] <= past_cutoff for r in past_prof["records"])

        # Qdrant outage degrades cleanly to SQL fallback
        with patch("app.agents.predictive.retrieval.get_vector_store", side_effect=RuntimeError("qdrant down")):
            ev = retrieve_hybrid_evidence(db, query_text="water leakage", category_id="C003", top_k=4)
            assert ev["degraded"] is True
            assert ev["retrieval_mode"] == "sql_fallback"

        # Explainer strips fabricated IDs and falls back cleanly on LLM error
        sla_mock = {"sla_state": "PREDICTED_AT_RISK", "predicted_breach_risk": 0.55, "effective_sample_size": 20, "fallback_level": "subcategory", "evidence_quality": "HIGH", "remaining_hours": 18, "data_provenance": "SYNTHETIC_ARCHIVE"}
        res_mock = {"expected_remaining_days_range": [1.0, 4.0], "historical_p50_days": 3.0, "historical_p90_days": 7.0}
        with patch("app.agents.predictive.explainer.get_llm_client", side_effect=RuntimeError("llm down")):
            exp = generate_prediction_explanation(
                ticket_summary="pipe leak",
                category="Water Supply",
                subcategory="Pipeline leakage",
                department="Water Supply Department",
                sla=sla_mock,
                resolution=res_mock,
                evidence=[{"grievance_id": "GRV-REAL-1", "status": "Resolved", "resolution_duration_days": 3, "excerpt": "Fixed"}],
                contextual_signals=[],
            )
            assert exp["model"] == "deterministic-template-v1"
            assert exp["cited_ids"] == ["GRV-REAL-1"]
    finally:
        db.close()


def test_continuous_live_data_pipeline_and_department_rbac(seeded_env: TestClient) -> None:
    db = get_session_factory()()
    try:
        citizen = db.query(User).filter(User.role == "citizen").first()
        d002 = db.get(Department, "D002")
        d007 = db.get(Department, "D007")
        cat = db.query(CategoryMaster).filter(CategoryMaster.responsible_department_id == "D002").first()
        assert citizen and d002 and d007 and cat

        before_status = get_pipeline_status(db)
        now = datetime.now(timezone.utc)
        new_ticket = Ticket(
            ticket_id="GRV-LIVE-NEW-01",
            user_id=citizen.user_id,
            citizen_pseudonym="CIT-LIVE",
            category_id=cat.category_id,
            category=cat.category,
            subcategory=cat.subcategory,
            department_id="D002",
            department=d002.department_name,
            status="RESOLVED",
            urgency="HIGH",
            description="New resolved pipeline ticket",
            description_scrubbed="New resolved pipeline ticket",
            broad_location_locality="Wazirabad",
            broad_location_taluka="Nanded",
            sla_days=3,
            created_at=now - timedelta(days=4),
            resolved_at=now - timedelta(days=1),
            sla_deadline=now - timedelta(days=1),
        )
        db.add(new_ticket)
        # Ensure duplicate ongoing cluster counted distinctly from recurrence
        db.add(
            Incident(
                incident_id="INC-DUP-ONGOING",
                category_id=cat.category_id,
                category=cat.category,
                subcategory=cat.subcategory,
                department_id="D002",
                department=d002.department_name,
                member_count=4,
                unique_reporters=4,
                status="IN_PROGRESS",
            )
        )
        db.commit()

        pipe = run_full_prediction_pipeline(db, trigger="unit_test", refresh_qdrant=False)
        db.commit()
        assert pipe["no_custom_ml_training"] is True
        assert pipe["live_grievances_included"]["total"] == before_status["live_grievances_included"]["total"] + 1
        assert pipe["live_grievances_included"]["resolved"] == before_status["live_grievances_included"]["resolved"] + 1

        summary = build_predictive_summary(db, department_id="D002", window_days=30, actor_role="department")
        assert summary["recurrence"]["live_distinction"]["duplicate_ongoing_clusters"] >= 1
        assert summary["data_provenance"] == "SYNTHETIC_ARCHIVE + LIVE_DATABASE"

        # Department user login & cross-department block on /api/department/predictions
        if db.query(User).filter(User.email == d002.contact_email).first() is None:
            db.add(
                User(
                    user_id="USR-D002-PRED",
                    full_name="Water Officer",
                    email=d002.contact_email,
                    password_hash=hash_password("Dept@1234"),
                    role="department",
                    department_id="D002",
                    pseudonym="DEPT-D002-PRED",
                    preferred_language="en",
                    is_active=True,
                    email_verified=True,
                )
            )
            db.commit()
        d002_email = d002.contact_email
    finally:
        db.close()

    login = seeded_env.post("/api/auth/login", json={"email": d002_email, "password": "Dept@1234", "role_portal": "department"})
    assert login.status_code == 200
    hdr = {"Authorization": f"Bearer {login.json()['access_token']}"}
    ok_res = seeded_env.get("/api/department/predictions?window=30", headers=hdr)
    assert ok_res.status_code == 200
    assert ok_res.json()["department_id"] == "D002"
    bad_res = seeded_env.get("/api/department/predictions?department_id=D007", headers=hdr)
    assert bad_res.status_code == 403
