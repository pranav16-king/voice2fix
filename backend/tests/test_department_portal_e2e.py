"""End-to-end backend audit test suite for the Department Role (`role="department"`).

Uses an isolated in-memory mongomock database + FastAPI TestClient (zero live Atlas calls).
Covers every endpoint used by the Department Portal and verifies:
- Strict RBAC & cross-department isolation (403 on cross-dept and unlinked accounts)
- Restricted / identity-hiding PII & GPS masking across detail, workorders, geo, CSV, predictions
- Honest empty states (empty department D009)
- Resilience against naive/aware datetimes, None fields, missing related docs, and null JSON bodies
- Work-order status sync (`OPEN`/`ASSIGNED` -> `ACCEPTED` -> `IN_PROGRESS` -> `RESOLVED_PENDING_CITIZEN`)
- Multipart after-photo resolve, multipart no-photo resolve, JSON resolve, and orphan-free rejection
- Tasks, escalations, HumanFollowupSection connectivity routes, directory, and media authorization
"""

from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import mongomock
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.agents.predictive.stats import invalidate_prediction_cache
from app.core.config import get_settings
from app.core.database import get_session_factory, init_db, reset_engine_for_tests
from app.core.llm import reset_llm_client_for_tests
from app.core.mongo import get_mongo_database, set_mongo_database_for_tests
from app.core.security import create_access_token, hash_password
from app.core.tracing import reset_tracing_for_tests
from app.core.translate import _MEM_CACHE
from app.db.models import (
    Alert,
    Attachment,
    BottleneckReport,
    CategoryMaster,
    Department,
    Incident,
    IncidentMember,
    PolicyDecision,
    RiskAssessment,
    Ticket,
    TicketTimeline,
    User,
    WorkOrder,
)
from app.main import create_app
from app.services import reliability
from app.services.events import clear_events_for_tests
from app.services.vector import reset_vector_store_for_tests


def _jpeg_bytes(color: tuple[int, int, int] = (40, 120, 200)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=color).save(buf, format="JPEG")
    return buf.getvalue()


def _hdr(user_id: str, role: str, email: str) -> dict[str, str]:
    token = create_access_token(user_id=user_id, role=role, email=email)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def dept_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    for key in (
        "QDRANT_URL",
        "QDRANT_API_KEY",
        "MONGODB_URI",
        "CLOUDINARY_URL",
        "CLOUDINARY_CLOUD_NAME",
        "CLOUDINARY_API_KEY",
        "CLOUDINARY_API_SECRET",
        "LANGFUSE_PUBLIC_KEY",
        "LANGFUSE_SECRET_KEY",
        "GROQ_API_KEY",
        "OPENROUTER_API_KEY",
        "GEMINI_API_KEY",
        "BREVO_API_KEY",
    ):
        monkeypatch.setenv(key, "")
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("QDRANT_LOCAL_PATH", str(tmp_path / "qdrant"))
    monkeypatch.setenv("UPLOADS_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-dept-e2e-suite-32bytes!!")

    _MEM_CACHE.clear()
    clear_events_for_tests()
    invalidate_prediction_cache()
    get_settings.cache_clear()
    reset_engine_for_tests()
    mdb = mongomock.MongoClient()["voice2fix_dept_e2e"]
    set_mongo_database_for_tests(mdb)
    reset_vector_store_for_tests()
    reset_tracing_for_tests()
    reset_llm_client_for_tests()
    init_db()

    now = datetime.now(timezone.utc)
    naive_now = now.replace(tzinfo=None)

    db = get_session_factory()()
    try:
        # 3 departments: D002 (Water, populated), D007 (Roads, other dept), D009 (Empty dept)
        db.add_all(
            [
                Department(
                    department_id="D002",
                    department_name="Water Supply Department",
                    service_scope="Pipelines and drinking water",
                    jurisdiction_type="District-wide",
                    jurisdiction_mapping="Nanded; Bhokar",
                    jurisdictions_json=["Nanded", "Bhokar"],
                    contact_email="water.desk@voice2fix.test",
                    is_active=True,
                ),
                Department(
                    department_id="D007",
                    department_name="Rural Roads Department",
                    service_scope="Culverts and rural roads",
                    jurisdiction_type="District-wide",
                    jurisdiction_mapping="Bhokar; Hadgaon",
                    jurisdictions_json=["Bhokar", "Hadgaon"],
                    contact_email="roads.desk@voice2fix.test",
                    is_active=True,
                ),
                Department(
                    department_id="D009",
                    department_name="Empty Test Department",
                    service_scope="No tickets yet",
                    jurisdiction_type="District-wide",
                    jurisdiction_mapping="Nanded",
                    jurisdictions_json=["Nanded"],
                    contact_email="empty.desk@voice2fix.test",
                    is_active=True,
                ),
            ]
        )
        db.add_all(
            [
                CategoryMaster(
                    category_id="C003",
                    category="Water Supply",
                    subcategory="Pipeline leakage",
                    responsible_department_id="D002",
                    responsible_department="Water Supply Department",
                    default_assignee="Water Supply - Duty Officer",
                    sla_days=2,
                    sensitive=False,
                    identity_hiding=False,
                    default_priority="HIGH",
                    auto_resolution_allowed=True,
                ),
                CategoryMaster(
                    category_id="C014",
                    category="Social Protection",
                    subcategory="Confidential harassment",
                    responsible_department_id="D002",
                    responsible_department="Water Supply Department",
                    default_assignee="Water Supply - Duty Officer",
                    sla_days=1,
                    sensitive=True,
                    identity_hiding=True,
                    default_priority="CRITICAL",
                    auto_resolution_allowed=False,
                ),
                CategoryMaster(
                    category_id="C001",
                    category="Roads and Infrastructure",
                    subcategory="Potholes / damaged roads",
                    responsible_department_id="D007",
                    responsible_department="Rural Roads Department",
                    default_assignee="Rural Roads - Duty Officer",
                    sla_days=4,
                    sensitive=False,
                    identity_hiding=False,
                    default_priority="MEDIUM",
                    auto_resolution_allowed=True,
                ),
            ]
        )
        pw = hash_password("TestPass@1234")
        db.add_all(
            [
                User(
                    user_id="U-CIT-1",
                    full_name="Asha Citizen",
                    email="asha.citizen@voice2fix.test",
                    mobile_number="9876543210",
                    password_hash=pw,
                    role="citizen",
                    pseudonym="CIT-ASHA-01",
                    is_active=True,
                    email_verified=True,
                ),
                User(
                    user_id="U-D002",
                    full_name="Water Officer",
                    email="water.desk@voice2fix.test",
                    password_hash=pw,
                    role="department",
                    department_id="D002",
                    pseudonym="DEPT-D002",
                    is_active=True,
                    email_verified=True,
                ),
                User(
                    user_id="U-D007",
                    full_name="Roads Officer",
                    email="roads.desk@voice2fix.test",
                    password_hash=pw,
                    role="department",
                    department_id="D007",
                    pseudonym="DEPT-D007",
                    is_active=True,
                    email_verified=True,
                ),
                User(
                    user_id="U-D009",
                    full_name="Empty Officer",
                    email="empty.desk@voice2fix.test",
                    password_hash=pw,
                    role="department",
                    department_id="D009",
                    pseudonym="DEPT-D009",
                    is_active=True,
                    email_verified=True,
                ),
                User(
                    user_id="U-UNLINKED",
                    full_name="Unlinked Dept User",
                    email="unlinked@voice2fix.test",
                    password_hash=pw,
                    role="department",
                    department_id=None,
                    pseudonym="DEPT-NONE",
                    is_active=True,
                    email_verified=True,
                ),
                User(
                    user_id="U-ADMIN",
                    full_name="System Admin",
                    email="admin@voice2fix.test",
                    password_hash=pw,
                    role="admin",
                    pseudonym="ADM-01",
                    is_active=True,
                    email_verified=True,
                ),
                User(
                    user_id="U-SUP",
                    full_name="District Supervisor",
                    email="supervisor@voice2fix.test",
                    password_hash=pw,
                    role="supervisor",
                    pseudonym="SUP-01",
                    is_active=True,
                    email_verified=True,
                ),
            ]
        )

        # Incident for grouped D002 normal tickets
        inc_pub = Incident(
            incident_id="INC-D002-PUB",
            root_ticket_id="GRV-D002-MAIN",
            category_id="C003",
            category="Water Supply",
            subcategory="Pipeline leakage",
            department_id="D002",
            department="Water Supply Department",
            location_id="NANDED-CIDCO",
            location_label="CIDCO, Nanded",
            centroid_lat=19.152,
            centroid_lng=77.318,
            member_count=2,
            unique_reporters=2,
            status="ASSIGNED",
            restricted=False,
            priority_score=80.0,
            priority_band="HIGH",
            summary_en="Main water line leak near CIDCO tank",
            is_chronic=True,
        )
        # Incident linked to a restricted ticket with inc.restricted intentionally False
        # to verify /detail and /geo still mask it using the ticket's restricted flag!
        inc_secret = Incident(
            incident_id="INC-D002-SEC",
            root_ticket_id="GRV-D002-SEC",
            category_id="C014",
            category="Social Protection",
            subcategory="Confidential harassment",
            department_id="D002",
            department="Water Supply Department",
            location_id="SECRET-LOC",
            location_label="House 42 Secret Lane",
            centroid_lat=19.1665,
            centroid_lng=77.3115,
            member_count=1,
            unique_reporters=1,
            status="IN_REVIEW",
            restricted=False,
            priority_score=96.0,
            priority_band="CRITICAL",
            summary_en="Secret complainant Asha at House 42 phone 9876543210",
        )
        db.add_all([inc_pub, inc_secret])
        db.flush()

        # 1. Normal D002 ticket with GPS, full related docs, formula-injection summary
        db.add(
            Ticket(
                ticket_id="GRV-D002-MAIN",
                incident_id="INC-D002-PUB",
                user_id="U-CIT-1",
                citizen_pseudonym="CIT-ASHA-01",
                category_id="C003",
                category="Water Supply",
                subcategory="Pipeline leakage",
                department_id="D002",
                department="Water Supply Department",
                assignee_id="Water Supply - Duty Officer",
                status="ASSIGNED",
                urgency="HIGH",
                priority_score=80.0,
                priority_band="HIGH",
                priority_factors_json={"rationale": "Active main line leak"},
                analysis_snapshot_json={"affected_households": 120, "affected_scope": "sector"},
                description="=SUM(1,1) Burst water main pipe near CIDCO",
                description_scrubbed="=SUM(1,1) Burst water main pipe near CIDCO",
                summary_en="=CMD|' /C calc'!A0 Burst water main near CIDCO",
                language="en",
                location="CIDCO Main Road",
                broad_location_locality="CIDCO",
                broad_location_taluka="Nanded",
                location_id="NANDED-CIDCO",
                latitude=19.152,
                longitude=77.318,
                sentiment_json={"label": "FRUSTRATED", "score": -0.7},
                sla_days=2,
                sla_deadline=now + timedelta(hours=10),
                created_at=now - timedelta(hours=12),
            )
        )
        # 2. Sparse D002 ticket: missing WorkOrder/Incident/Policy/Risk, None snapshot, None sla_deadline, naive created_at
        db.add(
            Ticket(
                ticket_id="GRV-D002-SPARSE",
                incident_id=None,
                user_id="U-CIT-1",
                citizen_pseudonym="CIT-ASHA-01",
                category_id="C003",
                category="Water Supply",
                subcategory="Pipeline leakage",
                department_id="D002",
                department="Water Supply Department",
                status="OPEN",
                urgency="MEDIUM",
                priority_score=50.0,
                priority_band="MEDIUM",
                analysis_snapshot_json=None,
                description="Minor tap leak without GPS",
                description_scrubbed="Minor tap leak without GPS",
                summary_en="Minor tap leak without GPS",
                language="en",
                location="Taroda",
                broad_location_locality="Taroda",
                broad_location_taluka="Nanded",
                location_id="NANDED-TARODA",
                latitude=None,
                longitude=None,
                sla_days=2,
                sla_deadline=None,
                created_at=naive_now - timedelta(days=2),
            )
        )
        # 3. Restricted identity-hiding D002 ticket with PII everywhere
        db.add(
            Ticket(
                ticket_id="GRV-D002-SEC",
                incident_id="INC-D002-SEC",
                user_id="U-CIT-1",
                citizen_pseudonym="CIT-SECRET-99",
                category_id="C014",
                category="Social Protection",
                subcategory="Confidential harassment",
                department_id="D002",
                department="Water Supply Department",
                status="IN_REVIEW",
                urgency="CRITICAL",
                priority_score=96.0,
                priority_band="CRITICAL",
                priority_factors_json={"rationale": "Exact address House 42 Secret Lane"},
                analysis_snapshot_json={"affected_households": 1, "affected_scope": "House 42"},
                description="Asha Citizen at House 42 Secret Lane phone 9876543210",
                description_scrubbed="Asha Citizen at House 42 Secret Lane phone 9876543210",
                summary_en="Asha Citizen at House 42 Secret Lane phone 9876543210",
                language="en",
                location="House 42 Secret Lane",
                broad_location_locality="Secret Lane",
                broad_location_taluka="Nanded",
                location_id="SECRET-LOC",
                latitude=19.1665,
                longitude=77.3115,
                sensitive=True,
                identity_hiding=True,
                restricted=True,
                sentiment_json={"label": "FEAR", "score": -0.95},
                resolution_text="Called House 42 directly",
                sla_days=1,
                sla_deadline=now + timedelta(hours=3),
                created_at=now - timedelta(hours=5),
            )
        )
        # 4. Already-resolved D002 ticket whose persisted WorkOrder is RESOLVED (test status filter non-resurrection!)
        db.add(
            Ticket(
                ticket_id="GRV-D002-DONE",
                user_id="U-CIT-1",
                citizen_pseudonym="CIT-ASHA-01",
                category_id="C003",
                category="Water Supply",
                subcategory="Pipeline leakage",
                department_id="D002",
                department="Water Supply Department",
                status="ASSIGNED",  # intentionally stale vs WO RESOLVED to test covered_ticket_ids fix
                urgency="LOW",
                priority_score=30.0,
                priority_band="LOW",
                description="Completed valve repair",
                description_scrubbed="Completed valve repair",
                summary_en="Completed valve repair",
                location="Vazirabad",
                broad_location_locality="Vazirabad",
                broad_location_taluka="Nanded",
                location_id="NANDED-VAZ",
                sla_days=2,
                sla_deadline=now + timedelta(days=1),
                resolved_at=None,
                created_at=naive_now - timedelta(days=3),
            )
        )
        # 5. Ticket with RESOLVED_PENDING_CITIZEN and resolved_at=None (test _RESOLVED_TICKET_STATUSES)
        db.add(
            Ticket(
                ticket_id="GRV-D002-PENDCIT",
                user_id="U-CIT-1",
                citizen_pseudonym="CIT-ASHA-01",
                category_id="C003",
                category="Water Supply",
                subcategory="Pipeline leakage",
                department_id="D002",
                department="Water Supply Department",
                status="RESOLVED_PENDING_CITIZEN",
                urgency="LOW",
                priority_score=25.0,
                priority_band="LOW",
                description="Fixed leak pending confirm",
                description_scrubbed="Fixed leak pending confirm",
                summary_en="Fixed leak pending confirm",
                location="Degloor",
                broad_location_locality="Degloor",
                broad_location_taluka="Degloor",
                location_id="DEGLOOR-01",
                sla_days=2,
                sla_deadline=now - timedelta(hours=2),
                resolved_at=None,
                created_at=now - timedelta(days=1),
            )
        )
        # 6. Cross-department D007 ticket
        db.add(
            Ticket(
                ticket_id="GRV-D007-ROAD",
                user_id="U-CIT-1",
                citizen_pseudonym="CIT-ROAD-01",
                category_id="C001",
                category="Roads and Infrastructure",
                subcategory="Potholes / damaged roads",
                department_id="D007",
                department="Rural Roads Department",
                status="ASSIGNED",
                urgency="MEDIUM",
                priority_score=55.0,
                priority_band="MEDIUM",
                description="Bhokar culvert pothole",
                description_scrubbed="Bhokar culvert pothole",
                summary_en="Bhokar culvert pothole",
                location="Bhokar Road",
                broad_location_locality="Bhokar",
                broad_location_taluka="Bhokar",
                location_id="BHOKAR-01",
                latitude=19.216,
                longitude=77.674,
                sla_days=4,
                sla_deadline=now + timedelta(days=3),
                created_at=now - timedelta(hours=6),
            )
        )
        # 7. Unlinked ticket with department_id=None (must NOT leak to unlinked dept user!)
        db.add(
            Ticket(
                ticket_id="GRV-NONE-ORPHAN",
                user_id="U-CIT-1",
                citizen_pseudonym="CIT-ORPHAN",
                category_id="C003",
                category="Water Supply",
                subcategory="Pipeline leakage",
                department_id=None,
                department="",
                status="OPEN",
                urgency="LOW",
                priority_score=20.0,
                priority_band="LOW",
                description="Unrouted ticket",
                description_scrubbed="Unrouted ticket",
                summary_en="Unrouted ticket",
                location="Unknown",
                sla_days=2,
                sla_deadline=now + timedelta(days=2),
                created_at=now - timedelta(hours=2),
            )
        )

        # Work orders (mix of naive & aware created_at + IN_REVIEW status + restricted)
        db.add_all(
            [
                WorkOrder(
                    work_order_id="WO-D002-MAIN",
                    incident_id="INC-D002-PUB",
                    ticket_id="GRV-D002-MAIN",
                    department_id="D002",
                    department="Water Supply Department",
                    assignee_id="Water Supply - Duty Officer",
                    status="ASSIGNED",
                    notes="Initial dispatch",
                    created_at=now - timedelta(hours=11),
                ),
                WorkOrder(
                    work_order_id="WO-D002-SEC",
                    incident_id="INC-D002-SEC",
                    ticket_id="GRV-D002-SEC",
                    department_id="D002",
                    department="Water Supply Department",
                    status="IN_REVIEW",
                    before_photo_url="/api/media/file/secret_before.jpg",
                    notes="House 42 sensitive intake note",
                    created_at=naive_now - timedelta(hours=4),
                ),
                WorkOrder(
                    work_order_id="WO-D002-DONE",
                    incident_id="",
                    ticket_id="GRV-D002-DONE",
                    department_id="D002",
                    department="Water Supply Department",
                    status="RESOLVED",
                    notes="Already fixed valve",
                    created_at=naive_now - timedelta(days=3),
                ),
                WorkOrder(
                    work_order_id="WO-D007-ROAD",
                    incident_id="",
                    ticket_id="GRV-D007-ROAD",
                    department_id="D007",
                    department="Rural Roads Department",
                    status="ASSIGNED",
                    notes="Road crew pending",
                    created_at=now - timedelta(hours=5),
                ),
            ]
        )

        # Related detail docs for GRV-D002-MAIN & GRV-D002-SEC
        db.add_all(
            [
                IncidentMember(
                    incident_id="INC-D002-PUB",
                    ticket_id="GRV-D002-MAIN",
                    link_type="ROOT",
                    dup_score=1.0,
                    reporter_ref="CIT-ASHA-01",
                    is_active=True,
                ),
                TicketTimeline(
                    event_id="EVT-MAIN-1",
                    ticket_id="GRV-D002-MAIN",
                    event_type="TICKET_CREATED",
                    actor="CITIZEN",
                    reasoning="Submitted via mobile",
                ),
                TicketTimeline(
                    event_id="EVT-SEC-1",
                    ticket_id="GRV-D002-SEC",
                    event_type="CITIZEN_DISPUTED",
                    actor="CITIZEN",
                    reasoning="Secret dispute mentioning House 42 and Asha",
                ),
                PolicyDecision(
                    decision_id="POL-MAIN-1",
                    ticket_id="GRV-D002-MAIN",
                    decision="AUTO_ASSIGN",
                    rule_applied="R-02",
                    rule_text="Route water leaks to D002",
                    confidence_final=0.92,
                    retrieved_cases_json=[{"grievance_id": "HIST-001", "score": 0.88, "resolution_text": "Pipe clamped"}],
                    reasoning="High confidence pipeline leak",
                    model="policy-v1",
                ),
                PolicyDecision(
                    decision_id="POL-SEC-1",
                    ticket_id="GRV-D002-SEC",
                    decision="HUMAN_REVIEW_RESTRICTED",
                    rule_applied="R-01",
                    rule_text="Sensitive protection rule",
                    confidence_final=0.95,
                    retrieved_cases_json=[{"grievance_id": "HIST-SECRET", "summary_en": "Secret precedent House 42"}],
                    reasoning="Contains House 42 Secret Lane complainant Asha",
                    model="policy-v1",
                ),
                RiskAssessment(
                    assessment_id="RSK-MAIN-1",
                    ticket_id="GRV-D002-MAIN",
                    risk=0.65,
                    band="HIGH",
                    p_base=0.6,
                    p_smooth=0.65,
                    data_confidence=0.8,
                    sample_size_n=12,
                    low_data=False,
                    basis_text="KM survival estimate",
                    explanation="High breach risk on 2d SLA",
                    model="predictive-km-survival-v2",
                ),
                RiskAssessment(
                    assessment_id="RSK-SEC-1",
                    ticket_id="GRV-D002-SEC",
                    risk=0.9,
                    band="CRITICAL",
                    p_base=0.85,
                    p_smooth=0.9,
                    data_confidence=0.4,
                    sample_size_n=4,
                    low_data=True,
                    basis_text="Short 1d SLA",
                    explanation="Sensitive House 42 urgent case",
                    model="predictive-km-survival-v2",
                ),
                Alert(
                    alert_id="ALR-MAIN-1",
                    ticket_id="GRV-D002-MAIN",
                    alert_type="SLA_RISK",
                    level="L2",
                    state="OPEN",
                    title="SLA watch",
                    message="Watch 10h remaining",
                ),
                BottleneckReport(
                    report_id="BOT-1",
                    period="LIVE",
                    model="deterministic-stats-v1",
                    insights_json=[
                        {"department": "Water Supply Department", "title": "Water backlog"},
                        {"department": "Water Supply Department Extended", "title": "Substring should NOT match"},
                        {"department": "Rural Roads Department", "title": "Roads backlog"},
                    ],
                ),
            ]
        )

        # Save a real local attachment file for GRV-D002-MAIN and GRV-D002-SEC to test /api/media/file
        uploads_dir = tmp_path / "uploads"
        uploads_dir.mkdir(parents=True, exist_ok=True)
        (uploads_dir / "pub_main.jpg").write_bytes(_jpeg_bytes((10, 120, 220)))
        (uploads_dir / "secret_before.jpg").write_bytes(_jpeg_bytes((220, 20, 20)))
        db.add_all(
            [
                Attachment(
                    att_id="ATT-PUB-1",
                    ticket_id="GRV-D002-MAIN",
                    work_order_id="WO-D002-MAIN",
                    filename="pub_main.jpg",
                    content_type="image/jpeg",
                    size_bytes=123,
                    sha256="abc",
                    file_uri="/api/media/file/pub_main.jpg",
                    thumbnail_uri="/api/media/file/pub_main.jpg",
                    uploaded_by="U-CIT-1",
                ),
                Attachment(
                    att_id="ATT-SEC-1",
                    ticket_id="GRV-D002-SEC",
                    work_order_id="WO-D002-SEC",
                    filename="secret_before.jpg",
                    content_type="image/jpeg",
                    size_bytes=123,
                    sha256="def",
                    file_uri="/api/media/file/secret_before.jpg",
                    thumbnail_uri="/api/media/file/secret_before.jpg",
                    uploaded_by="U-CIT-1",
                ),
            ]
        )
        db.commit()
    finally:
        db.close()

    headers = {
        "d002": _hdr("U-D002", "department", "water.desk@voice2fix.test"),
        "d007": _hdr("U-D007", "department", "roads.desk@voice2fix.test"),
        "d009": _hdr("U-D009", "department", "empty.desk@voice2fix.test"),
        "unlinked": _hdr("U-UNLINKED", "department", "unlinked@voice2fix.test"),
        "admin": _hdr("U-ADMIN", "admin", "admin@voice2fix.test"),
        "supervisor": _hdr("U-SUP", "supervisor", "supervisor@voice2fix.test"),
        "citizen": _hdr("U-CIT-1", "citizen", "asha.citizen@voice2fix.test"),
    }

    app = create_app()
    with TestClient(app) as client:
        yield client, headers, mdb

    clear_events_for_tests()
    invalidate_prediction_cache()
    reset_vector_store_for_tests()
    reset_engine_for_tests()
    reset_tracing_for_tests()
    reset_llm_client_for_tests()
    get_settings.cache_clear()
    _MEM_CACHE.clear()


def test_context_directory_and_rbac(dept_env) -> None:
    client, h, _mdb = dept_env

    ctx = client.get("/api/department/context", headers=h["d002"])
    assert ctx.status_code == 200, ctx.text
    body = ctx.json()
    assert body["department"]["department_id"] == "D002"
    assert len(body["categories"]) == 2
    assert body["permissions"]["can_view_sensitive_identity"] is False
    assert body["permissions"]["can_update_department_email"] is False
    assert body["permissions"]["cross_department_access"] is False

    # Empty dept context works honestly
    ctx_empty = client.get("/api/department/context", headers=h["d009"])
    assert ctx_empty.status_code == 200
    assert ctx_empty.json()["categories"] == []
    assert ctx_empty.json()["sla_policy"]["avg_days"] is None

    # Admin context reports can_update_department_email=True
    ctx_adm = client.get("/api/department/context?department_id=D002", headers=h["admin"])
    assert ctx_adm.status_code == 200
    assert ctx_adm.json()["permissions"]["can_update_department_email"] is True

    # Non-existent dept 404 for staff
    assert client.get("/api/department/context?department_id=D999", headers=h["admin"]).status_code == 404

    # Cross-dept & unlinked 403
    assert client.get("/api/department/context?department_id=D007", headers=h["d002"]).status_code == 403
    assert client.get("/api/department/context", headers=h["unlinked"]).status_code == 403
    assert client.get("/api/department/context", headers=h["citizen"]).status_code == 403

    # Directory listing works for department role with unmasked dept emails
    dir_res = client.get("/api/directory/departments", headers=h["d002"])
    assert dir_res.status_code == 200, dir_res.text
    d002_row = next(d for d in dir_res.json()["departments"] if d["department_id"] == "D002")
    assert d002_row["contact_email"] == "water.desk@voice2fix.test"

    # Department email update is admin-only per assets.py (department role receives 403)
    upd_dept = client.put(
        "/api/directory/departments/D002/email",
        headers=h["d002"],
        json={"email": "new.water@voice2fix.test"},
    )
    assert upd_dept.status_code == 403


def test_dashboard_kpis_empty_dept_and_isolation(dept_env) -> None:
    client, h, _mdb = dept_env

    dash = client.get("/api/department/dashboard?days=30", headers=h["d002"])
    assert dash.status_code == 200, dash.text
    data = dash.json()
    assert data["department_id"] == "D002"
    kpis = data["kpis"]
    assert kpis["total"] == 5
    # GRV-D002-PENDCIT has status RESOLVED_PENDING_CITIZEN and resolved_at=None
    assert kpis["resolved"] >= 1
    assert kpis["sensitive"] == 1
    assert kpis["workorders_total"] == 3
    # WO-D002-MAIN (ASSIGNED) + WO-D002-SEC (IN_REVIEW) must both be counted as pending
    assert kpis["workorders_pending"] == 2
    assert kpis["workorders_completed"] == 1
    assert data["ai_insights"]["open_alerts"] == 1

    # Bottleneck report must NOT leak substring-matching or other department insights
    bot = data["ai_insights"]["bottleneck_report"]
    assert bot is not None
    titles = [i["title"] for i in bot["insights"]]
    assert titles == ["Water backlog"]

    # Empty department returns clean zeros, never 500
    dash_empty = client.get("/api/department/dashboard?days=7", headers=h["d009"])
    assert dash_empty.status_code == 200, dash_empty.text
    ek = dash_empty.json()["kpis"]
    assert ek["total"] == 0
    assert ek["avg_resolution_hours"] is None
    assert ek["sla_on_time_pct"] == 0.0
    assert ek["workorders_total"] == 0

    # Cross-dept & unlinked 403
    assert client.get("/api/department/dashboard?department_id=D007", headers=h["d002"]).status_code == 403
    assert client.get("/api/department/dashboard", headers=h["unlinked"]).status_code == 403


def test_grievance_detail_masking_and_edge_cases(dept_env) -> None:
    client, h, _mdb = dept_env

    # Full populated normal ticket
    det_main = client.get("/api/department/grievances/GRV-D002-MAIN/detail", headers=h["d002"])
    assert det_main.status_code == 200, det_main.text
    dm = det_main.json()
    assert dm["ticket"]["ticket_id"] == "GRV-D002-MAIN"
    assert dm["workorder"]["workorder_id"] == "WO-D002-MAIN"
    assert dm["incident_cluster"]["incident_id"] == "INC-D002-PUB"
    assert dm["policy_decision"]["decision"] == "AUTO_ASSIGN"
    assert dm["risk_assessment"]["band"] == "HIGH"
    assert len(dm["rag_precedents"]) == 1
    assert len(dm["attachments"]) == 1

    # Sparse ticket missing WorkOrder/Incident/Policy/Risk, None snapshot & sla_deadline
    det_sparse = client.get("/api/department/grievances/GRV-D002-SPARSE/detail", headers=h["d002"])
    assert det_sparse.status_code == 200, det_sparse.text
    ds = det_sparse.json()
    assert ds["workorder"] is None
    assert ds["incident_cluster"] is None
    assert ds["policy_decision"] is None
    assert ds["risk_assessment"] is None
    assert ds["ticket"]["sla_deadline"] is None

    # Restricted identity-hiding ticket must NOT leak raw text, phone, House 42, lat/lng, photos, or precedents
    det_sec = client.get("/api/department/grievances/GRV-D002-SEC/detail", headers=h["d002"])
    assert det_sec.status_code == 200, det_sec.text
    sec_text = det_sec.text
    for forbidden in ("House 42", "9876543210", "Asha Citizen", "CIT-SECRET-99", "secret_before.jpg", "HIST-SECRET"):
        assert forbidden not in sec_text, f"Restricted PII leaked in detail response: {forbidden}"
    sec_body = det_sec.json()
    assert sec_body["ticket"]["location"] == "Protected Area"
    assert sec_body["ticket"]["latitude"] is None and sec_body["ticket"]["longitude"] is None
    assert sec_body["ticket"]["citizen_pseudonym"] == "ANON-PROTECTED"
    assert sec_body["ticket"]["description_scrubbed"] is None
    assert sec_body["ticket"]["resolution_text"] is None
    assert sec_body["incident_cluster"]["summary_en"] == "[Confidential Incident Cluster]"
    assert sec_body["incident_cluster"]["location_label"] == "Protected Area"
    assert sec_body["rag_precedents"] == []
    assert sec_body["attachments"] == []
    assert sec_body["workorder"]["before_photo_url"] is None
    assert sec_body["workorder"]["attachments"] == []

    # Cross-dept, unlinked (even on ticket with department_id=None!), and 404
    assert client.get("/api/department/grievances/GRV-D007-ROAD/detail", headers=h["d002"]).status_code == 403
    assert client.get("/api/department/grievances/GRV-NONE-ORPHAN/detail", headers=h["unlinked"]).status_code == 403
    assert client.get("/api/department/grievances/GRV-NOPE/detail", headers=h["d002"]).status_code == 404


def test_geo_csv_and_predictions(dept_env) -> None:
    client, h, _mdb = dept_env

    # Geo: only real non-restricted GPS markers, honest missing_gps_count, IN_REVIEW counted
    geo = client.get("/api/department/geo?days=30", headers=h["d002"])
    assert geo.status_code == 200, geo.text
    gb = geo.json()
    assert [m["ticket_id"] for m in gb["markers"]] == ["GRV-D002-MAIN"]
    assert gb["missing_gps_count"] == 4
    assert gb["work_orders_summary"]["pending_accept"] == 2
    assert gb["work_orders_summary"]["resolved"] == 1
    sec_inc = next(i for i in gb["grouped_incidents"] if i["incident_id"] == "INC-D002-SEC")
    assert sec_inc["location_label"] == "Protected Area"
    assert sec_inc["latitude"] is None and sec_inc["longitude"] is None

    # Empty dept geo
    geo_empty = client.get("/api/department/geo?days=30", headers=h["d009"])
    assert geo_empty.status_code == 200
    assert geo_empty.json()["markers"] == []
    assert geo_empty.json()["missing_gps_count"] == 0
    assert geo_empty.json()["work_orders_summary"]["total"] == 0
    assert client.get("/api/department/geo?department_id=D007", headers=h["d002"]).status_code == 403

    # CSV export: formula neutralization, restricted masking, zero cross-dept rows
    csv_res = client.get("/api/department/export.csv?days=30", headers=h["d002"])
    assert csv_res.status_code == 200
    raw_csv = csv_res.content.decode("utf-8-sig")
    assert "'=CMD|' /C calc'!A0 Burst water main near CIDCO" in raw_csv
    assert "House 42" not in raw_csv
    assert "GRV-D007-ROAD" not in raw_csv
    assert "9876543210" not in raw_csv

    # Empty dept CSV has header only
    csv_empty = client.get("/api/department/export.csv?days=30", headers=h["d009"])
    assert csv_empty.status_code == 200
    rows = list(csv.reader(io.StringIO(csv_empty.content.decode("utf-8-sig"))))
    assert len(rows) == 1
    assert rows[0][0] == "ticket_id"
    assert client.get("/api/department/export.csv?department_id=D007", headers=h["d002"]).status_code == 403

    # Predictions: department scoped, restricted location masked, empty dept safe
    pred = client.get("/api/department/predictions?window=30", headers=h["d002"])
    assert pred.status_code == 200, pred.text
    pb = pred.json()
    assert pb["department_id"] == "D002"
    forecast_ids = {f["ticket_id"] for f in pb["ticket_forecasts"]}
    assert "GRV-D007-ROAD" not in forecast_ids
    sec_fc = next(f for f in pb["ticket_forecasts"] if f["ticket_id"] == "GRV-D002-SEC")
    assert sec_fc["location"] == "Protected Area"

    pred_empty = client.get("/api/department/predictions?window=7", headers=h["d009"])
    assert pred_empty.status_code == 200
    assert pred_empty.json()["ticket_forecasts"] == []
    assert client.get("/api/department/predictions?department_id=D007", headers=h["d002"]).status_code == 403


def test_workorders_isolation_lifecycle_and_media(dept_env) -> None:
    client, h, _mdb = dept_env

    # Unlinked department account MUST get 403 (never leak all depts!)
    assert client.get("/api/workorders", headers=h["unlinked"]).status_code == 403
    assert client.get("/api/workorders?department_id=D007", headers=h["d002"]).status_code == 403

    # Listing D002 works with mixed naive/aware created_at and masks restricted WO
    lst = client.get("/api/workorders", headers=h["d002"])
    assert lst.status_code == 200, lst.text
    wos = lst.json()["workorders"]
    assert all(w["department_id"] == "D002" for w in wos)
    sec_wo = next(w for w in wos if w["workorder_id"] == "WO-D002-SEC")
    assert sec_wo["before_photo_url"] is None
    assert sec_wo["attachments"] == []
    assert "House 42" not in (sec_wo["resolution_note"] or "")
    assert "House 42" not in (sec_wo["dispute_reason"] or "")

    # ?status=ASSIGNED must NOT resurrect GRV-D002-DONE (its persisted WO is RESOLVED)
    assigned_only = client.get("/api/workorders?status=ASSIGNED", headers=h["d002"])
    assert assigned_only.status_code == 200
    assigned_tids = {w["ticket_id"] for w in assigned_only.json()["workorders"]}
    assert "GRV-D002-MAIN" in assigned_tids
    assert "GRV-D002-DONE" not in assigned_tids

    # Empty department workorders
    empty_lst = client.get("/api/workorders", headers=h["d009"])
    assert empty_lst.status_code == 200
    assert empty_lst.json() == {"workorders": [], "total": 0}

    # Cross-dept actions blocked (403)
    assert client.post("/api/workorders/WO-D007-ROAD/accept", headers=h["d002"]).status_code == 403
    assert client.patch("/api/workorders/WO-D007-ROAD/status", headers=h["d002"], json={"status": "ACCEPTED"}).status_code == 403
    assert client.post("/api/workorders/WO-D007-ROAD/resolve", headers=h["d002"], json={"notes": "nope"}).status_code == 403

    # Full status sync on WO-D002-MAIN with multipart after_photo
    acc = client.post("/api/workorders/WO-D002-MAIN/accept", headers=h["d002"])
    assert acc.status_code == 200, acc.text
    assert acc.json()["status"] == "ACCEPTED"

    prog = client.patch("/api/workorders/WO-D002-MAIN/status", headers=h["d002"], json={"status": "IN_PROGRESS"})
    assert prog.status_code == 200, prog.text
    assert prog.json()["status"] == "IN_PROGRESS"
    assert prog.json()["ticket_status"] == "IN_PROGRESS"

    res_photo = client.post(
        "/api/workorders/WO-D002-MAIN/resolve",
        headers=h["d002"],
        files={"after_photo": ("repair.jpg", _jpeg_bytes(), "image/jpeg")},
        data={"resolution_note": "Pipe clamped and pressure tested"},
    )
    assert res_photo.status_code == 200, res_photo.text
    rb = res_photo.json()
    assert rb["status"] == "RESOLVED"
    assert rb["ticket_status"] == "RESOLVED_PENDING_CITIZEN"
    assert rb["resolved_at"] is not None
    assert rb["after_photo_url"].startswith("/api/media/file/")
    assert rb["ai_photo_check"] is not None

    # Double resolve is idempotent (200)
    res_again = client.post("/api/workorders/WO-D002-MAIN/resolve", headers=h["d002"], json={"notes": "dup"})
    assert res_again.status_code == 200

    # Media auth: owning dept can view pub_main.jpg & uploaded after_photo; other dept & restricted blocked (403)
    assert client.get("/api/media/file/pub_main.jpg", headers=h["d002"]).status_code == 200
    assert client.get(rb["after_photo_url"], headers=h["d002"]).status_code == 200
    assert client.get("/api/media/file/pub_main.jpg", headers=h["d007"]).status_code == 403
    assert client.get("/api/media/file/secret_before.jpg", headers=h["d002"]).status_code == 403

    # Materialize missing WO from routed ticket_id + resolve via multipart WITHOUT photo (frontend contract!)
    mat_acc = client.post("/api/workorders/GRV-D002-SPARSE/accept", headers=h["d002"])
    assert mat_acc.status_code == 200, mat_acc.text
    mat_wo_id = mat_acc.json()["workorder_id"]
    mat_res = client.post(
        f"/api/workorders/{mat_wo_id}/resolve",
        headers=h["d002"],
        data={"resolution_note": "Fixed without photo", "status": "RESOLVED"},
    )
    assert mat_res.status_code == 200, mat_res.text
    assert mat_res.json()["ticket_status"] == "RESOLVED_PENDING_CITIZEN"

    # JSON resolve with literal `null` body must not 500
    db = get_session_factory()()
    try:
        db.add(
            Ticket(
                ticket_id="GRV-D002-JSON",
                user_id="U-CIT-1",
                citizen_pseudonym="CIT-ASHA-01",
                category_id="C003",
                category="Water Supply",
                subcategory="Pipeline leakage",
                department_id="D002",
                department="Water Supply Department",
                status="ASSIGNED",
                description="Small leak",
                summary_en="Small leak",
            )
        )
        db.commit()
    finally:
        db.close()

    null_res = client.post(
        "/api/workorders/GRV-D002-JSON/resolve",
        headers={**h["d002"], "Content-Type": "application/json"},
        content="null",
    )
    assert null_res.status_code == 200, null_res.text
    assert null_res.json()["ticket_status"] == "RESOLVED_PENDING_CITIZEN"


def test_tasks_escalations_followups_and_orphan_free_resolve(dept_env) -> None:
    client, h, mdb = dept_env

    # Create a new open ticket for task workflow + orphan-free resolve check
    db = get_session_factory()()
    try:
        db.add(
            Ticket(
                ticket_id="GRV-D002-TASK",
                user_id="U-CIT-1",
                citizen_pseudonym="CIT-ASHA-01",
                category_id="C003",
                category="Water Supply",
                subcategory="Pipeline leakage",
                department_id="D002",
                department="Water Supply Department",
                status="ASSIGNED",
                description="Burst water pipe damaging the road",
                description_scrubbed="Burst water pipe damaging the road",
                summary_en="Burst water pipe damaging the road",
            )
        )
        db.commit()
        before_atts = db.query(Attachment).filter(Attachment.ticket_id == "GRV-D002-TASK").count()
    finally:
        db.close()

    # Suggestions & create tasks as owning department
    sugg = client.get("/api/grievances/GRV-D002-TASK/tasks/suggestions", headers=h["d002"])
    assert sugg.status_code == 200, sugg.text
    created = client.post(
        "/api/grievances/GRV-D002-TASK/tasks",
        headers=h["d002"],
        json={
            "tasks": [
                {"key": "pipe", "category_id": "C003", "department_id": "D002", "title": "Repair water pipe"},
                {"key": "road", "category_id": "C001", "department_id": "D007", "title": "Patch road", "depends_on": ["pipe"]},
            ]
        },
    )
    assert created.status_code == 201, created.text
    tasks_list = created.json()["tasks"]
    pipe_task = next(t for t in tasks_list if t["department_id"] == "D002")
    road_task = next(t for t in tasks_list if t["department_id"] == "D007")

    # /tasks/mine scoped strictly per department
    d2_mine = client.get("/api/tasks/mine", headers=h["d002"])
    assert d2_mine.status_code == 200
    assert [t["task_id"] for t in d2_mine.json()["tasks"]] == [pipe_task["task_id"]]
    assert client.get("/api/tasks/mine", headers=h["d009"]).json()["tasks"] == []

    # Resolving with photo while tasks are incomplete MUST return 409 AND NOT leave orphan Attachment rows!
    blocked_res = client.post(
        "/api/workorders/GRV-D002-TASK/resolve",
        headers=h["d002"],
        files={"after_photo": ("premature.jpg", _jpeg_bytes(), "image/jpeg")},
        data={"resolution_note": "Trying early close"},
    )
    assert blocked_res.status_code == 409, blocked_res.text
    db = get_session_factory()()
    try:
        assert db.query(Attachment).filter(Attachment.ticket_id == "GRV-D002-TASK").count() == before_atts
    finally:
        db.close()

    # D007 cannot touch D002's task; D002 completes pipe; D007 transfers/completes road
    assert client.post(
        f"/api/tasks/{pipe_task['task_id']}/status",
        headers=h["d007"],
        json={"status": "COMPLETED"},
    ).status_code == 403
    assert client.post(
        f"/api/tasks/{pipe_task['task_id']}/status",
        headers=h["d002"],
        json={"status": "COMPLETED"},
    ).status_code == 200
    # the road task stays blocked until the department's pipe work is verified
    assert client.post(
        f"/api/tasks/{pipe_task['task_id']}/verify", headers=h["admin"], json={"approve": True, "note": "Checked"}
    ).status_code == 200
    assert client.post(
        f"/api/tasks/{road_task['task_id']}/status",
        headers=h["d007"],
        json={"status": "COMPLETED"},
    ).status_code == 200

    # Escalations endpoints
    esc_ok = client.get("/api/grievances/GRV-D002-MAIN/escalations", headers=h["d002"])
    assert esc_ok.status_code == 200, esc_ok.text
    assert client.get("/api/grievances/GRV-D007-ROAD/escalations", headers=h["d002"]).status_code == 403
    hi_q = client.get("/api/escalations/human-intervention", headers=h["d002"])
    assert hi_q.status_code == 200
    assert all(i["ticket_id"].startswith("GRV-D002") for i in hi_q.json()["items"])

    # HumanFollowupSection connectivity routes
    db = get_session_factory()()
    try:
        fup = reliability.schedule_followup(
            db,
            citizen_id="U-CIT-1",
            question_id="q-dept-e2e-1",
            question_text="Please confirm if water pressure is restored.",
            question_type="resolution_feedback",
            source="mobile",
            ticket_id="GRV-D002-MAIN",
            urgency="HIGH",
            mongo_db=mdb,
        )
        esc_created = reliability.create_escalation_for_followup(
            db,
            followup_id=fup["followup_id"],
            actor_id="SYSTEM",
            mongo_db=mdb,
        )
        esc_id = esc_created["escalation"]["escalation_id"]
    finally:
        db.close()

    fup_res = client.get("/api/dept/followups", headers=h["d002"])
    assert fup_res.status_code == 200, fup_res.text
    assert fup_res.json()["department_id"] == "D002"
    assert fup_res.json()["total_escalations"] == 1
    assert fup_res.json()["escalations"][0]["escalation_id"] == esc_id
    # Empty dept followups & cross-dept 403
    assert client.get("/api/dept/followups", headers=h["d009"]).json()["total_escalations"] == 0
    assert client.get("/api/dept/followups?department_id=D002", headers=h["d007"]).status_code == 403
    assert client.post(
        f"/api/admin/connectivity/escalations/{esc_id}/resolve",
        headers=h["d007"],
        json={"notes": "cross dept", "outcome": "CONTACTED"},
    ).status_code == 403
    # Owning dept saves follow-up outcome (matches HumanFollowupSection payload without `status`)
    resolve_esc = client.post(
        f"/api/admin/connectivity/escalations/{esc_id}/resolve",
        headers=h["d002"],
        json={"notes": "Called citizen; pressure verified", "outcome": "CONTACTED"},
    )
    assert resolve_esc.status_code == 200, resolve_esc.text
    assert resolve_esc.json()["status"] == "RESOLVED"


def test_accept_new_ticket_sharing_incident_with_resolved_workorder(dept_env) -> None:
    """Regression: accepting a fresh ASSIGNED ticket linked to an incident whose prior WO is RESOLVED must succeed."""
    client, h, _mdb = dept_env
    now = datetime.now(timezone.utc)
    db = get_session_factory()()
    try:
        inc_id = "INC-SHARED-RES-01"
        old_tid = "GRV-OLD-RES-01"
        new_tid = "GRV-NEW-ASG-01"
        old_wo_id = "WO-OLD-RES-01"
        db.add(
            Incident(
                incident_id=inc_id,
                category_id="C002",
                category="Water Supply",
                department_id="D002",
                root_ticket_id=old_tid,
                work_order_id=old_wo_id,
                status="ASSIGNED",
                location_label="Vishnupuri, Nanded",
                summary_en="Irregular water supply",
                member_count=2,
                unique_reporters=1,
            )
        )
        db.add(
            Ticket(
                ticket_id=old_tid,
                user_id="U-CIT-1",
                incident_id=inc_id,
                category_id="C002",
                category="Water Supply",
                subcategory="Irregular water supply",
                department_id="D002",
                department="Water Supply Department",
                status="RESOLVED_PENDING_CITIZEN",
                priority_score=50,
                priority_band="MEDIUM",
                location="Vishnupuri, Nanded",
                summary_en="Prior resolved report",
                sla_days=5,
                created_at=now - timedelta(days=1),
                resolved_at=now - timedelta(hours=4),
            )
        )
        db.add(
            WorkOrder(
                work_order_id=old_wo_id,
                incident_id=inc_id,
                ticket_id=old_tid,
                department_id="D002",
                department="Water Supply Department",
                status="RESOLVED",
                notes="Completed yesterday",
                created_at=now - timedelta(days=1),
            )
        )
        db.add(
            Ticket(
                ticket_id=new_tid,
                user_id="U-CIT-1",
                incident_id=inc_id,
                category_id="C002",
                category="Water Supply",
                subcategory="Irregular water supply",
                department_id="D002",
                department="Water Supply Department",
                status="ASSIGNED",
                priority_score=56,
                priority_band="MEDIUM",
                location="Vishnupuri, Nanded",
                summary_en="Follow-up report next day",
                sla_days=5,
                created_at=now,
            )
        )
        db.commit()
    finally:
        db.close()

    # Accepting the new ticket must create a fresh work order instead of hitting WO-OLD-RES-01 backwards 409.
    res = client.patch(
        f"/api/workorders/{new_tid}/status",
        headers=h["d002"],
        json={"status": "ACCEPTED", "reason": "Accepted by department officer"},
    )
    assert res.status_code == 200, res.text
    body = res.json()["workorder"]
    assert body["ticket_id"] == new_tid
    assert body["workorder_id"] != old_wo_id
    assert body["status"] == "ACCEPTED"

    # Re-accepting is idempotent (no 409 or error).
    res_dup = client.patch(
        f"/api/workorders/{body['workorder_id']}/status",
        headers=h["d002"],
        json={"status": "ACCEPTED", "reason": "Accepted again"},
    )
    assert res_dup.status_code == 200, res_dup.text

    # The earlier resolved work order remains untouched as RESOLVED.
    db = get_session_factory()()
    try:
        old_wo = db.get(WorkOrder, old_wo_id)
        assert old_wo is not None and old_wo.status == "RESOLVED"
    finally:
        db.close()
