"""Tests for structured HTML/text emails, multi-channel status notifications, and privacy redaction."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import httpx
import mongomock
import respx

from app.agents.action import execute_tool
from app.core.config import get_settings
from app.core.mongo import set_mongo_database_for_tests
from app.core.mongo_orm import MongoSession
from app.core.notifications import build_structured_status_email
from app.core.security import hash_password
from app.db.models import (
    Department,
    Notification,
    NotificationLedger,
    OutboxEvent,
    Ticket,
    User,
    WorkOrder,
)


@respx.mock
def test_every_status_delivers_inapp_push_and_structured_email(monkeypatch):
    monkeypatch.setenv("brevo_sende_email", "noreply@voice2fix.test")
    monkeypatch.setenv("brevo_api_key", "test-brevo-key")
    get_settings.cache_clear()

    sent_emails: list[dict] = []

    def _mock_brevo(request: httpx.Request) -> httpx.Response:
        sent_emails.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(201, json={"messageId": f"<m-{len(sent_emails)}@brevo.test>"})

    respx.post("https://api.brevo.com/v3/smtp/email").mock(side_effect=_mock_brevo)

    mdb = mongomock.MongoClient()["notif_test_db"]
    set_mongo_database_for_tests(mdb)

    with MongoSession(mdb) as db:
        db.add(Department(department_id="D005", department_name="Electricity Distribution Department", contact_email="d5@example.invalid"))
        db.add(Department(department_id="D002", department_name="Water Supply Department", contact_email="d2@example.invalid"))
        db.add(
            User(
                user_id="USR-CIT-1",
                full_name="Asha Kulkarni",
                email="asha@example.com",
                password_hash=hash_password("Pass@1234"),
                role="citizen",
                pseudonym="ANON-ASHA",
                channels_json={"in_app": True, "push": True, "email": True},
            )
        )
        db.add(User(user_id="USR-DEPT-D002", full_name="Water Desk", email="water-desk@example.invalid",
                    password_hash=hash_password("Pass@1234"), role="department", department_id="D002"))
        t = Ticket(
            ticket_id="GRV-TEST-0001",
            user_id="USR-CIT-1",
            citizen_pseudonym="ANON-ASHA",
            category_id="C009",
            category="Street Lighting and Electricity",
            subcategory="Streetlight not working",
            department_id="D005",
            department="Electricity Distribution Department",
            status="IN_REVIEW",
            description="Streetlight pole broken near main market road",
            description_scrubbed="Streetlight pole broken near main market road",
            location="Shivaji Nagar, Nanded",
            sla_deadline=datetime.now(timezone.utc) + timedelta(days=3),
        )
        wo = WorkOrder(
            work_order_id="WO-TEST-0001",
            ticket_id=t.ticket_id,
            department_id="D005",
            department="Electricity Distribution Department",
            status="IN_REVIEW",
        )
        db.add(t)
        db.add(wo)
        db.commit()

        # 1. Assign / reroute -> IN_APP + PUSH + structured email
        execute_tool(
            db,
            tool="ticket.assign",
            params={"ticket_id": t.ticket_id, "department_id": "D002"},
            actor_type="HUMAN",
            actor_role="admin",
            actor_id="USR-ADMIN",
            ticket_id=t.ticket_id,
            reasoning="Transferred to water desk after field check.",
        )
        # 2. WorkOrder ACCEPTED -> IN_PROGRESS -> RESOLVED
        for st in ("ACCEPTED", "IN_PROGRESS", "RESOLVED"):
            execute_tool(
                db,
                tool="workorder.update_status",
                params={"work_order_id": wo.work_order_id, "ticket_id": t.ticket_id, "status": st, "reason": f"Moved to {st}"},
                actor_type="DEPARTMENT",
                actor_role="department",
                actor_id="USR-DEPT-D002",
                ticket_id=t.ticket_id,
            )
        # 3. Citizen confirms -> CLOSED
        execute_tool(
            db,
            tool="ticket.close",
            params={"ticket_id": t.ticket_id, "status": "CLOSED"},
            actor_type="CITIZEN",
            actor_role="citizen",
            actor_id="USR-CIT-1",
            ticket_id=t.ticket_id,
        )
        db.commit()

        assert len(sent_emails) >= 5
        latest_html = sent_emails[-1]["htmlContent"]
        latest_text = sent_emails[-1]["textContent"]
        assert "GRV-TEST-0001" in sent_emails[-1]["subject"]
        assert "Tracking ID" in latest_html and "GRV-TEST-0001" in latest_html
        assert "Next step" in latest_html and "Next step:" in latest_text
        assert db.query(Notification).filter(Notification.channel == "IN_APP").count() >= 5
        assert db.query(NotificationLedger).filter(NotificationLedger.channel == "PUSH").count() >= 5
        assert db.query(OutboxEvent).filter(OutboxEvent.channel == "EMAIL").count() >= 5

        # 4. Restricted case NEVER leaks description, location, or citizen name
        secret_ticket = Ticket(
            ticket_id="GRV-SENS-9999",
            user_id="USR-CIT-1",
            citizen_pseudonym="ANON-SEC",
            category_id="C017",
            category="Women Safety",
            subcategory="Harassment",
            department_id="D017",
            department="Women Support Cell",
            status="IN_REVIEW",
            description="Sensitive secret description near House 42",
            description_scrubbed="Sensitive secret description near House 42",
            location="House 42, Vazirabad",
            sensitive=True,
            restricted=True,
            identity_hiding=True,
        )
        subj, html_s, txt_s = build_structured_status_email(
            ticket=secret_ticket,
            status_to="IN_REVIEW",
            recipient_name="Asha Kulkarni",
            message="Sensitive secret description near House 42",
            restricted=True,
        )
        assert "Confidential" in subj
        for leaked in ("House 42", "Vazirabad", "Harassment", "Women Safety", "Asha Kulkarni", "Sensitive secret"):
            assert leaked not in html_s
            assert leaked not in txt_s


def test_duplicate_status_notifications_are_suppressed(monkeypatch):
    from app.agents.action import agent as action_agent
    from app.core.notifications import dispatch_ticket_status_notifications

    published: list[dict] = []

    def _capture_publish(event_type: str, **kwargs):
        published.append({"event_type": event_type, **kwargs})
        return {}

    monkeypatch.setattr(action_agent, "publish_event", _capture_publish)
    monkeypatch.setattr("app.core.notifications.publish_event", _capture_publish)

    mdb = mongomock.MongoClient()["notif_dedupe_test_db"]
    set_mongo_database_for_tests(mdb)

    with MongoSession(mdb) as db:
        db.add(Department(department_id="D002", department_name="Water Supply Department", contact_email="d2@example.invalid"))
        db.add(
            User(
                user_id="USR-CIT-DUP",
                full_name="Meera Joshi",
                email="meera@example.com",
                password_hash=hash_password("Pass@1234"),
                role="citizen",
                pseudonym="ANON-MEERA",
                channels_json={"in_app": True, "push": True, "email": True},
            )
        )
        db.add(User(user_id="USR-DEPT-D002", full_name="Water Desk", email="water-desk@example.invalid",
                    password_hash=hash_password("Pass@1234"), role="department", department_id="D002"))
        t = Ticket(
            ticket_id="GRV-DUP-0001",
            user_id="USR-CIT-DUP",
            citizen_pseudonym="ANON-MEERA",
            category_id="C001",
            category="Water Supply",
            subcategory="No water",
            department_id="D002",
            department="Water Supply Department",
            status="ASSIGNED",
            description="No water supply in Ward 2",
            description_scrubbed="No water supply in Ward 2",
            location="Ward 2, Nanded",
        )
        wo = WorkOrder(
            work_order_id="WO-DUP-0001",
            ticket_id=t.ticket_id,
            department_id="D002",
            department="Water Supply Department",
            status="ASSIGNED",
        )
        db.add(t)
        db.add(wo)
        db.commit()

        # 1. With idempotency_key: second call skipped
        r1 = dispatch_ticket_status_notifications(
            db,
            ticket=t,
            status_to="IN_PROGRESS",
            event_type="STATUS_IN_PROGRESS",
            message="Crew dispatched to Ward 2.",
            skip_external_email=True,
            idempotency_key="status-dup-1",
        )
        db.commit()
        r2 = dispatch_ticket_status_notifications(
            db,
            ticket=t,
            status_to="IN_PROGRESS",
            event_type="STATUS_IN_PROGRESS",
            message="Crew dispatched to Ward 2.",
            skip_external_email=True,
            idempotency_key="status-dup-1",
        )
        assert "skipped_duplicate" not in r1
        assert r2.get("skipped_duplicate") is True

        # 2. Without idempotency_key: identical message/subject also skipped
        r3 = dispatch_ticket_status_notifications(
            db,
            ticket=t,
            status_to="IN_PROGRESS",
            event_type="STATUS_IN_PROGRESS",
            message="Crew dispatched to Ward 2.",
            skip_external_email=True,
            idempotency_key=None,
        )
        assert r3.get("skipped_duplicate") is True
        assert db.query(Notification).filter(Notification.channel == "IN_APP").count() == 1
        assert db.query(NotificationLedger).filter(NotificationLedger.channel == "PUSH").count() == 1
        assert len([p for p in published if p["event_type"] == "ticket.in_progress"]) == 1

        # 3. Repeated tool calls do not re-notify citizen and internal action.* stays off citizen SSE
        published.clear()
        execute_tool(
            db,
            tool="ticket.assign",
            params={"ticket_id": t.ticket_id, "department_id": "D002"},
            actor_type="HUMAN",
            actor_role="admin",
            actor_id="USR-ADMIN",
            ticket_id=t.ticket_id,
            skip_external_email=True,
        )
        execute_tool(
            db,
            tool="ticket.assign",
            params={"ticket_id": t.ticket_id, "department_id": "D002"},
            actor_type="HUMAN",
            actor_role="admin",
            actor_id="USR-ADMIN",
            ticket_id=t.ticket_id,
            skip_external_email=True,
        )
        db.commit()
        action_events = [p for p in published if p["event_type"].startswith("action.")]
        assert action_events
        assert all(p.get("citizen_user_id") is None for p in action_events)
        assert (
            db.query(NotificationLedger)
            .filter(NotificationLedger.channel == "PUSH", NotificationLedger.event == "REROUTED")
            .count()
            == 1
        )
        assert (
            db.query(NotificationLedger)
            .filter(NotificationLedger.channel == "IN_APP", NotificationLedger.event == "REROUTED")
            .count()
            == 1
        )

        # 4. Repeated workorder.update_status for same stage does not emit duplicate PUSH/IN_APP
        execute_tool(
            db,
            tool="workorder.update_status",
            params={"work_order_id": wo.work_order_id, "ticket_id": t.ticket_id, "status": "ACCEPTED"},
            actor_type="DEPARTMENT",
            actor_role="department",
            actor_id="USR-DEPT-D002",
            ticket_id=t.ticket_id,
            skip_external_email=True,
        )
        execute_tool(
            db,
            tool="workorder.update_status",
            params={"work_order_id": wo.work_order_id, "ticket_id": t.ticket_id, "status": "ACCEPTED"},
            actor_type="DEPARTMENT",
            actor_role="department",
            actor_id="USR-DEPT-D002",
            ticket_id=t.ticket_id,
            skip_external_email=True,
        )
        db.commit()
        assert (
            db.query(NotificationLedger)
            .filter(NotificationLedger.channel == "PUSH", NotificationLedger.event == "ACCEPTED")
            .count()
            == 1
        )

