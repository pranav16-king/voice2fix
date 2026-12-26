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
                actor_id="USR-DEPT-D002",
                ticket_id=t.ticket_id,
            )
        # 3. Citizen confirms -> CLOSED
        execute_tool(
            db,
            tool="ticket.close",
            params={"ticket_id": t.ticket_id, "status": "CLOSED"},
            actor_type="CITIZEN",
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
