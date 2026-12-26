"""Comprehensive unit and API integration tests for Voice2Fix Backend Phase 1."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import ValidationError

from app.api import assets, auth, media, translate
from app.core.audit import AuditEntrySchema, log_ai_audit, log_human_audit
from app.core.config import get_settings
from app.core.database import get_session_factory, init_db, reset_engine_for_tests
from app.core.mongo import set_mongo_database_for_tests
import mongomock
from app.core.media import process_and_strip_image
from app.core.redact import mask_email, redact_dict, redact_text
from app.core.security import create_service_token, hash_password, verify_password, verify_service_token
from app.core.tracing import create_trace_id, trace_span
from app.core.translate import _MEM_CACHE, translate_texts
from app.db.models import (
    AuditLog,
    CategoryMaster,
    Department,
    GrievanceHistory,
    NotificationLedger,
    OutboxEvent,
    PasswordResetToken,
    TranslationCache,
    User,
)
from app.services.vector import deterministic_hashed_embedding, get_vector_store, reset_vector_store_for_tests
from seed.run import run_seed, sync_datasets_to_mongo


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Isolate mongomock DB, local Qdrant, and uploads directory per test function."""
    qdrant_dir = tmp_path / "qdrant_local"
    uploads_dir = tmp_path / "uploads"

    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("QDRANT_LOCAL_PATH", str(qdrant_dir))
    monkeypatch.setenv("QDRANT_URL", "")
    monkeypatch.setenv("QDRANT_API_KEY", "")
    monkeypatch.setenv("UPLOADS_DIR", str(uploads_dir))
    monkeypatch.setenv("MONGODB_URI", "")
    monkeypatch.setenv("CLOUDINARY_URL", "")
    monkeypatch.setenv("CLOUDINARY_CLOUD_NAME", "")
    monkeypatch.setenv("CLOUDINARY_API_KEY", "")
    monkeypatch.setenv("CLOUDINARY_API_SECRET", "")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "")
    monkeypatch.setenv("brevo_sende_email", "sender@voice2fix.test")
    monkeypatch.setenv("brevo_api_key", "test-brevo-key")
    monkeypatch.setenv("JWT_SECRET", "test-secret-key-for-voice2fix-phase1-tests-32b")

    _MEM_CACHE.clear()
    get_settings.cache_clear()
    reset_engine_for_tests()
    set_mongo_database_for_tests(mongomock.MongoClient()["phase1_test"])
    reset_vector_store_for_tests()
    init_db()

    yield {
        "tmp_path": tmp_path,
        "qdrant_dir": qdrant_dir,
        "uploads_dir": uploads_dir,
    }

    reset_vector_store_for_tests()
    reset_engine_for_tests()
    get_settings.cache_clear()
    _MEM_CACHE.clear()


@pytest.fixture()
def api_client(isolated_env: dict[str, Path]) -> TestClient:
    """Create a FastAPI TestClient mounting the four Phase 1 routers (without app/main.py)."""
    app = FastAPI()
    app.include_router(auth.router)
    app.include_router(assets.router)
    app.include_router(translate.public_router)
    app.include_router(translate.router)
    app.include_router(media.router)
    return TestClient(app)


def _make_jpeg_with_exif() -> bytes:
    img = Image.new("RGB", (640, 480), color=(40, 110, 200))
    exif = Image.Exif()
    exif[271] = "TestCameraMake"  # Make tag
    exif[272] = "TestCameraModel"  # Model tag
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


def test_db_tables_wal_mode_and_audit_immutability(isolated_env: dict[str, Path]) -> None:
    db = get_session_factory()()
    try:
        # AI_SYSTEM without model/confidence/reasoning must fail validation
        with pytest.raises(ValidationError):
            AuditEntrySchema(actor="AI_SYSTEM", action="TEST", reasoning="missing model and confidence")

        with pytest.raises(ValidationError):
            AuditEntrySchema(actor="AI_SYSTEM", model="llama", confidence=1.5, action="TEST", reasoning="out of range")

        row = log_ai_audit(
            db,
            agent="policy",
            model="llama-3.3-70b-versatile",
            confidence=0.94,
            reasoning="Routine water supply issue; contact 9876543210 masked.",
            action="POLICY_DECISION",
            ticket_id="GRV-0001",
            rule_applied="P-ROUTE",
            commit=True,
        )
        assert row.prev_hash == "GENESIS"
        assert row.entry_hash and len(row.entry_hash) == 64
        assert "9876543210" not in row.reasoning
        assert "[REDACTED_PHONE]" in row.reasoning

        # Append-only guard blocks UPDATE and DELETE on AuditLog
        row.reasoning = "tampered"
        with pytest.raises(ValueError, match="append-only"):
            db.commit()
        db.rollback()

        with pytest.raises(ValueError, match="append-only"):
            db.query(AuditLog).delete()
    finally:
        db.close()


def test_pii_redaction_and_security_tokens(isolated_env: dict[str, Path]) -> None:
    raw = "Call me on +91 9876543210 or email citizen.test@example.com, Aadhaar 1234 5678 9012, PAN ABCDE1234F."
    scrubbed, count = redact_text(raw)
    assert count == 4
    assert "9876543210" not in scrubbed
    assert "citizen.test@example.com" not in scrubbed
    assert "1234 5678 9012" not in scrubbed
    assert "ABCDE1234F" not in scrubbed

    red_dict = redact_dict({"api_key": "supersecret", "note": "mail a@b.com"})
    assert red_dict["api_key"] == "[REDACTED_SECRET]"
    assert "[REDACTED_EMAIL]" in red_dict["note"]
    assert mask_email("priya@example.com") == "p***a@example.com"

    pw_hash = hash_password("SecurePass@2026")
    assert verify_password("SecurePass@2026", pw_hash)
    assert not verify_password("WrongPass@2026", pw_hash)

    svc_tok = create_service_token("intake")
    claims = verify_service_token(svc_tok)
    assert claims is not None
    assert claims["agent"] == "intake"
    assert claims["type"] == "service"


def test_tracing_offline_graceful(isolated_env: dict[str, Path]) -> None:
    tid = create_trace_id("ticket-demo-1")
    assert len(tid) == 32
    with trace_span("intake_test", trace_id=tid, input_data={"phone": "9876543210"}) as span:
        assert span is not None


def test_translation_cache_and_chunked_translator(api_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lang_resp = api_client.get("/get-language")
    assert lang_resp.status_code == 200
    assert lang_resp.json()["lang"] == "en"

    def _mock_google_translate(_self: Any, text: str) -> str:
        mapping = {
            "Water Supply": "पाणीपुरवठा",
            "Submit Grievance": "तक्रार नोंदवा",
            "Confirm": "पुष्टी करा",
            "Cancel": "रद्द करा",
        }
        lines = []
        for line in text.splitlines():
            for idx in range(10):
                marker = f"__TXT{idx}__"
                if line.startswith(marker):
                    orig = line[len(marker):]
                    lines.append(f"{marker}{mapping.get(orig, orig)}")
                    break
        return "\n".join(lines) if lines else mapping.get(text, text)

    monkeypatch.setattr("app.core.translate.GoogleTranslator.translate", _mock_google_translate)

    resp = api_client.post("/translate", json={"texts": ["Water Supply"], "lang": "mr"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["translated"] == ["पाणीपुरवठा"]
    assert data["translated_text"] == "पाणीपुरवठा"
    assert "google_translator" in data["provider"]

    # Seed MongoDB cache directly and confirm cache hit works via /api/translate
    db = get_session_factory()()
    try:
        res = translate_texts(["Pothole near gate 2"], source="en", target="hi", db=db)
        assert len(res["translations"]) == 1
        db.add(
            TranslationCache(
                cache_key="manual-test-key",
                source_lang="en",
                target_lang="mr",
                source_text="Hello",
                translated_text="नमस्कार",
                provider="test",
            )
        )
        db.commit()
    finally:
        db.close()

    # Batch request should translate via MAX_CHARS chunking + __TXT{i}__ markers and cache cleanly
    batch_resp = api_client.post(
        "/api/translate",
        json={"texts": ["Submit Grievance", "Confirm", "Cancel"], "source": "en", "target": "mr"},
    )
    assert batch_resp.status_code == 200
    assert batch_resp.json()["translations"] == ["तक्रार नोंदवा", "पुष्टी करा", "रद्द करा"]

    # On TooManyRequests with uncached text, degrade cleanly to passthrough without hardcoded glossaries
    _MEM_CACHE.clear()

    def _raise_rate_limit(*_args: Any, **_kwargs: Any) -> str:
        from deep_translator.exceptions import TooManyRequests

        raise TooManyRequests()

    monkeypatch.setattr("app.core.translate.GoogleTranslator.translate", _raise_rate_limit)
    monkeypatch.setattr("app.core.translate._call_llm_chunk", lambda *_args, **_kwargs: None)
    offline_resp = api_client.post(
        "/translate",
        json={"texts": ["Uncached Civic Phrase"], "lang": "mr"},
    )
    assert offline_resp.status_code == 200
    assert offline_resp.json()["translated"] == ["Uncached Civic Phrase"]


def test_media_exif_strip_and_upload_serve(api_client: TestClient) -> None:
    jpeg_with_exif = _make_jpeg_with_exif()
    with Image.open(io.BytesIO(jpeg_with_exif)) as before_img:
        assert len(before_img.getexif()) >= 2

    processed = process_and_strip_image(jpeg_with_exif, content_type="image/jpeg")
    with Image.open(io.BytesIO(processed["clean_bytes"])) as after_img:
        assert len(after_img.getexif()) == 0

    # Unauthenticated upload is rejected
    unauth = api_client.post(
        "/api/media/upload",
        files={"file": ("evidence.jpg", jpeg_with_exif, "image/jpeg")},
    )
    assert unauth.status_code in (401, 403)

    reg = api_client.post(
        "/api/auth/register",
        json={
            "full_name": "Media Tester",
            "email": "media.tester@example.com",
            "password": "Password@123",
            "mobile_number": "9876500099",
        },
    )
    assert reg.status_code == 201
    hdrs = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    upload_resp = api_client.post(
        "/api/media/upload",
        headers=hdrs,
        files={"file": ("evidence.jpg", jpeg_with_exif, "image/jpeg")},
    )
    assert upload_resp.status_code == 201
    body = upload_resp.json()
    assert body["exif_stripped"] is True
    assert body["storage_backend"] == "local"
    assert body["file_uri"].startswith("/api/media/file/")

    # Unauthenticated download is rejected
    assert api_client.get(body["file_uri"]).status_code in (401, 403)

    file_resp = api_client.get(body["file_uri"], headers=hdrs)
    assert file_resp.status_code == 200
    assert len(file_resp.content) > 0

    thumb_resp = api_client.get(body["thumbnail_uri"], headers=hdrs)
    assert thumb_resp.status_code == 200

    # Path traversal blocked
    bad_resp = api_client.get("/api/media/file/..%2Fsecret.txt", headers=hdrs)
    assert bad_resp.status_code in (400, 404)


def test_vector_store_deterministic_and_local_search(isolated_env: dict[str, Path]) -> None:
    v1 = deterministic_hashed_embedding("Pipeline leakage near Ward 5 market")
    v2 = deterministic_hashed_embedding("Pipeline leakage near Ward 5 market")
    assert len(v1) == 384
    assert v1 == v2

    vs = get_vector_store()
    inserted = vs.upsert_grievances(
        [
            {
                "case_id": "GRV-T1",
                "category": "Water Supply",
                "subcategory": "Pipeline leakage",
                "broad_location_taluka": "Nanded",
                "complaint_text": "Water leaking from main pipeline near market road, call 9876543210",
            },
            {
                "case_id": "GRV-T2",
                "category": "Roads and Infrastructure",
                "subcategory": "Potholes / damaged roads",
                "broad_location_taluka": "Bhokar",
                "complaint_text": "Deep potholes on main highway",
            },
        ]
    )
    assert inserted == 2
    assert vs.count() == 2

    hits = vs.search("water pipeline leak", limit=2, filters={"broad_location_taluka": "Nanded"})
    assert len(hits) == 1
    assert hits[0]["case_id"] == "GRV-T1"
    assert "9876543210" not in hits[0]["payload"]["text_scrubbed"]


@respx.mock
def test_auth_lifecycle_and_brevo_outbox_ledger(api_client: TestClient) -> None:
    import re as _re

    brevo_route = respx.post("https://api.brevo.com/v3/smtp/email").mock(
        return_value=httpx.Response(201, json={"messageId": "<brevo-msg-123@brevo.test>"})
    )

    # Validation checks on /register
    bad_mobile = api_client.post(
        "/api/auth/register",
        json={"full_name": "Test User", "email": "u1@example.com", "password": "Password@1", "mobile_number": "12345"},
    )
    assert bad_mobile.status_code == 422

    bad_pw = api_client.post(
        "/api/auth/register",
        json={"full_name": "Test User", "email": "u1@example.com", "password": "short", "mobile_number": "9876500001"},
    )
    assert bad_pw.status_code == 422

    reg = api_client.post(
        "/api/auth/register",
        json={
            "full_name": "Asha Kulkarni",
            "email": "asha@example.com",
            "password": "Password@123",
            "mobile_number": "9876500001",
            "preferred_language": "mr",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Duplicate mobile or email rejected
    dup = api_client.post(
        "/api/auth/register",
        json={
            "full_name": "Other User",
            "email": "other@example.com",
            "password": "Password@123",
            "mobile_number": "9876500001",
        },
    )
    assert dup.status_code == 409

    me = api_client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "asha@example.com"

    prof_upd = api_client.put(
        "/api/auth/profile",
        headers=headers,
        json={"full_name": "Asha R. Kulkarni", "preferred_language": "hi"},
    )
    assert prof_upd.status_code == 200
    assert prof_upd.json()["profile"]["preferred_language"] == "hi"

    # Change email -> verifies password, updates email, triggers Brevo & outbox/ledger
    chg = api_client.post(
        "/api/auth/change-email",
        headers=headers,
        json={"new_email": "asha.new@example.com", "current_password": "Password@123"},
    )
    assert chg.status_code == 200
    assert chg.json()["user"]["email"] == "asha.new@example.com"
    assert chg.json()["email_delivery"]["status"] == "SENT"

    # Forgot password -> creates hashed reset token + sends Brevo mail with generic response (no hint leak)
    fp = api_client.post("/api/auth/forgot-password", json={"email": "asha.new@example.com"})
    assert fp.status_code == 200
    assert "test_hint_masked" not in fp.json()

    # Extract 6-digit OTP from mocked Brevo email payload; verify DB stores HMAC digest, not plaintext
    assert brevo_route.calls
    sent_payload = brevo_route.calls[-1].request.content.decode("utf-8", errors="ignore")
    otp_match = _re.search(r"\b(\d{6})\b", sent_payload)
    assert otp_match is not None
    reset_code = otp_match.group(1)

    db = get_session_factory()()
    try:
        reset_row = db.query(PasswordResetToken).filter(PasswordResetToken.email == "asha.new@example.com").first()
        assert reset_row is not None
        stored_code = reset_row.code or reset_row._extra.get("code_hash") or ""
        assert stored_code != reset_code
        assert len(stored_code) == 64
        assert db.query(OutboxEvent).count() == 2
        assert db.query(NotificationLedger).count() == 2
    finally:
        db.close()

    rp = api_client.post(
        "/api/auth/reset-password",
        json={"email": "asha.new@example.com", "code": reset_code, "new_password": "NewPassword@456"},
    )
    assert rp.status_code == 200

    # Prior JWT is invalidated after password reset (token_version incremented)
    assert api_client.get("/api/auth/me", headers=headers).status_code == 401

    # Old password fails, new password succeeds
    assert (
        api_client.post("/api/auth/login", json={"email": "asha.new@example.com", "password": "Password@123"}).status_code
        == 401
    )
    ok_login = api_client.post(
        "/api/auth/login", json={"email": "asha.new@example.com", "password": "NewPassword@456"}
    )
    assert ok_login.status_code == 200


@respx.mock
def test_seed_idempotency_and_assets_directory_endpoints(api_client: TestClient) -> None:
    respx.post("https://api.brevo.com/v3/smtp/email").mock(
        return_value=httpx.Response(201, json={"messageId": "<brevo-dept-1@brevo.test>"})
    )

    summary1 = run_seed(skip_vectors=False, include_test_fixtures=True)
    assert summary1["departments"] == 20
    assert summary1["categories"] == 30
    assert summary1["grievance_history"] == 800
    assert summary1["qdrant_total_points"] == 800
    assert summary1["users_total"] == 25

    # Re-run seed to prove idempotency
    summary2 = run_seed(skip_vectors=False, include_test_fixtures=True)
    assert summary2["users_created_now"] == 0
    assert summary2["users_total"] == 25
    assert summary2["qdrant_total_points"] == 800

    # Login as Admin & Citizen
    admin_login = api_client.post(
        "/api/auth/login", json={"email": "admin@voice2fix.gov", "password": "Admin@1234", "role": "admin"}
    )
    assert admin_login.status_code == 200
    admin_hdrs = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    dept_login = api_client.post(
        "/api/auth/login", json={"email": "pwd@example.invalid", "password": "Dept@1234", "role": "department"}
    )
    assert dept_login.status_code == 200

    cit_login = api_client.post(
        "/api/auth/login", json={"email": "priya@example.com", "password": "Citizen@1234"}
    )
    assert cit_login.status_code == 200
    cit_hdrs = {"Authorization": f"Bearer {cit_login.json()['access_token']}"}

    # Assets + Master + Jurisdictions + History Search
    assets_res = api_client.get("/api/assets")
    assert assets_res.status_code == 200
    assert assets_res.json()["live_counts"]["category_master"] == 30
    assert assets_res.json()["vector_store"]["points_count"] == 800

    cats_res = api_client.get("/api/master/categories")
    assert cats_res.status_code == 200
    assert cats_res.json()["total"] == 30

    # Citizen sees masked contact_email; admin sees unmasked
    depts_cit = api_client.get("/api/directory/departments", headers=cit_hdrs)
    assert depts_cit.status_code == 200
    masked_dept_email = depts_cit.json()["departments"][0]["contact_email"]
    assert masked_dept_email != "pwd@example.invalid"
    assert "*" in masked_dept_email

    depts_adm = api_client.get("/api/directory/departments", headers=admin_hdrs)
    assert depts_adm.status_code == 200
    assert depts_adm.json()["departments"][0]["contact_email"] == "pwd@example.invalid"

    # Quality report, CSV export, single history case
    qual_res = api_client.get("/api/assets/category_master/quality")
    assert qual_res.status_code == 200
    assert qual_res.json()["quality_report"]["valid"] is True

    csv_res = api_client.get("/api/master/categories?format=csv")
    assert csv_res.status_code == 200
    assert "category_id,category,subcategory" in csv_res.text

    assert api_client.get("/api/history/GRV-00001").status_code in (401, 403)
    assert api_client.get("/api/history/GRV-00001", headers=cit_hdrs).status_code == 403
    case_res = api_client.get("/api/history/GRV-00001", headers=admin_hdrs)
    assert case_res.status_code == 200
    assert case_res.json()["case"]["grievance_id"] == "GRV-00001"
    assert api_client.get("/api/history/GRV-99999", headers=admin_hdrs).status_code == 404

    # Non-admin blocked from creating department
    forbidden = api_client.post(
        "/api/directory/departments",
        headers=cit_hdrs,
        json={"department_name": "Unauthorized Dept", "contact_email": "x@example.com"},
    )
    assert forbidden.status_code == 403

    # Admin creates new department D021 + login user + default category
    created = api_client.post(
        "/api/directory/departments",
        headers=admin_hdrs,
        json={
            "department_name": "Cyber Grievance Unit",
            "contact_email": "cyber@voice2fix.test",
            "service_scope": "Digital civic portal issues",
            "jurisdictions": ["Nanded", "Hadgaon"],
            "initial_password": "CyberDept@1234",
            "default_category": {
                "category": "Digital Services",
                "subcategory": "Portal outage",
                "sla_days": 3,
            },
        },
    )
    assert created.status_code == 201
    created_data = created.json()
    new_dept_id = created_data["department"]["department_id"]
    assert new_dept_id == "D021"
    assert created_data["default_category"]["category_id"] == "C031"
    assert created_data["email_delivery"]["status"] == "SENT"

    # Admin updates department email
    upd_email = api_client.put(
        f"/api/directory/departments/{new_dept_id}/email",
        headers=admin_hdrs,
        json={"contact_email": "cyber.desk@voice2fix.test"},
    )
    assert upd_email.status_code == 200
    assert upd_email.json()["department"]["contact_email"] == "cyber.desk@voice2fix.test"

    # New department user can log in with updated email
    new_dept_login = api_client.post(
        "/api/auth/login", json={"email": "cyber.desk@voice2fix.test", "password": "CyberDept@1234"}
    )
    assert new_dept_login.status_code == 200

    jur = api_client.get("/api/directory/jurisdictions")
    assert jur.status_code == 200
    assert "Nanded" in jur.json()["talukas"]

    hist = api_client.get("/api/history/search?q=water+pipeline+leakage&limit=5", headers=admin_hdrs)
    assert hist.status_code == 200
    assert hist.json()["total"] == 5
    assert hist.json()["results"][0]["similarity_score"] > 0


def test_sync_datasets_to_mongo_requires_config_and_upserts_master_csvs(
    isolated_env: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import app.core.mongo as mongo_mod
    import seed.run as seed_mod

    # 1. Fails cleanly when MONGODB_URI is not configured and no test DB is active
    mongo_mod.reset_mongo_for_tests()
    with pytest.raises(RuntimeError, match="MONGODB_URI"):
        sync_datasets_to_mongo(raise_on_unavailable=True)

    # 2. When MongoDB DB handle is available, upserts 20 departments + 30 categories + 800 history rows
    fake_mdb = mongomock.MongoClient()["sync_datasets_test"]
    mongo_mod.set_mongo_database_for_tests(fake_mdb)
    monkeypatch.setattr(seed_mod, "mongo_status", lambda: {"configured": True, "reachable": True, "database": "voice2fix"})

    res = sync_datasets_to_mongo(raise_on_unavailable=True)
    assert res["synced"] is True
    assert res["before_counts"] == {"departments": 0, "category_master": 0, "grievance_history": 0}
    assert fake_mdb["departments"].count_documents({}) == 20
    assert fake_mdb["category_master"].count_documents({}) == 30
    assert fake_mdb["grievance_history"].count_documents({}) == 800
    assert fake_mdb["departments"].find_one({"department_id": "D001"})["department_name"] == "Public Works Department"
    assert fake_mdb["category_master"].find_one({"category_id": "C017"})["sensitive"] is True
    assert fake_mdb["grievance_history"].find_one({"grievance_id": "GRV-00001"})["category_id"] == "C021"

    # Re-run to verify idempotent upserts
    res2 = sync_datasets_to_mongo(raise_on_unavailable=True)
    assert res2["departments"] == 20
    assert fake_mdb["departments"].count_documents({}) == 20
    assert fake_mdb["category_master"].count_documents({}) == 30
    assert fake_mdb["grievance_history"].count_documents({}) == 800
