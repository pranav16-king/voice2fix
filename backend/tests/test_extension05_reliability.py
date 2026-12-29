"""Comprehensive pytest suite for Extension 05 — Silent Citizens & Poor Connectivity."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import mongomock
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pymongo.errors import DuplicateKeyError

from app.api.connectivity import router as connectivity_router
from app.core.config import get_settings
from app.core.database import get_session_factory, init_db, reset_engine_for_tests
from app.core.mongo import get_mongo_database, set_mongo_database_for_tests
from app.core.security import create_access_token, hash_password
from app.db.models import CategoryMaster, Department, Draft, Ticket, User
from app.services import reliability


class _FakeGreenClient:
    def __init__(self, *, should_fail: bool = False, error: str = "http_503") -> None:
        self.should_fail = should_fail
        self.error = error
        self.sent: list[tuple[str, str]] = []
        self.is_configured = True

    def send_message(
        self,
        chat_id_or_phone: str,
        message: str,
        *,
        quoted_message_id: str | None = None,
    ) -> dict[str, Any]:
        del quoted_message_id
        if self.should_fail:
            return {"ok": False, "error": self.error}
        self.sent.append((chat_id_or_phone, message))
        return {"ok": True, "message_id": f"WA-MSG-{len(self.sent)}"}


def _seed_base_data() -> None:
    with get_session_factory()() as db:
        db.add(Department(
            department_id="D002",
            department_name="Water Supply Department",
            service_scope="Water supply & pipeline leakage",
            jurisdiction_type="District-wide",
        ))
        db.add(Department(
            department_id="D003",
            department_name="Roads Department",
            service_scope="Roads & potholes",
            jurisdiction_type="District-wide",
        ))
        db.add(CategoryMaster(
            category_id="C004",
            category="Water Supply",
            subcategory="Irregular water supply",
            responsible_department_id="D002",
            responsible_department="Water Supply Department",
            default_assignee="Water Supply Duty Officer",
            sla_days=5,
            sensitive=False,
            identity_hiding=False,
            default_priority="MEDIUM",
            auto_resolution_allowed=True,
        ))
        db.add(User(
            user_id="USR-CIT-1",
            email="citizen1@example.com",
            full_name="Citizen One",
            password_hash=hash_password("Pass1234!"),
            role="citizen",
            pseudonym="CIT-1",
            mobile_number="919876543210",
            preferred_language="en",
        ))
        db.add(User(
            user_id="USR-CIT-2",
            email="citizen2@example.com",
            full_name="Citizen Two",
            password_hash=hash_password("Pass1234!"),
            role="citizen",
            pseudonym="CIT-2",
            mobile_number="919876543299",
            preferred_language="en",
        ))
        db.add(User(
            user_id="USR-ADM-1",
            email="admin@example.com",
            full_name="Admin User",
            password_hash=hash_password("Pass1234!"),
            role="admin",
            pseudonym="ADM-1",
            mobile_number="919876543211",
            preferred_language="en",
        ))
        db.add(User(
            user_id="USR-DEPT-W",
            email="water@example.com",
            full_name="Water Desk",
            password_hash=hash_password("Pass1234!"),
            role="department",
            department_id="D002",
            pseudonym="DEPT-W",
            mobile_number="919876543212",
            preferred_language="en",
        ))
        db.add(User(
            user_id="USR-DEPT-R",
            email="roads@example.com",
            full_name="Roads Desk",
            password_hash=hash_password("Pass1234!"),
            role="department",
            department_id="D003",
            pseudonym="DEPT-R",
            mobile_number="919876543213",
            preferred_language="en",
        ))
        db.commit()


def _create_ready_draft(draft_id: str, *, user_id: str = "USR-CIT-1", urgency: str = "MEDIUM") -> Draft:
    with get_session_factory()() as db:
        draft = Draft(
            draft_id=draft_id,
            user_id=user_id,
            session_id=f"SES-{draft_id}",
            status="COLLECTING",
            version=1,
            language="en",
            category_id="C004",
            category="Water Supply",
            subcategory="Irregular water supply",
            description="No drinking water supply in CIDCO Sector 5 for 4 days.",
            description_en="No drinking water supply in CIDCO Sector 5 for 4 days.",
            location="CIDCO Sector 5, Nanded",
            broad_location_taluka="Nanded",
            broad_location_locality="CIDCO Sector 5",
            urgency=urgency,
            missing_details_json=[],
            confidence=0.92,
            payload_json={
                "memory": {
                    "facts": {
                        "location": "CIDCO Sector 5, Nanded",
                        "taluka": "Nanded",
                        "locality": "CIDCO Sector 5",
                    },
                    "conversation_state": "AWAITING_CITIZEN_CONFIRMATION",
                }
            },
        )
        db.add(draft)
        db.commit()
        db.refresh(draft)
        return draft


@pytest.fixture()
def ext05_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("MONGODB_URI", "")
    monkeypatch.setenv("QDRANT_URL", "")
    monkeypatch.setenv("QDRANT_LOCAL_PATH", str(tmp_path / "qdrant"))
    monkeypatch.setenv("UPLOADS_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    monkeypatch.setenv("GREEN_API_POLL_ENABLED", "false")
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-extension-05-32bytes!")

    get_settings.cache_clear()
    reset_engine_for_tests()
    mdb = mongomock.MongoClient()["voice2fix_ext05_test"]
    set_mongo_database_for_tests(mdb)
    init_db(force=True)
    reliability.ensure_indexes(mdb)
    _seed_base_data()

    app = FastAPI()
    app.include_router(connectivity_router)

    headers = {
        "citizen1": {"Authorization": f"Bearer {create_access_token(user_id='USR-CIT-1', email='citizen1@example.com', role='citizen')}"},
        "citizen2": {"Authorization": f"Bearer {create_access_token(user_id='USR-CIT-2', email='citizen2@example.com', role='citizen')}"},
        "admin": {"Authorization": f"Bearer {create_access_token(user_id='USR-ADM-1', email='admin@example.com', role='admin')}"},
        "dept_water": {"Authorization": f"Bearer {create_access_token(user_id='USR-DEPT-W', email='water@example.com', role='department')}"},
        "dept_roads": {"Authorization": f"Bearer {create_access_token(user_id='USR-DEPT-R', email='roads@example.com', role='department')}"},
    }
    with TestClient(app) as client:
        yield client, headers, mdb

    reset_engine_for_tests()
    get_settings.cache_clear()


def test_admin_overview_starts_at_zero_and_rbac_enforced(ext05_env):
    client, headers, _mdb = ext05_env

    # Citizens blocked with 403 on admin & department endpoints
    assert client.get("/api/admin/connectivity/overview", headers=headers["citizen1"]).status_code == 403
    assert client.get("/api/admin/connectivity/drafts", headers=headers["citizen1"]).status_code == 403
    assert client.get("/api/admin/connectivity/submissions", headers=headers["citizen1"]).status_code == 403
    assert client.get("/api/admin/connectivity/followups", headers=headers["citizen1"]).status_code == 403
    assert client.get("/api/admin/connectivity/audit", headers=headers["citizen1"]).status_code == 403
    assert client.get("/api/admin/connectivity/escalations", headers=headers["citizen1"]).status_code == 403
    assert client.get("/api/dept/followups", headers=headers["citizen1"]).status_code == 403

    # Honest zero counts on clean database
    ov = client.get("/api/admin/connectivity/overview", headers=headers["admin"])
    assert ov.status_code == 200
    body = ov.json()
    assert body["saved_drafts"] == 0
    assert body["pending_sync"] == 0
    assert body["failed_sync"] == 0
    assert body["synced_submissions"] == 0
    assert body["duplicates_prevented"] == 0
    assert body["awaiting_reply"] == 0
    assert body["delivery_failed"] == 0
    assert body["open_escalations"] == 0
    assert body["outbox_queued"] == 0
    assert body["outbox_sent"] == 0
    assert body["outbox_failed"] == 0
    assert body["auto_close_on_silence"] is False


def test_idempotent_retry_conflict_and_repeated_confirm_prevention(ext05_env):
    client, headers, mdb = ext05_env
    _create_ready_draft("DRF-IDEM-1")

    # 1. Verify DB-level unique constraint on submission_records.idempotency_key
    first = client.post(
        "/api/reliability/submissions/sync",
        json={
            "draft_id": "DRF-IDEM-1",
            "idempotency_key": "mobile-key-001",
            "source": "mobile",
            "expected_version": 1,
        },
        headers=headers["citizen1"],
    )
    assert first.status_code == 200, first.text
    f_body = first.json()
    assert f_body["already_submitted"] is False
    assert f_body["duplicate_prevented"] is False
    assert f_body["ticket_id"].startswith("GRV-")
    ticket_id = f_body["ticket_id"]

    with pytest.raises(DuplicateKeyError):
        mdb["submission_records"].insert_one({
            "submission_id": "SUB-DUP-TEST",
            "idempotency_key": "mobile-key-001",
            "draft_id": "DRF-IDEM-1",
        })

    # 2. Retry after dropped response with SAME idempotency_key & payload -> 1 ticket, duplicate_prevented=True
    retry = client.post(
        "/api/reliability/submissions/sync",
        json={
            "draft_id": "DRF-IDEM-1",
            "idempotency_key": "mobile-key-001",
            "source": "mobile",
            "expected_version": 1,
        },
        headers=headers["citizen1"],
    )
    assert retry.status_code == 200, retry.text
    r_body = retry.json()
    assert r_body["already_submitted"] is True
    assert r_body["duplicate_prevented"] is True
    assert r_body["ticket_id"] == ticket_id
    assert r_body["reference_number"] == ticket_id
    assert r_body["attempt_count"] == 2

    # 3. Mismatched payload with same idempotency_key -> HTTP 409 Conflict
    conflict = client.post(
        "/api/reliability/submissions/sync",
        json={
            "draft_id": "DRF-IDEM-1",
            "idempotency_key": "mobile-key-001",
            "source": "whatsapp",
            "expected_version": 1,
        },
        headers=headers["citizen1"],
    )
    assert conflict.status_code == 409

    # 4. Repeated confirmation on already-submitted draft with DIFFERENT key -> returns existing GRV without duplicating
    repeat_confirm = client.post(
        "/api/reliability/submissions/sync",
        json={
            "draft_id": "DRF-IDEM-1",
            "idempotency_key": "whatsapp-yes-002",
            "source": "whatsapp",
            "expected_version": 1,
        },
        headers=headers["citizen1"],
    )
    assert repeat_confirm.status_code == 200, repeat_confirm.text
    rc_body = repeat_confirm.json()
    assert rc_body["already_submitted"] is True
    assert rc_body["duplicate_prevented"] is True
    assert rc_body["ticket_id"] == ticket_id

    with get_session_factory()() as db:
        assert db.query(Ticket).count() == 1

    # Admin overview reflects accurate live increments
    ov = client.get("/api/admin/connectivity/overview", headers=headers["admin"]).json()
    assert ov["synced_submissions"] == 1
    assert ov["already_submitted_count"] == 1
    assert ov["duplicates_prevented"] == 2
    assert ov["duplicate_events_count"] >= 3


def test_citizen_silence_never_auto_closes_and_urgent_escalates(ext05_env):
    client, headers, mdb = ext05_env

    # Create a ticket awaiting citizen confirmation
    now = datetime.now(timezone.utc)
    with get_session_factory()() as db:
        db.add(Ticket(
            ticket_id="GRV-SILENT-001",
            draft_id="DRF-SILENT-001",
            user_id="USR-CIT-1",
            citizen_pseudonym="CIT-1",
            category_id="C004",
            category="Water Supply",
            subcategory="Irregular water supply",
            department_id="D002",
            department="Water Supply Department",
            status="RESOLVED_PENDING_CITIZEN",
            urgency="HIGH",
            priority_band="HIGH",
            priority_score=82.0,
            description="Burst water main near school.",
            description_scrubbed="Burst water main near school.",
            summary_en="Burst water main near school.",
            location="CIDCO Sector 5, Nanded",
            broad_location_taluka="Nanded",
            broad_location_locality="CIDCO Sector 5",
        ))
        db.commit()

        fup = reliability.schedule_followup(
            db,
            citizen_id="USR-CIT-1",
            ticket_id="GRV-SILENT-001",
            question_id="confirm_resolution_1",
            question_text="Has the burst water main been repaired? Please confirm or dispute.",
            question_type="resolution_feedback",
            source="whatsapp",
            urgency="HIGH",
            mongo_db=mdb,
        )
        assert fup["status"] == "REMINDER_SCHEDULED"

        fake_wa = _FakeGreenClient()
        # First scan at +25h sends reminder #1; ticket stays RESOLVED_PENDING_CITIZEN
        scan1 = reliability.scan_due_reminders_and_escalations(
            db, now=now + timedelta(hours=25), client=fake_wa, mongo_db=mdb
        )
        assert scan1["reminders_sent"] == 1
        assert scan1["escalations_created"] == 0
        assert scan1["auto_closed_tickets"] == 0
        assert db.get(Ticket, "GRV-SILENT-001").status == "RESOLVED_PENDING_CITIZEN"

        # Second scan at +49h sends reminder #2; ticket STILL preserved
        scan2 = reliability.scan_due_reminders_and_escalations(
            db, now=now + timedelta(hours=49), client=fake_wa, mongo_db=mdb
        )
        assert scan2["reminders_sent"] == 1
        assert scan2["escalations_created"] == 0
        assert db.get(Ticket, "GRV-SILENT-001").status == "RESOLVED_PENDING_CITIZEN"

        # Third scan after deadline (+96h) creates human escalation; ticket STILL NOT closed
        scan3 = reliability.scan_due_reminders_and_escalations(
            db, now=now + timedelta(hours=96), client=fake_wa, mongo_db=mdb
        )
        assert scan3["escalations_created"] == 1
        assert scan3["auto_closed_tickets"] == 0
        assert db.get(Ticket, "GRV-SILENT-001").status == "RESOLVED_PENDING_CITIZEN"

    # Department Water sees escalation; Department Roads is strictly blocked (403)
    w_res = client.get("/api/dept/followups", headers=headers["dept_water"])
    assert w_res.status_code == 200
    w_body = w_res.json()
    assert w_body["department_id"] == "D002"
    assert w_body["total_escalations"] == 1
    assert w_body["escalations"][0]["ticket_id"] == "GRV-SILENT-001"
    assert w_body["escalations"][0]["submission_status_note"] == "SUBMITTED_TICKET"
    esc_id = w_body["escalations"][0]["escalation_id"]

    # Department isolation: Roads cannot query Water's follow-ups or resolve Water's escalation
    assert client.get("/api/dept/followups?department_id=D002", headers=headers["dept_roads"]).status_code == 403
    assert client.post(
        f"/api/admin/connectivity/escalations/{esc_id}/resolve",
        json={"status": "RESOLVED", "outcome": "Attempted cross-dept resolve"},
        headers=headers["dept_roads"],
    ).status_code == 403

    # Water can resolve the escalation; ticket itself stays RESOLVED_PENDING_CITIZEN
    resolve_res = client.post(
        f"/api/admin/connectivity/escalations/{esc_id}/resolve",
        json={"status": "RESOLVED", "notes": "Officer called citizen.", "outcome": "Reached citizen; awaiting app confirmation."},
        headers=headers["dept_water"],
    )
    assert resolve_res.status_code == 200
    assert resolve_res.json()["status"] == "RESOLVED"
    with get_session_factory()() as db:
        assert db.get(Ticket, "GRV-SILENT-001").status == "RESOLVED_PENDING_CITIZEN"


def test_urgent_unanswered_draft_escalates_without_fake_ticket(ext05_env):
    client, headers, mdb = ext05_env
    _create_ready_draft("DRF-URG-1", urgency="CRITICAL")

    with get_session_factory()() as db:
        fup = reliability.schedule_followup(
            db,
            citizen_id="USR-CIT-1",
            draft_id="DRF-URG-1",
            question_id="missing_landmark_1",
            question_text="Please share the nearest landmark for your urgent water leak report.",
            question_type="missing_landmark",
            source="mobile",
            urgency="CRITICAL",
            mongo_db=mdb,
        )
        # Force past reminder limit and overdue deadline
        mdb["citizen_followups"].update_one(
            {"followup_id": fup["followup_id"]},
            {
                "$set": {
                    "reminder_count": 2,
                    "max_reminders": 2,
                    "response_deadline": datetime.now(timezone.utc) - timedelta(hours=1),
                }
            },
        )
        scan = reliability.scan_due_reminders_and_escalations(db, mongo_db=mdb)
        assert scan["escalations_created"] == 1
        assert db.query(Ticket).count() == 0

    escs = client.get("/api/admin/connectivity/escalations", headers=headers["admin"]).json()
    assert escs["total"] == 1
    esc = escs["escalations"][0]
    assert esc["draft_id"] == "DRF-URG-1"
    assert esc["ticket_id"] is None
    assert esc["submission_status_note"] == "UNSUBMITTED_DRAFT_ONLY"
    assert "not submitted" in esc["reason"].lower()

    # Saved drafts listing shows unfinished draft; other user cannot delete it
    saved = client.get("/api/reliability/drafts/saved", headers=headers["citizen1"]).json()
    assert saved["total"] == 1
    assert saved["drafts"][0]["draft_id"] == "DRF-URG-1"
    assert saved["drafts"][0]["is_submitted"] is False
    assert client.delete("/api/reliability/drafts/DRF-URG-1", headers=headers["citizen2"]).status_code == 403

    # Owner deletes unfinished draft -> cancels pending draft safely
    del_res = client.delete("/api/reliability/drafts/DRF-URG-1", headers=headers["citizen1"])
    assert del_res.status_code == 200
    assert del_res.json()["draft"]["status"] == "CANCELLED"
    assert client.get("/api/reliability/drafts/saved", headers=headers["citizen1"]).json()["total"] == 0


def test_whatsapp_outbox_honest_failure_and_manual_retry(ext05_env, monkeypatch: pytest.MonkeyPatch):
    client, headers, mdb = ext05_env
    failing_wa = _FakeGreenClient(should_fail=True, error="http_502_bad_gateway")

    outbox_item = reliability.enqueue_whatsapp_message(
        mdb,
        event_id="wa-evt-001",
        recipient_user_id="USR-CIT-1",
        to_chat_id_value="919876543210@c.us",
        body="Reminder: please confirm landmark. Call 9876543210 only via portal.",
        draft_id="DRF-WA-1",
        client=failing_wa,
        send_now=True,
    )
    assert outbox_item["status"] == "FAILED"
    assert outbox_item["delivery_confirmed"] is False
    assert outbox_item["delivery_state"] == "FAILED"
    assert outbox_item["to_chat_id_masked"] == "***3210"
    assert "9876543210" not in outbox_item["body"]

    # Stable event_id deduplication prevents duplicate outbox records
    dup = reliability.enqueue_whatsapp_message(
        mdb,
        event_id="wa-evt-001",
        recipient_user_id="USR-CIT-1",
        to_chat_id_value="919876543210@c.us",
        body="Duplicate attempt",
        draft_id="DRF-WA-1",
        client=failing_wa,
        send_now=True,
    )
    assert dup["outbox_id"] == outbox_item["outbox_id"]
    assert mdb["whatsapp_outbox"].count_documents({}) == 1

    # Overview reflects honest failed outbox count
    ov_before = client.get("/api/admin/connectivity/overview", headers=headers["admin"]).json()
    assert ov_before["outbox_failed"] == 1
    assert ov_before["outbox_sent"] == 0

    # Manual admin retry succeeds -> status is SENT (accepted), NEVER falsely marked DELIVERED
    recovering_wa = _FakeGreenClient(should_fail=False)
    monkeypatch.setattr(reliability, "GreenApiClient", lambda: recovering_wa)

    retry_res = client.post(
        f"/api/admin/connectivity/outbox/{outbox_item['outbox_id']}/retry",
        headers=headers["admin"],
    )
    assert retry_res.status_code == 200, retry_res.text
    retried = retry_res.json()
    assert retried["status"] == "SENT"
    assert retried["delivery_confirmed"] is False
    assert retried["delivery_state"] == "ACCEPTED_BY_PROVIDER"
    assert retried["provider_message_id"] == "WA-MSG-1"
    assert retried["attempts"] == 2
    assert len(recovering_wa.sent) == 1

    # Calling retry again on SENT message does NOT send a duplicate
    retry_again = client.post(
        f"/api/admin/connectivity/outbox/{outbox_item['outbox_id']}/retry",
        headers=headers["admin"],
    )
    assert retry_again.status_code == 200
    assert retry_again.json()["status"] == "SENT"
    assert len(recovering_wa.sent) == 1

    ov_after = client.get("/api/admin/connectivity/overview", headers=headers["admin"]).json()
    assert ov_after["outbox_failed"] == 0
    assert ov_after["outbox_sent"] == 1


def test_followup_answer_and_cancel_require_reason(ext05_env):
    client, headers, mdb = ext05_env
    _create_ready_draft("DRF-ANS-1")
    with get_session_factory()() as db:
        f1 = reliability.schedule_followup(
            db,
            citizen_id="USR-CIT-1",
            draft_id="DRF-ANS-1",
            question_id="q_loc",
            question_text="Please share nearby landmark.",
            question_type="missing_landmark",
            source="mobile",
            mongo_db=mdb,
        )
        f2 = reliability.schedule_followup(
            db,
            citizen_id="USR-CIT-1",
            draft_id="DRF-ANS-1",
            question_id="q_evid",
            question_text="Please attach photo if safe.",
            question_type="evidence_requested",
            source="mobile",
            mongo_db=mdb,
        )

    # Citizen answers f1
    ans = client.post(
        "/api/reliability/followups/answer",
        json={"followup_id": f1["followup_id"], "response_text": "Near Shivaji Chowk bus stand", "source": "mobile"},
        headers=headers["citizen1"],
    )
    assert ans.status_code == 200
    assert ans.json()["status"] == "ANSWERED"
    assert ans.json()["last_citizen_response"] == "Near Shivaji Chowk bus stand"

    # Cancel requires non-empty reason
    assert client.post(
        f"/api/admin/connectivity/followups/{f2['followup_id']}/cancel",
        json={"reason": ""},
        headers=headers["admin"],
    ).status_code == 422

    # Admin cancels f2 with reason
    cn = client.post(
        f"/api/admin/connectivity/followups/{f2['followup_id']}/cancel",
        json={"reason": "Photo no longer needed after field check."},
        headers=headers["admin"],
    )
    assert cn.status_code == 200
    assert cn.json()["status"] == "CANCELLED"
    assert cn.json()["cancel_reason"] == "Photo no longer needed after field check."

    # Audit endpoint records events cleanly
    audit = client.get("/api/admin/connectivity/audit", headers=headers["admin"]).json()
    event_types = {row["event_type"] for row in audit["logs"]}
    assert {"REMINDER_SCHEDULED", "CITIZEN_RESPONSE_RECEIVED", "FOLLOWUP_COMPLETED"}.issubset(event_types)
