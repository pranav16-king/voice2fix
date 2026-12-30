"""Security & Authentication Pytest Suite for Voice2Fix Backend."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import get_session_factory, init_db, reset_engine_for_tests
import mongomock
from app.core.mongo import set_mongo_database_for_tests
from app.core.tracing import reset_tracing_for_tests
from app.core.translate import _MEM_CACHE
from app.core.llm import reset_llm_client_for_tests
from app.db.models import PasswordResetToken, User
from app.main import create_app
from app.services.events import clear_events_for_tests
from app.services.vector import reset_vector_store_for_tests
from seed.run import run_seed


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    db_file = tmp_path / "auth_sec.db"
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
    monkeypatch.setenv("brevo_sende_email", "sender@voice2fix.test")
    monkeypatch.setenv("brevo_api_key", "test-brevo-key")
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-for-auth-security-suite-32bytes")

    _MEM_CACHE.clear()
    clear_events_for_tests()
    get_settings.cache_clear()
    reset_engine_for_tests()
    set_mongo_database_for_tests(mongomock.MongoClient()["test_auth_security"])
    reset_vector_store_for_tests()
    reset_tracing_for_tests()
    reset_llm_client_for_tests()
    init_db()
    run_seed(skip_vectors=True, include_test_fixtures=True)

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


def test_registration_validation_and_role_portal_login(client: TestClient) -> None:
    # Missing mandatory mobile_number or invalid email rejected (422)
    r1 = client.post(
        "/api/auth/register",
        json={"full_name": "A", "email": "bad-email", "password": "Password@1", "mobile_number": "9876543219"},
    )
    assert r1.status_code == 422

    r2 = client.post(
        "/api/auth/register",
        json={"full_name": "Meera Joshi", "email": "meera@example.com", "password": "123", "mobile_number": "9876543219"},
    )
    assert r2.status_code == 422

    r3 = client.post(
        "/api/auth/register",
        json={"full_name": "Meera Joshi", "email": "meera@example.com", "password": "Password@123", "mobile_number": "999"},
    )
    assert r3.status_code == 422

    # Valid registration succeeds
    ok = client.post(
        "/api/auth/register",
        json={
            "full_name": "Meera Joshi",
            "email": "meera@example.com",
            "password": "Password@123",
            "mobile_number": "+91 9876543219",
            "preferred_language": "mr",
        },
    )
    assert ok.status_code == 201
    assert ok.json()["user"]["role"] == "citizen"

    # Citizen blocked from logging into command_centre or department portal
    wrong_portal = client.post(
        "/api/auth/login",
        json={"email": "meera@example.com", "password": "Password@123", "role_portal": "command_centre"},
    )
    assert wrong_portal.status_code == 403

    # Department user blocked from command_centre portal
    dept_wrong = client.post(
        "/api/auth/login",
        json={"email": "pwd@example.invalid", "password": "Dept@1234", "role_portal": "command_centre"},
    )
    assert dept_wrong.status_code == 403

    # Department login matching department portal succeeds
    dept_ok = client.post(
        "/api/auth/login",
        json={
            "email": "pwd@example.invalid",
            "password": "Dept@1234",
            "role_portal": "department",
            "department_id": "D001",
        },
    )
    assert dept_ok.status_code == 200
    assert dept_ok.json()["user"]["department_id"] == "D001"

    # Officer login on command_centre portal succeeds
    off_ok = client.post(
        "/api/auth/login",
        json={"email": "officer@voice2fix.gov", "password": "Officer@1234", "role_portal": "command_centre"},
    )
    assert off_ok.status_code == 200
    assert off_ok.json()["user"]["role"] == "officer"


@respx.mock
def test_change_email_and_brevo_password_reset_flow(client: TestClient) -> None:
    import re
    from app.core.security import hash_reset_credential

    sent_emails: list[dict] = []

    def _capture_brevo(request: httpx.Request) -> httpx.Response:
        import json

        sent_emails.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(201, json={"messageId": "<brevo-sec-01@brevo.test>"})

    respx.post("https://api.brevo.com/v3/smtp/email").mock(side_effect=_capture_brevo)

    login = client.post("/api/auth/login", json={"email": "priya@example.com", "password": "Citizen@1234"})
    assert login.status_code == 200
    old_token = login.json()["access_token"]
    hdrs = {"Authorization": f"Bearer {old_token}"}

    # Wrong current password rejected
    bad_pw = client.post(
        "/api/auth/change-email",
        headers=hdrs,
        json={"new_email": "priya.new@example.com", "current_password": "WrongPassword"},
    )
    assert bad_pw.status_code == 401

    # Valid email change dispatches Brevo email
    chg = client.post(
        "/api/auth/change-email",
        headers=hdrs,
        json={"new_email": "priya.new@example.com", "current_password": "Citizen@1234"},
    )
    assert chg.status_code == 200
    assert chg.json()["user"]["email"] == "priya.new@example.com"
    assert chg.json()["email_delivery"]["status"] == "SENT"

    # /auth/me returns top-level fields + user wrapper
    new_hdrs = {"Authorization": f"Bearer {chg.json()['access_token']}"}
    me = client.get("/api/auth/me", headers=new_hdrs)
    assert me.status_code == 200
    assert me.json()["email"] == "priya.new@example.com"
    assert me.json()["user"]["email"] == "priya.new@example.com"

    # Forgot password -> generic response (no test_hint_masked) + hashed PasswordResetToken
    fp = client.post("/api/auth/forgot-password", json={"email": "priya.new@example.com"})
    assert fp.status_code == 200
    assert "test_hint_masked" not in fp.json()
    assert "email_delivery" not in fp.json()

    reset_mail = sent_emails[-1]
    match = re.search(r"<code>([^<]+)</code>", reset_mail["htmlContent"])
    assert match is not None
    reset_token = match.group(1)

    db = get_session_factory()()
    try:
        tok_row = (
            db.query(PasswordResetToken)
            .filter(PasswordResetToken.email == "priya.new@example.com")
            .order_by(PasswordResetToken.created_at.desc())
            .first()
        )
        assert tok_row is not None
        stored_tok = tok_row.token or tok_row._extra.get("token_hash") or ""
        assert stored_tok != reset_token
        assert stored_tok == hash_reset_credential("token", reset_token)
    finally:
        db.close()

    # Reset password using token
    rp = client.post(
        "/api/auth/reset-password",
        json={"email": "priya.new@example.com", "token": reset_token, "new_password": "NewCitizen@2026"},
    )
    assert rp.status_code == 200

    # Prior JWT invalidated immediately via token_version rotation
    assert client.get("/api/auth/me", headers=new_hdrs).status_code == 401

    # Reusing same reset token fails
    rp_reuse = client.post(
        "/api/auth/reset-password",
        json={"email": "priya.new@example.com", "token": reset_token, "new_password": "AnotherPassword@1"},
    )
    assert rp_reuse.status_code == 400

    # Login with new password succeeds
    relogin = client.post(
        "/api/auth/login",
        json={"email": "priya.new@example.com", "password": "NewCitizen@2026"},
    )
    assert relogin.status_code == 200


@respx.mock
def test_admin_add_new_department_update_email_and_login(client: TestClient) -> None:
    respx.post("https://api.brevo.com/v3/smtp/email").mock(
        return_value=httpx.Response(201, json={"messageId": "<brevo-dept-02@brevo.test>"})
    )

    admin_login = client.post(
        "/api/auth/login",
        json={"email": "admin@voice2fix.gov", "password": "Admin@1234", "role_portal": "command_centre"},
    )
    assert admin_login.status_code == 200
    admin_hdrs = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    # Officer cannot create department (403)
    off_login = client.post(
        "/api/auth/login",
        json={"email": "officer@voice2fix.gov", "password": "Officer@1234"},
    )
    off_hdrs = {"Authorization": f"Bearer {off_login.json()['access_token']}"}
    assert (
        client.post(
            "/api/directory/departments",
            headers=off_hdrs,
            json={"department_name": "Unauthorized Unit", "contact_email": "unauth@example.com"},
        ).status_code
        == 403
    )

    # Admin creates D021 + default category C031
    created = client.post(
        "/api/directory/departments",
        headers=admin_hdrs,
        json={
            "department_name": "Smart Streetlight Maintenance Cell",
            "contact_email": "smartlight@voice2fix.test",
            "service_scope": "IoT street lighting and outage response",
            "jurisdictions": ["Nanded", "Ardhapur", "Mudkhed"],
            "initial_password": "LightDept@2026",
            "default_category": {
                "category": "Smart Infrastructure",
                "subcategory": "Smart streetlight controller outage",
                "sla_days": 2,
                "sensitive": False,
                "identity_hiding": False,
                "default_priority": "HIGH",
            },
        },
    )
    assert created.status_code == 201
    dept_id = created.json()["department"]["department_id"]
    assert dept_id == "D029"
    assert created.json()["default_category"]["category_id"] == "C041"

    # Update email using frontend department.ts `{ email }` payload shape
    upd = client.put(
        f"/api/directory/departments/{dept_id}/email",
        headers=admin_hdrs,
        json={"email": "smartlight.ops@voice2fix.test"},
    )
    assert upd.status_code == 200
    assert upd.json()["contact_email"] == "smartlight.ops@voice2fix.test"

    # New department logs in seamlessly on department portal
    dept_login = client.post(
        "/api/auth/login",
        json={
            "email": "smartlight.ops@voice2fix.test",
            "password": "LightDept@2026",
            "role_portal": "department",
            "department_id": dept_id,
        },
    )
    assert dept_login.status_code == 200
    assert dept_login.json()["user"]["department_id"] == dept_id

    # SSE stream auth guards: missing token 401; citizen blocked from officer stream 403
    assert client.get("/api/stream/events").status_code == 401
    cit_login = client.post("/api/auth/login", json={"email": "priya@example.com", "password": "Citizen@1234"})
    cit_tok = cit_login.json()["access_token"]
    assert client.get(f"/api/stream/events?token={cit_tok}").status_code == 403
    assert client.get(f"/api/stream/citizen/USR-OTHER?token={cit_tok}").status_code == 403
