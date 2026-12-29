"""Regression scenarios for the existing WhatsApp handler and civic dialogue."""

import asyncio

from app.core.database import get_session_factory
from app.db.models import Ticket, TicketTimeline
from app.whatsapp.agent import handle_whatsapp_webhook
from tests.test_whatsapp_agent import _FakeGreenClient, _text_webhook, wa_app


def test_case_preview_does_not_change_case_until_confirmed(wa_app):
    _app, _client = wa_app
    fake = _FakeGreenClient()
    tid = "GRV-20261229-0001"

    async def run():
        with get_session_factory()() as db:
            db.add(Ticket(ticket_id=tid, user_id="USR-APP-1", category_id="C004",
                          category="Water Supply", department_id="D002",
                          department="Water Supply Department",
                          status="RESOLVED_PENDING_CITIZEN", description="Water still off"))
            db.commit()
            preview = await handle_whatsapp_webhook(
                db, _text_webhook("CIVIC-PREVIEW", f"Reopen {tid} because water is still off"),
                client=fake, send_reply=False,
            )
            assert "CONFIRM ACTION" in preview["reply"]
            assert db.get(Ticket, tid).status == "RESOLVED_PENDING_CITIZEN"
            await handle_whatsapp_webhook(
                db, _text_webhook("CIVIC-CANCEL", "CANCEL ACTION"), client=fake, send_reply=False,
            )
            assert db.get(Ticket, tid).status == "RESOLVED_PENDING_CITIZEN"

    asyncio.run(run())


def test_feedback_does_not_reopen_case(wa_app):
    _app, _client = wa_app
    fake = _FakeGreenClient()
    tid = "GRV-20261229-0002"

    async def run():
        with get_session_factory()() as db:
            db.add(Ticket(ticket_id=tid, user_id="USR-APP-1", category_id="C004",
                          category="Water Supply", department_id="D002",
                          department="Water Supply Department", status="CLOSED"))
            db.commit()
            for msg_id, text in (("FB-PREVIEW", f"Rate {tid} 2 slow repair"),
                                 ("FB-CONFIRM", "CONFIRM ACTION")):
                await handle_whatsapp_webhook(db, _text_webhook(msg_id, text),
                                              client=fake, send_reply=False)
            assert db.get(Ticket, tid).status == "CLOSED"
            events = db.query(TicketTimeline).filter(TicketTimeline.ticket_id == tid).all()
            assert any(e.event_type == "CITIZEN_FEEDBACK" and e.details_json["rating"] == 2 for e in events)

    asyncio.run(run())
