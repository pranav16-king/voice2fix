"""Department Command Centre Portal API Tests (RBAC isolation, masking, CSV safety, dynamic data)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import get_session_factory, init_db, reset_engine_for_tests
import mongomock
from app.core.mongo import set_mongo_database_for_tests
from app.core.llm import reset_llm_client_for_tests
from app.core.security import hash_password
from app.core.tracing import reset_tracing_for_tests
from app.core.translate import _MEM_CACHE
from app.db.models import CategoryMaster, Department, Incident, Ticket, User, WorkOrder
from app.main import create_app
from app.services.events import clear_events_for_tests
from app.services.vector import reset_vector_store_for_tests
from seed.run import run_seed


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    db_file = tmp_path / "dept_portal.db"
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
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-for-dept-portal-suite-32bytes")

    _MEM_CACHE.clear()
    clear_events_for_tests()
    get_settings.cache_clear()
    reset_engine_for_tests()
    set_mongo_database_for_tests(mongomock.MongoClient()["test_department_portal"])
    reset_vector_store_for_tests()
    reset_tracing_for_tests()
    reset_llm_client_for_tests()
    init_db()
    run_seed(skip_vectors=True, include_test_fixtures=True)

    # Seed two distinct department officers + realistic tickets (normal, restricted, formula-injection test, GPS vs missing GPS)
    db = get_session_factory()()
    try:
        citizen = db.query(User).filter(User.role == "citizen").first()
        assert citizen is not None
        d002 = db.get(Department, "D002")
        d007 = db.get(Department, "D007")
        assert d002 is not None and d007 is not None

        for dept, uid, name in (
            (d002, "USR-DEPT-D002-T", "Water Dept Officer"),
            (d007, "USR-DEPT-D007-T", "Rural Dept Officer"),
        ):
            existing = db.query(User).filter(User.email == dept.contact_email).first()
            if existing is None:
                db.add(
                    User(
                        user_id=uid,
                        full_name=name,
                        email=dept.contact_email,
                        password_hash=hash_password("Dept@1234"),
                        role="department",
                        department_id=dept.department_id,
                        pseudonym=f"DEPT-{dept.department_id}-T",
                        preferred_language="en",
                        is_active=True,
                        email_verified=True,
                    )
                )

        cat_d002 = db.query(CategoryMaster).filter(CategoryMaster.responsible_department_id == "D002").first()
        cat_d007 = db.query(CategoryMaster).filter(CategoryMaster.responsible_department_id == "D007").first()
        assert cat_d002 is not None and cat_d007 is not None
        now = datetime.now(timezone.utc)

        inc = Incident(
            incident_id="INC-DEPT-TEST-01",
            category_id=cat_d002.category_id,
            category=cat_d002.category,
            subcategory=cat_d002.subcategory,
            department_id="D002",
            department=d002.department_name,
            location_label="CIDCO, Nanded",
            member_count=2,
            unique_reporters=2,
            status="IN_PROGRESS",
            priority_score=78.0,
            priority_band="HIGH",
            summary_en="Grouped pipeline outage",
        )
        db.add(inc)
        db.flush()

        # Normal D002 ticket with formula prefix summary + missing GPS
        db.add(
            Ticket(
                ticket_id="GRV-D002-NORMAL",
                incident_id=inc.incident_id,
                user_id=citizen.user_id,
                citizen_pseudonym="CIT-TEST-01",
                category_id=cat_d002.category_id,
                category=cat_d002.category,
                subcategory=cat_d002.subcategory,
                department_id="D002",
                department=d002.department_name,
                status="IN_PROGRESS",
                urgency="HIGH",
                priority_score=78.0,
                priority_band="HIGH",
                description="=CMD|' /C calc'!A0 pipeline leak",
                description_scrubbed="=CMD|' /C calc'!A0 pipeline leak",
                summary_en="=SUM(1,1) Burst pipe near main tank",
                language="en",
                location="CIDCO Main Road",
                broad_location_locality="CIDCO",
                broad_location_taluka="Nanded",
                location_id="NANDED-CIDCO",
                latitude=None,
                longitude=None,
                sla_days=3,
                sla_deadline=now + timedelta(hours=12),
            )
        )
        # Restricted D002 ticket with coordinates that MUST be hidden from department caller
        db.add(
            Ticket(
                ticket_id="GRV-D002-SECRET",
                user_id=citizen.user_id,
                citizen_pseudonym="CIT-REAL-SECRET",
                category_id=cat_d002.category_id,
                category=cat_d002.category,
                subcategory=cat_d002.subcategory,
                department_id="D002",
                department=d002.department_name,
                status="ASSIGNED",
                urgency="CRITICAL",
                priority_score=95.0,
                priority_band="CRITICAL",
                description="Confidential complaint exact house 42",
                description_scrubbed="Confidential complaint exact house 42",
                summary_en="Confidential complaint exact house 42",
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
                sla_days=1,
                sla_deadline=now + timedelta(hours=4),
            )
        )
        # Separate D007 ticket with verified GPS
        db.add(
            Ticket(
                ticket_id="GRV-D007-RURAL",
                user_id=citizen.user_id,
                citizen_pseudonym="CIT-RURAL-01",
                category_id=cat_d007.category_id,
                category=cat_d007.category,
                subcategory=cat_d007.subcategory,
                department_id="D007",
                department=d007.department_name,
                status="ASSIGNED",
                urgency="MEDIUM",
                priority_score=52.0,
                priority_band="MEDIUM",
                description="Rural road culvert blocked",
                description_scrubbed="Rural road culvert blocked",
                summary_en="Rural road culvert blocked",
                language="en",
                location="Bhokar Gram Panchayat",
                broad_location_locality="Bhokar",
                broad_location_taluka="Bhokar",
                location_id="BHOKAR-GP",
                latitude=19.216,
                longitude=77.674,
                sla_days=5,
                sla_deadline=now + timedelta(days=3),
            )
        )
        db.flush()
        db.add(
            WorkOrder(
                work_order_id="WO-D002-01",
                incident_id=inc.incident_id,
                ticket_id="GRV-D002-NORMAL",
                department_id="D002",
                department=d002.department_name,
                status="IN_PROGRESS",
                notes="Crew assigned",
            )
        )
        db.commit()
    finally:
        db.close()

    app = create_app()
    with TestClient(app) as tc:
        yield tc

    clear_events_for_tests()
    reset_vector_store_for_tests()
    reset_engine_for_tests()
    reset_tracing_for_tests()
    reset_llm_client_for_tests()
    get_settings.cache_clear()
    _MEM_CACHE.clear()


def _login(client: TestClient, dept_id: str) -> dict[str, str]:
    db = get_session_factory()()
    try:
        dept = db.get(Department, dept_id)
        assert dept is not None
        email = dept.contact_email
    finally:
        db.close()
    res = client.post(
        "/api/auth/login",
        json={"email": email, "password": "Dept@1234", "role_portal": "department"},
    )
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_department_isolation_and_context(client: TestClient) -> None:
    hdr_d002 = _login(client, "D002")
    hdr_d007 = _login(client, "D007")

    ctx_d002 = client.get("/api/department/context", headers=hdr_d002)
    assert ctx_d002.status_code == 200
    body = ctx_d002.json()
    assert body["department"]["department_id"] == "D002"
    assert len(body["categories"]) >= 1
    assert body["permissions"]["can_view_sensitive_identity"] is False

    # Cross-department query must be forbidden (403)
    assert client.get("/api/department/context?department_id=D007", headers=hdr_d002).status_code == 403
    assert client.get("/api/department/dashboard?department_id=D007", headers=hdr_d002).status_code == 403
    assert client.get("/api/department/geo?department_id=D007", headers=hdr_d002).status_code == 403
    assert client.get("/api/department/export.csv?department_id=D007", headers=hdr_d002).status_code == 403
    assert client.get("/api/department/grievances/GRV-D007-RURAL/detail", headers=hdr_d002).status_code == 403

    # D007 sees only its own data
    dash_d007 = client.get("/api/department/dashboard?days=30", headers=hdr_d007)
    assert dash_d007.status_code == 200
    assert dash_d007.json()["department_id"] == "D007"
    assert dash_d007.json()["kpis"]["total"] == 1


def test_masking_honest_gps_and_csv_safety(client: TestClient) -> None:
    hdr_d002 = _login(client, "D002")
    hdr_d007 = _login(client, "D007")

    # Detail masking for identity-hidden restricted ticket
    detail = client.get("/api/department/grievances/GRV-D002-SECRET/detail", headers=hdr_d002)
    assert detail.status_code == 200
    t = detail.json()["ticket"]
    assert t["location"] == "Protected Area"
    assert t["latitude"] is None and t["longitude"] is None
    assert t["citizen_pseudonym"] == "ANON-PROTECTED"
    assert t["description_scrubbed"] is None
    assert "House 42" not in t["summary_en"]

    # Geo hides restricted GPS and reports honest missing_gps_count
    geo_d002 = client.get("/api/department/geo?days=30", headers=hdr_d002)
    assert geo_d002.status_code == 200
    assert geo_d002.json()["markers"] == []
    assert geo_d002.json()["missing_gps_count"] == 2

    # D007 gets its real GPS coordinate marker
    geo_d007 = client.get("/api/department/geo?days=30", headers=hdr_d007)
    assert geo_d007.status_code == 200
    assert len(geo_d007.json()["markers"]) == 1
    assert geo_d007.json()["markers"][0]["ticket_id"] == "GRV-D007-RURAL"

    # CSV export neutralizes formula injection and masks restricted fields
    csv_res = client.get("/api/department/export.csv?days=30", headers=hdr_d002)
    assert csv_res.status_code == 200
    text = csv_res.content.decode("utf-8-sig")
    assert "'=SUM(1,1) Burst pipe near main tank" in text
    assert "Protected Area" in text
    assert "House 42" not in text
    assert "CIT-REAL-SECRET" not in text
