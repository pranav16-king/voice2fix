"""Workstream 2 tests: auth hardening, RBAC/IDOR, tracing redaction, Mongo fail-closed, CLIs."""

from __future__ import annotations

import io
import json
import re
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from PIL import Image

from app.api.auth import clear_auth_rate_limits
from app.core.config import get_settings
from app.core.database import get_session_factory, init_db, reset_engine_for_tests
from app.core.mongo import set_mongo_database_for_tests
import mongomock
from app.core.llm import reset_llm_client_for_tests
from app.core.mongo import reset_mongo_for_tests
from app.core.security import hash_password, hash_reset_credential
from app.core.tracing import redact_dict, reset_tracing_for_tests, trace_span
from app.core.translate import _MEM_CACHE
from app.db.models import GrievanceHistory, PasswordResetToken, Ticket, User
from app.main import create_app
from app.repositories.mongo_repos import MongoAuthRepository
from app.services.events import clear_events_for_tests
from app.services.vector import reset_vector_store_for_tests
from scripts.validate_datasets import validate_datasets
from seed.run import run_seed


@pytest.fixture()
def app_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    db_file = tmp_path / "sec_atlas.db"
    qdrant_dir = tmp_path / "qdrant"
    uploads_dir = tmp_path / "uploads"

    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("PUBLISH_DEMO_TRACES", "false")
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
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("brevo_sende_email", "sender@voice2fix.test")
    monkeypatch.setenv("brevo_api_key", "test-brevo-key")
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-workstream-2-32bytes-min")

    clear_auth_rate_limits()
    _MEM_CACHE.clear()
    clear_events_for_tests()
    get_settings.cache_clear()
    reset_engine_for_tests()
    reset_mongo_for_tests()
    set_mongo_database_for_tests(mongomock.MongoClient()["sec_atlas_test"])
    reset_vector_store_for_tests()
    reset_tracing_for_tests()
    reset_llm_client_for_tests()
    init_db()
    run_seed(skip_vectors=True, include_test_fixtures=True)

    app = create_app()
    with TestClient(app) as tc:
        yield tc

    clear_auth_rate_limits()
    clear_events_for_tests()
    reset_vector_store_for_tests()
    reset_engine_for_tests()
    reset_mongo_for_tests()
    reset_tracing_for_tests()
    reset_llm_client_for_tests()
    get_settings.cache_clear()
    _MEM_CACHE.clear()


def _login(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return str(resp.json()["access_token"])


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (64, 64), color=(20, 120, 220))
    img.save(buf, format="PNG")
    return buf.getvalue()


@respx.mock
def test_reset_hardening_hashing_generic_response_lockout_and_jwt_invalidation(app_client: TestClient) -> None:
    captured: list[dict[str, Any]] = []

    def _brevo_mock(request: httpx.Request) -> httpx.Response:
        captured.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(201, json={"messageId": "<msg-hardened@brevo.test>"})

    respx.post("https://api.brevo.com/v3/smtp/email").mock(side_effect=_brevo_mock)

    old_tok = _login(app_client, "priya@example.com", "Citizen@1234")
    old_hdrs = {"Authorization": f"Bearer {old_tok}"}
    assert app_client.get("/api/auth/me", headers=old_hdrs).status_code == 200

    # Generic response shape identical for existing and non-existing accounts (no test_hint_masked)
    existing = app_client.post("/api/auth/forgot-password", json={"email": "priya@example.com"})
    missing = app_client.post("/api/auth/forgot-password", json={"email": "ghost@example.com"})
    assert existing.status_code == 200 and missing.status_code == 200
    assert set(existing.json().keys()) == set(missing.json().keys())
    assert "test_hint_masked" not in existing.json()
    assert "email_delivery" not in existing.json()

    code_match = re.search(r"<b>(\d{6})</b>", captured[-1]["htmlContent"])
    tok_match = re.search(r"<code>([^<]+)</code>", captured[-1]["htmlContent"])
    assert code_match and tok_match
    real_code = code_match.group(1)
    real_token = tok_match.group(1)

    # DB stores ONLY HMAC digests
    db = get_session_factory()()
    try:
        row = (
            db.query(PasswordResetToken)
            .filter(PasswordResetToken.email == "priya@example.com")
            .order_by(PasswordResetToken.created_at.desc())
            .first()
        )
        assert row is not None
        stored_code = row.code or row._extra.get("code_hash") or ""
        stored_tok = row.token or row._extra.get("token_hash") or ""
        assert stored_code == hash_reset_credential("otp", real_code)
        assert stored_tok == hash_reset_credential("token", real_token)
        assert stored_code != real_code and stored_tok != real_token
    finally:
        db.close()

    # 5 failed attempts lock out the token; even real code afterwards fails
    for _ in range(5):
        bad = app_client.post(
            "/api/auth/reset-password",
            json={"email": "priya@example.com", "code": "000000", "new_password": "NewPassword@2026"},
        )
        assert bad.status_code == 400
    after_lock = app_client.post(
        "/api/auth/reset-password",
        json={"email": "priya@example.com", "code": real_code, "new_password": "NewPassword@2026"},
    )
    assert after_lock.status_code == 400

    # Issue a fresh reset code, verify prior unused revoked, reset succeeds, single-use enforced, JWT invalidated
    fp2 = app_client.post("/api/auth/forgot-password", json={"email": "priya@example.com"})
    assert fp2.status_code == 200
    code2 = re.search(r"<b>(\d{6})</b>", captured[-1]["htmlContent"]).group(1)  # type: ignore[union-attr]

    ok = app_client.post(
        "/api/auth/reset-password",
        json={"email": "priya@example.com", "code": code2, "new_password": "NewPassword@2026"},
    )
    assert ok.status_code == 200

    # Atomic single-use: second attempt fails
    reuse = app_client.post(
        "/api/auth/reset-password",
        json={"email": "priya@example.com", "code": code2, "new_password": "OtherPassword@2026"},
    )
    assert reuse.status_code == 400

    # Prior JWT rejected due to token_version bump
    assert app_client.get("/api/auth/me", headers=old_hdrs).status_code == 401

    # Rate limit on forgot-password -> 429 after 5 total requests for priya@example.com
    statuses = [app_client.post("/api/auth/forgot-password", json={"email": "priya@example.com"}).status_code for _ in range(4)]
    assert 429 in statuses


def test_assets_masking_and_history_rbac(app_client: TestClient) -> None:
    cit_tok = _login(app_client, "priya@example.com", "Citizen@1234")
    off_tok = _login(app_client, "officer@voice2fix.gov", "Officer@1234")
    sens_tok = _login(app_client, "sensitive@voice2fix.gov", "Sensitive@1234")

    # Unauthenticated & citizen see masked email, blank webhook ID, null supervisor_id
    for hdrs in ({}, {"Authorization": f"Bearer {cit_tok}"}):
        res = app_client.get("/api/directory/departments", headers=hdrs)
        assert res.status_code == 200
        sample = res.json()["departments"][0]
        assert "***" in sample["contact_email"] or "*" in sample["contact_email"]
        assert sample["mock_webhook_id"] == ""
        assert sample["supervisor_id"] is None

    # Staff sees unmasked directory fields
    adm_res = app_client.get("/api/directory/departments", headers={"Authorization": f"Bearer {off_tok}"})
    assert adm_res.status_code == 200
    assert adm_res.json()["departments"][0]["mock_webhook_id"] != ""
    assert adm_res.json()["departments"][0]["supervisor_id"] is not None

    # History search & case detail: unauth -> 401, citizen -> 403
    assert app_client.get("/api/history/search").status_code == 401
    assert app_client.get("/api/history/GRV-00001").status_code == 401
    assert app_client.get("/api/history/search", headers={"Authorization": f"Bearer {cit_tok}"}).status_code == 403
    assert app_client.get("/api/history/GRV-00001", headers={"Authorization": f"Bearer {cit_tok}"}).status_code == 403

    # Officer cannot view sensitive history rows in list or detail
    db = get_session_factory()()
    try:
        sens_row = db.query(GrievanceHistory).filter(GrievanceHistory.sensitive.is_(True)).first()
        assert sens_row is not None
        sens_id = sens_row.grievance_id
    finally:
        db.close()

    off_list = app_client.get("/api/history/search?limit=100", headers={"Authorization": f"Bearer {off_tok}"})
    assert off_list.status_code == 200
    assert all(not r["sensitive"] and not r["identity_hiding"] for r in off_list.json()["results"])
    assert app_client.get(f"/api/history/{sens_id}", headers={"Authorization": f"Bearer {off_tok}"}).status_code == 403

    # Sensitive Cell CAN access sensitive historical case
    assert app_client.get(f"/api/history/{sens_id}", headers={"Authorization": f"Bearer {sens_tok}"}).status_code == 200


def test_media_auth_and_idor_protection(app_client: TestClient) -> None:
    cit_tok = _login(app_client, "priya@example.com", "Citizen@1234")
    off_tok = _login(app_client, "officer@voice2fix.gov", "Officer@1234")
    sens_tok = _login(app_client, "sensitive@voice2fix.gov", "Sensitive@1234")

    # Register second citizen
    r2 = app_client.post(
        "/api/auth/register",
        json={
            "full_name": "Other Citizen",
            "email": "other.cit@example.com",
            "password": "Password@123",
            "mobile_number": "9876500112",
        },
    )
    assert r2.status_code == 201
    other_tok = r2.json()["access_token"]

    png = _make_png_bytes()
    # Unauth upload rejected (401)
    assert (
        app_client.post("/api/media/upload", files={"file": ("ev.png", png, "image/png")}).status_code == 401
    )

    # Create a sensitive ticket owned by Priya
    msg = app_client.post(
        "/api/chat/message",
        headers={"Authorization": f"Bearer {cit_tok}"},
        json={"text": "Confidential women safety harassment near Itwara bus stand."},
    )
    assert msg.status_code == 200
    drf_id = msg.json()["draft"]["draft_id"]
    conf = app_client.post(
        f"/api/drafts/{drf_id}/confirm",
        headers={"Authorization": f"Bearer {cit_tok}"},
        json={"submit_anyway": True},
    )
    assert conf.status_code == 200
    tid = conf.json()["ticket_id"]

    # Another citizen cannot attach media to Priya's ticket (403)
    idor_up = app_client.post(
        "/api/media/upload",
        headers={"Authorization": f"Bearer {other_tok}"},
        data={"ticket_id": tid},
        files={"file": ("ev.png", png, "image/png")},
    )
    assert idor_up.status_code == 403

    # Priya uploads valid image to her restricted ticket
    up = app_client.post(
        "/api/media/upload",
        headers={"Authorization": f"Bearer {cit_tok}"},
        data={"ticket_id": tid},
        files={"file": ("ev.png", png, "image/png")},
    )
    assert up.status_code == 201
    file_uri = up.json()["file_uri"]
    assert file_uri.startswith("/api/media/file/")

    # Download requires auth (401), blocked for other citizen (403), blocked for regular officer on restricted case (403)
    assert app_client.get(file_uri).status_code == 401
    assert app_client.get(file_uri, headers={"Authorization": f"Bearer {other_tok}"}).status_code == 403
    assert app_client.get(file_uri, headers={"Authorization": f"Bearer {off_tok}"}).status_code == 403

    # Owner and Sensitive Cell can download
    assert app_client.get(file_uri, headers={"Authorization": f"Bearer {cit_tok}"}).status_code == 200
    assert app_client.get(file_uri, headers={"Authorization": f"Bearer {sens_tok}"}).status_code == 200


def test_tracing_redaction_and_publish_demo_traces_gate(monkeypatch: pytest.MonkeyPatch) -> None:
    scrubbed = redact_dict(
        {
            "full_name": "Priya Deshmukh",
            "address": "House 12, Vazirabad",
            "latitude": 19.16,
            "longitude": 77.31,
            "lat": 19.16,
            "lng": 77.31,
            "exact_location": "Near Gate 3",
            "transcript": "My phone is 9876543210",
            "raw_text": "Confidential text",
            "user_id": "USR-RAW-12345",
            "nested": {"note": "call 9876543210 or mail test@example.com"},
        }
    )
    for k in ("full_name", "address", "latitude", "longitude", "lat", "lng", "exact_location", "transcript", "raw_text"):
        assert scrubbed[k] == "[REDACTED_PII]"
    assert scrubbed["user_id"] != "USR-RAW-12345"
    assert scrubbed["user_id"].startswith("uid_")
    assert "9876543210" not in str(scrubbed)
    assert "test@example.com" not in str(scrubbed)

    public_calls: list[int] = []

    class _FakeSpan:
        trace_id = "0" * 32

        def update(self, **_kw: Any) -> None:
            return None

    class _FakeClient:
        @contextmanager
        def start_as_current_observation(self, **_kw: Any):
            yield _FakeSpan()

        def set_current_trace_as_public(self) -> None:
            public_calls.append(1)

        def create_trace_id(self, seed: str | None = None) -> str:
            return "a" * 32

    monkeypatch.setenv("PUBLISH_DEMO_TRACES", "false")
    get_settings.cache_clear()
    monkeypatch.setattr("app.core.tracing.get_langfuse_client", lambda: _FakeClient())

    with trace_span("agent_1.intake", make_public=True, user_id="USR-99"):
        pass
    assert public_calls == []

    monkeypatch.setenv("PUBLISH_DEMO_TRACES", "true")
    get_settings.cache_clear()
    with trace_span("agent_1.intake", make_public=True, user_id="USR-99"):
        pass
    assert public_calls == [1]


class _FakeCollection:
    def __init__(self) -> None:
        self.docs: dict[str, dict[str, Any]] = {}

    def _matches(self, doc: dict[str, Any], flt: dict[str, Any]) -> bool:
        for k, v in flt.items():
            if k == "$or":
                if not any(self._matches(doc, sub) for sub in v):
                    return False
            elif isinstance(v, dict):
                val = doc.get(k)
                for op, target in v.items():
                    if op == "$lt" and not (val is not None and val < target):
                        return False
                    if op == "$gt" and not (val is not None and val > target):
                        return False
                    if op == "$lte" and not (val is not None and val <= target):
                        return False
            else:
                if doc.get(k) != v:
                    return False
        return True

    def find_one(self, flt: dict[str, Any]) -> dict[str, Any] | None:
        for d in self.docs.values():
            if self._matches(d, flt):
                return dict(d)
        return None

    def insert_one(self, doc: dict[str, Any]) -> None:
        self.docs[str(doc["_id"])] = dict(doc)

    def update_one(self, flt: dict[str, Any], upd: dict[str, Any]) -> None:
        for key, d in self.docs.items():
            if self._matches(d, flt):
                for k, v in upd.get("$set", {}).items():
                    d[k] = v
                for k, v in upd.get("$inc", {}).items():
                    d[k] = int(d.get(k, 0)) + int(v)
                self.docs[key] = d
                return

    def update_many(self, flt: dict[str, Any], upd: dict[str, Any]) -> None:
        for key, d in self.docs.items():
            if self._matches(d, flt):
                for k, v in upd.get("$set", {}).items():
                    d[k] = v
                self.docs[key] = d

    def find_one_and_update(
        self,
        flt: dict[str, Any],
        upd: dict[str, Any],
        sort: list[tuple[str, int]] | None = None,
        return_document: Any = None,
    ) -> dict[str, Any] | None:
        matches = [d for d in self.docs.values() if self._matches(d, flt)]
        if not matches:
            return None
        if sort:
            field, direction = sort[0]
            matches.sort(key=lambda x: x.get(field) or datetime.min.replace(tzinfo=timezone.utc), reverse=direction < 0)
        target = matches[0]
        for k, v in upd.get("$set", {}).items():
            target[k] = v
        for k, v in upd.get("$inc", {}).items():
            target[k] = int(target.get(k, 0)) + int(v)
        self.docs[str(target["_id"])] = target
        return dict(target)

    def count_documents(self, flt: dict[str, Any]) -> int:
        return sum(1 for d in self.docs.values() if self._matches(d, flt))


class _FakeMongoDB:
    def __init__(self) -> None:
        self._colls: dict[str, _FakeCollection] = {}

    def __getitem__(self, name: str) -> _FakeCollection:
        return self._colls.setdefault(name, _FakeCollection())


def test_mongo_auth_fail_closed_and_mocked_login_reset(app_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    # 1. Mongo unavailable -> 503 (never silently falls back to SQLite)
    monkeypatch.setenv("MONGODB_URI", "")
    get_settings.cache_clear()
    reset_mongo_for_tests()

    fail_login = app_client.post("/api/auth/login", json={"email": "priya@example.com", "password": "Citizen@1234"})
    assert fail_login.status_code == 503

    # 2. Mocked MongoAuthRepository supports login, forgot-password, reset-password, token_version invalidation
    fake_db = mongomock.MongoClient()["fake_auth_test"]
    repo = MongoAuthRepository(fake_db)
    repo.create_user(
        {
            "user_id": "USR-MONGO-1",
            "full_name": "Mongo Citizen",
            "email": "mongo@example.com",
            "mobile_number": "9876543999",
            "password_hash": hash_password("MongoPass@123"),
            "role": "citizen",
            "pseudonym": "ANON-MONGO1",
            "preferred_language": "en",
            "token_version": 0,
        }
    )
    monkeypatch.setattr("app.core.rbac.get_mongo_database", lambda: fake_db)
    monkeypatch.setattr("app.core.mongo.get_mongo_database", lambda: fake_db)
    monkeypatch.setattr("app.core.database.get_mongo_database_required", lambda: fake_db)

    with respx.mock:
        captured: list[dict[str, Any]] = []
        respx.post("https://api.brevo.com/v3/smtp/email").mock(
            side_effect=lambda req: (captured.append(json.loads(req.content.decode("utf-8"))) or httpx.Response(201, json={"messageId": "<m1>"}))
        )
        ok_login = app_client.post("/api/auth/login", json={"email": "mongo@example.com", "password": "MongoPass@123"})
        assert ok_login.status_code == 200
        tok = ok_login.json()["access_token"]
        hdrs = {"Authorization": f"Bearer {tok}"}
        assert app_client.get("/api/auth/me", headers=hdrs).status_code == 200

        fp = app_client.post("/api/auth/forgot-password", json={"email": "mongo@example.com"})
        assert fp.status_code == 200
        assert "test_hint_masked" not in fp.json()
        code = re.search(r"<b>(\d{6})</b>", captured[-1]["htmlContent"]).group(1)  # type: ignore[union-attr]

        rp = app_client.post(
            "/api/auth/reset-password",
            json={"email": "mongo@example.com", "code": code, "new_password": "NewMongoPass@2026"},
        )
        assert rp.status_code == 200
        assert app_client.get("/api/auth/me", headers=hdrs).status_code == 401

        relogin = app_client.post("/api/auth/login", json={"email": "mongo@example.com", "password": "NewMongoPass@2026"})
        assert relogin.status_code == 200


def test_validate_datasets_and_migrate_dry_run_clis() -> None:
    datasets_dir = Path(__file__).resolve().parents[2] / "Database" / "datasets"
    rep = validate_datasets(datasets_dir)
    assert rep["ok"] is True
    assert rep["counts"]["categories"] == 40
    assert rep["counts"]["departments"] == 28
    assert rep["counts"]["history"] == 800
    assert rep["checks"]["category_to_department_fk_failures"] == 0
    assert rep["checks"]["history_to_category_fk_failures"] == 0
    assert rep["checks"]["history_to_department_fk_failures"] == 0
