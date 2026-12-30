"""Comprehensive tests for Extension 06 — Recurring Hotspots & Possible Root Causes."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import mongomock
import pytest
from fastapi.testclient import TestClient

from app.agents.predictive.hotspots import classify_episode_sequence
from app.core.config import get_settings
from app.core.database import get_session_factory, init_db, reset_engine_for_tests
from app.core.mongo import set_mongo_database_for_tests
from app.core.security import create_access_token, hash_password
from app.db.models import (
    AuditLog,
    Department,
    GrievanceHistory,
    Incident,
    PreventiveInspection,
    Ticket,
    User,
)
from app.main import create_app


@pytest.fixture()
def ext06_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("MONGODB_URI", "")
    monkeypatch.setenv("QDRANT_URL", "")
    monkeypatch.setenv("QDRANT_LOCAL_PATH", str(tmp_path / "qdrant"))
    monkeypatch.setenv("UPLOADS_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    monkeypatch.setenv("GREEN_API_POLL_ENABLED", "false")
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-extension-06-32bytes!")

    get_settings.cache_clear()
    reset_engine_for_tests()
    set_mongo_database_for_tests(mongomock.MongoClient()["voice2fix_ext06_test"])
    init_db(force=True)

    now = datetime.now(timezone.utc)
    today = now.date()

    with get_session_factory()() as db:
        db.add(Department(department_id="D021", department_name="Road Inspection Cell", service_scope="Roads", jurisdiction_type="District-wide"))
        db.add(Department(department_id="D022", department_name="Water Operations Cell", service_scope="Water leaks", jurisdiction_type="District-wide"))
        db.add(Department(department_id="D017", department_name="Women Safety Cell", service_scope="Safety", jurisdiction_type="District-wide"))

        for uid, email, role in [
            ("USR-CIT", "cit@example.com", "citizen"),
            ("USR-OFF", "off@example.com", "officer"),
            ("USR-ADM", "adm@example.com", "admin"),
        ]:
            db.add(User(
                user_id=uid, email=email, full_name=uid,
                password_hash=hash_password("Pass1234!"),
                role=role, pseudonym=uid, preferred_language="en",
            ))

        # Pattern A (DEMO CHECK): 3 live reports of ONE water leak burst in Vazirabad within 2 days
        db.add(Incident(
            incident_id="INC-BURST-1", root_ticket_id="GRV-BURST-1",
            category_id="C003", category="Water Supply", subcategory="Pipeline leakage",
            department_id="D022", department="Water Operations Cell",
            location_id="LOC-VAZ", location_label="Vazirabad", member_count=3,
            status="IN_PROGRESS", first_reported_at=now - timedelta(days=3), last_reported_at=now - timedelta(days=1),
        ))
        for idx, days_ago in enumerate((3, 2, 1), start=1):
            db.add(Ticket(
                ticket_id=f"GRV-BURST-{idx}", incident_id="INC-BURST-1",
                user_id="USR-CIT", citizen_pseudonym="USR-CIT",
                category_id="C003", category="Water Supply", subcategory="Pipeline leakage",
                department_id="D022", department="Water Operations Cell",
                status="IN_PROGRESS", location="Vazirabad",
                broad_location_locality="Vazirabad", broad_location_taluka="Nanded",
                created_at=now - timedelta(days=days_ago),
                sla_deadline=now + timedelta(days=5),
            ))

        # Pattern B (DEMO CHECK): Separate water leaks & road repair months apart in Bhokar Town (post-repair returns!)
        db.add(GrievanceHistory(
            grievance_id="H-BK-1", category_id="C003", category="Water Supply",
            subcategory="Pipeline leakage", department_id="D022",
            broad_location_taluka="Bhokar", broad_location_locality="Bhokar Town",
            submission_date=today - timedelta(days=180),
            resolution_date=today - timedelta(days=174),
            status="Resolved", resolution_days=6,
        ))
        db.add(GrievanceHistory(
            grievance_id="H-BK-2", category_id="C001", category="Roads and Infrastructure",
            subcategory="Potholes / damaged roads", department_id="D021",
            broad_location_taluka="Bhokar", broad_location_locality="Bhokar Town",
            submission_date=today - timedelta(days=110),
            resolution_date=today - timedelta(days=104),
            status="Resolved", resolution_days=6,
        ))
        db.add(GrievanceHistory(
            grievance_id="H-BK-3", category_id="C003", category="Water Supply",
            subcategory="Pipeline leakage", department_id="D022",
            broad_location_taluka="Bhokar", broad_location_locality="Bhokar Town",
            submission_date=today - timedelta(days=40),
            resolution_date=today - timedelta(days=36),
            status="Resolved", resolution_days=4,
        ))

        # Sensitive records in Bhokar Town must NEVER leak to regular officer
        db.add(GrievanceHistory(
            grievance_id="H-SENS-1", category_id="C017", category="Women and Child Welfare",
            subcategory="Harassment", department_id="D017",
            broad_location_taluka="Bhokar", broad_location_locality="Bhokar Town",
            submission_date=today - timedelta(days=60), status="Resolved",
            resolution_date=today - timedelta(days=58),
            sensitive=True, identity_hiding=True,
        ))
        db.commit()

    cit_h = {"Authorization": f"Bearer {create_access_token(user_id='USR-CIT', email='cit@example.com', role='citizen')}"}
    off_h = {"Authorization": f"Bearer {create_access_token(user_id='USR-OFF', email='off@example.com', role='officer')}"}
    adm_h = {"Authorization": f"Bearer {create_access_token(user_id='USR-ADM', email='adm@example.com', role='admin')}"}
    app = create_app()
    with TestClient(app) as client:
        yield client, cit_h, off_h, adm_h

    reset_engine_for_tests()
    get_settings.cache_clear()


def test_demo_check_burst_vs_separate_leaks_months_apart():
    """Unit check: several reports of ONE leak != recurring; separate leaks months apart == recurring."""
    burst_cases = [
        {"case_id": f"B{i}", "incident_id": None, "category_id": "C003", "category": "Water Supply",
         "locality": "Shivaji Nagar", "submitted_date": date(2026, 6, i), "resolved_date": None, "report_count": 1}
        for i in (1, 2, 3, 4)
    ]
    res_burst = classify_episode_sequence(burst_cases)
    assert res_burst["is_recurring"] is False
    assert res_burst["pattern_type"] == "SINGLE_INCIDENT_BURST"
    assert res_burst["independent_incidents"] == 1
    assert res_burst["total_reports"] == 4

    months_apart = [
        {"case_id": "R1", "incident_id": None, "category_id": "C003", "category": "Water Supply",
         "locality": "Shivaji Nagar", "submitted_date": date(2026, 1, 10), "resolved_date": date(2026, 1, 15), "report_count": 1},
        {"case_id": "R2", "incident_id": None, "category_id": "C003", "category": "Water Supply",
         "locality": "Shivaji Nagar", "submitted_date": date(2026, 4, 20), "resolved_date": date(2026, 4, 25), "report_count": 1},
        {"case_id": "R3", "incident_id": None, "category_id": "C003", "category": "Water Supply",
         "locality": "Shivaji Nagar", "submitted_date": date(2026, 8, 5), "resolved_date": None, "report_count": 1},
    ]
    res_rec = classify_episode_sequence(months_apart)
    assert res_rec["is_recurring"] is True
    assert res_rec["pattern_type"] == "CHRONIC_POST_REPAIR"
    assert res_rec["independent_incidents"] == 3
    assert res_rec["post_repair_returns"] == 2
    assert res_rec["span_days"] > 180


def test_hotspots_api_compare_redaction_and_officer_review(ext06_app):
    client, cit_h, off_h, adm_h = ext06_app

    # 1. RBAC: citizens blocked from staff hotspot endpoints
    assert client.get("/api/hotspots/recurring", headers=cit_h).status_code == 403
    assert client.post("/api/hotspots/compare", headers=cit_h).status_code == 403

    # 2. Officer sees Bhokar Town cross-category hypothesis, Vazirabad excluded as single-incident burst,
    #    and NO sensitive H-SENS-1 leakage!
    res = client.get("/api/hotspots/recurring?lookback_days=365", headers=off_h)
    assert res.status_code == 200
    body = res.json()
    assert body["summary"]["recurring_hotspots"] == 1
    assert body["summary"]["cross_category_signals"] == 1
    assert body["summary"]["single_incident_bursts_excluded"] == 1

    hs = body["hotspots"][0]
    assert hs["locality"] == "Bhokar Town"
    assert hs["root_cause_code"] == "UNDERGROUND_PIPE_LEAK"
    assert hs["is_cross_category"] is True
    assert hs["post_repair_returns"] == 1
    assert hs["verified"] is False
    assert hs["proposed_inspection"]["auto_dispatched"] is False
    cited_ids = {c["primary_case_id"] for c in hs["cited_cases"]}
    assert {"H-BK-1", "H-BK-2", "H-BK-3"}.issubset(cited_ids)
    assert "H-SENS-1" not in cited_ids
    assert len(hs["uncertainty_factors"]) >= 2

    burst = body["single_incident_bursts"][0]
    assert burst["locality"] == "Vazirabad"
    assert burst["total_reports"] == 3
    assert burst["independent_incidents"] == 1

    # 3. Admin DOES see H-SENS-1 when reviewing restricted scope
    adm_res = client.get("/api/hotspots/recurring?lookback_days=365", headers=adm_h).json()
    adm_cited = {c["primary_case_id"] for c in adm_res["hotspots"][0]["cited_cases"]}
    assert "H-SENS-1" in adm_cited

    # 4. Side-by-side compare endpoint matches demo check
    cmp_res = client.post("/api/hotspots/compare", json={"lookback_days": 365}, headers=off_h)
    assert cmp_res.status_code == 200
    cb = cmp_res.json()
    assert cb["single_incident_burst"]["locality"] == "Vazirabad"
    assert cb["recurring_hotspot"]["locality"] == "Bhokar Town"
    assert len(cb["why_only_recurring_counts"]) == 3

    # 5. Officer review workflow: DISMISS without reason -> 422; APPROVE persists + audits
    hid = hs["hotspot_id"]
    assert client.post(
        f"/api/hotspots/inspections/{hid}/review",
        json={"decision": "DISMISS", "note": "   "},
        headers=off_h,
    ).status_code == 422

    app_res = client.post(
        f"/api/hotspots/inspections/{hid}/review",
        json={"decision": "APPROVE", "note": "Schedule joint pressure test."},
        headers=off_h,
    )
    assert app_res.status_code == 200
    insp = app_res.json()["inspection"]
    assert insp["status"] == "APPROVED"
    assert insp["reviewed_by"] == "USR-OFF"

    with get_session_factory()() as db:
        assert db.query(PreventiveInspection).count() == 1
        assert db.query(AuditLog).filter(AuditLog.action == "PREVENTIVE_INSPECTION_APPROVED").count() == 1
