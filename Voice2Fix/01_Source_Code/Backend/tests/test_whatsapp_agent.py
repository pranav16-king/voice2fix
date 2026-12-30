"""End-to-end tests for Green API WhatsApp AI Grievance Assistant (backend/app/whatsapp/)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import mongomock
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import get_session_factory, init_db, reset_engine_for_tests
from app.core.mongo import set_mongo_database_for_tests
from app.core.security import hash_password
from app.db.models import CategoryMaster, ChatSession, ChatSessionMessage, Department, Draft, Ticket, User
from app.main import create_app
from app.whatsapp.agent import handle_whatsapp_webhook
from app.whatsapp.config import mask_chat_id, nearest_nanded_taluka, normalize_phone_digits, phone_variants, to_chat_id
from app.whatsapp.formatter import format_status_notification, format_ticket_details


class _FakeGreenClient:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []
        self.is_configured = True

    def send_message(self, chat_id_or_phone: str, message: str, *, quoted_message_id: str | None = None):
        self.sent.append((chat_id_or_phone, message))
        return {"ok": True, "message_id": f"MSG-{len(self.sent)}"}

    def download_file(self, _url: str, *, max_bytes: int = 15 * 1024 * 1024):
        return b"OggS" + b"\x00" * 64, "audio/ogg"

    def get_state_instance(self):
        return {"configured": True, "state": "authorized"}

    def get_settings(self):
        return {"webhookUrl": "", "incomingWebhook": "no", "wid": "910000000000@c.us"}


def test_phone_helpers_and_nearest_taluka():
    assert normalize_phone_digits("7875233686") == "917875233686"
    assert normalize_phone_digits("+91 78752-33686") == "917875233686"
    assert to_chat_id("7875233686") == "917875233686@c.us"
    assert to_chat_id("120363000000@g.us") is None
    assert "7875233686" in phone_variants("917875233686@c.us")
    assert "+917875233686" in phone_variants("7875233686")
    assert mask_chat_id("917875233686@c.us") == "***3686"
    assert "78752" not in mask_chat_id("917875233686@c.us")

    taluka, dist = nearest_nanded_taluka(19.27913, 77.37363)
    assert taluka == "Ardhapur"
    assert dist is not None and dist < 1.0


@pytest.fixture()
def wa_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("MONGODB_URI", "")
    monkeypatch.setenv("QDRANT_URL", "")
    monkeypatch.setenv("QDRANT_LOCAL_PATH", str(tmp_path / "qdrant"))
    monkeypatch.setenv("UPLOADS_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    monkeypatch.setenv("GREEN_API_URL", "https://api.greenapi.com")
    monkeypatch.setenv("GREEN_API_INSTANCE_ID", "7100123456")
    monkeypatch.setenv("GREEN_API_TOKEN", "super-secret-green-token")
    monkeypatch.setenv("GREEN_API_WEBHOOK_TOKEN", "wh-secret-123")
    monkeypatch.setenv("GREEN_API_POLL_ENABLED", "false")
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-whatsapp-agent-32bytes")

    get_settings.cache_clear()
    reset_engine_for_tests()
    mongo_db = mongomock.MongoClient()["voice2fix_wa_test"]
    set_mongo_database_for_tests(mongo_db)
    init_db(force=True)

    with get_session_factory()() as db:
        db.add(Department(
            department_id="D002",
            department_name="Water Supply Department",
            service_scope="Water supply & leakage",
            jurisdiction_type="District-wide",
        ))
        db.add(CategoryMaster(
            category_id="C004",
            category="Water Supply",
            subcategory="Irregular water supply",
            responsible_department_id="D002",
            responsible_department="Water Supply Department",
            default_assignee="Water Supply Duty Officer",
            sla_days=3,
            sensitive=False,
            identity_hiding=False,
            default_priority="HIGH",
            auto_resolution_allowed=True,
        ))
        db.add(User(
            user_id="USR-APP-1",
            email="asha.citizen@example.com",
            full_name="Asha Patil",
            password_hash=hash_password("Pass1234!"),
            role="citizen",
            pseudonym="APP-1",
            mobile_number="+91 78752-33686",
            preferred_language="en",
        ))
        db.add(ChatSession(session_id="SES-MOBILE-1", user_id="USR-APP-1", title="Mobile Water Issue"))
        db.add(Draft(
            draft_id="DRF-TEST-READY",
            user_id="USR-APP-1",
            session_id="SES-MOBILE-1",
            status="DRAFT_READY",
            version=1,
            language="en",
            category_id="C004",
            category="Water Supply",
            subcategory="Irregular water supply",
            description="No water supply in Shivaji Nagar for 3 days.",
            description_en="No water supply in Shivaji Nagar for 3 days.",
            location="Shivaji Nagar, Nanded",
            broad_location_taluka="Nanded",
            broad_location_locality="Shivaji Nagar",
            urgency="HIGH",
            missing_details_json=["photo_optional"],
            confidence=0.88,
            payload_json={
                "location_confirmed": True,
                "location_precision": "locality",
                "duration_text": "3 days",
                "affected_people": {"count": 25, "is_approximate": True},
            },
        ))
        db.add(User(
            user_id="USR-OTHER-1",
            email="other@example.com",
            full_name="Other Citizen",
            password_hash=hash_password("Pass1234!"),
            role="citizen",
            pseudonym="OTH-1",
            mobile_number="919999999999",
        ))
        db.add(Ticket(
            ticket_id="GRV-20261228-9999",
            user_id="USR-OTHER-1",
            citizen_pseudonym="OTH-1",
            category="Sensitive",
            subcategory="Protected",
            department="Special Cell",
            status="ASSIGNED",
            description="Secret sensitive complaint",
            summary_en="Secret sensitive complaint",
            sensitive=True,
            restricted=True,
            identity_hiding=True,
        ))
        db.commit()

    app = create_app()
    with TestClient(app) as client:
        yield app, client

    reset_engine_for_tests()
    get_settings.cache_clear()


def _text_webhook(id_msg: str, text: str, phone: str = "917875233686") -> dict:
    return {
        "typeWebhook": "incomingMessageReceived",
        "idMessage": id_msg,
        "senderData": {
            "chatId": f"{phone}@c.us",
            "sender": f"{phone}@c.us",
            "senderName": "WhatsApp Display",
        },
        "messageData": {
            "typeMessage": "textMessage",
            "textMessageData": {"textMessage": text},
        },
    }


def test_status_hides_secrets_and_webhook_auth_enforced(wa_app):
    _app, client = wa_app
    with patch("app.whatsapp.router.GreenApiClient", return_value=_FakeGreenClient()):
        st = client.get("/api/whatsapp/status")
    assert st.status_code == 200
    body = st.json()
    assert body["configured"] is True
    assert body["instance_state"] == "authorized"
    assert "super-secret-green-token" not in str(body)
    assert "7100123456" not in str(body)

    assert client.post("/api/whatsapp/webhook", json=_text_webhook("ID-1", "Hi"), headers={"X-Webhook-Token": "wrong"}).status_code == 401
    assert client.post("/api/whatsapp/send-test", json={"phone": "7875233686", "message": "Hi"}).status_code == 401


def test_linked_profile_welcome_and_all_five_draft_options_work(wa_app):
    _app, _client = wa_app
    fake_wa = _FakeGreenClient()

    async def _run():
        with get_session_factory()() as db:
            # 1. Welcome matches saved mobile-app profile (Asha Patil) & synced mobile draft!
            r1 = await handle_whatsapp_webhook(db, _text_webhook("WA-HI", "Hi"), client=fake_wa)
            assert r1["handled"] is True and r1["linked_profile"] is True
            assert r1["user_id"] == "USR-APP-1"
            welcome = fake_wa.sent[-1][1]
            assert "Asha Patil" in welcome
            assert "as***@example.com" in welcome
            assert "DRF-TEST-READY" in welcome
            assert "from mobile app" in welcome

            # 2. Duplicate & group ignored
            assert (await handle_whatsapp_webhook(db, _text_webhook("WA-HI", "Hi"), client=fake_wa))["handled"] is False
            grp = _text_webhook("WA-GRP", "Hi")
            grp["senderData"]["chatId"] = "120363000@g.us"
            assert (await handle_whatsapp_webhook(db, grp, client=fake_wa))["handled"] is False

            # 3. Bare "Yes" on DRAFT_READY must NOT inflate draft version or switch language!
            await handle_whatsapp_webhook(db, _text_webhook("WA-YES1", "Yes"), client=fake_wa)
            assert db.get(Draft, "DRF-TEST-READY").version == 1
            assert "Reply *1*" in fake_wa.sent[-1][1]

            # 4. Option 3: Change Location -> guides user -> next text updates location!
            await handle_whatsapp_webhook(db, _text_webhook("WA-OPT3", "3"), client=fake_wa)
            opt3_prompt = fake_wa.sent[-1][1]
            assert "Change Location" in opt3_prompt and "Location Pin" in opt3_prompt

            await handle_whatsapp_webhook(db, _text_webhook("WA-LOC-TXT", "CIDCO, Nanded near Bus Stand"), client=fake_wa)
            loc_reply = fake_wa.sent[-1][1]
            assert "Location updated" in loc_reply
            assert "CIDCO" in loc_reply

            # 5. Option 2: Edit Draft -> guides user -> next voice note patches draft!
            await handle_whatsapp_webhook(db, _text_webhook("WA-OPT2", "2"), client=fake_wa)
            assert "Editing Draft" in fake_wa.sent[-1][1]

            voice_edit = {
                "typeWebhook": "incomingMessageReceived",
                "idMessage": "WA-VOICE-EDIT",
                "senderData": {"chatId": "917875233686@c.us", "senderName": "Asha"},
                "messageData": {
                    "typeMessage": "audioMessage",
                    "fileMessageData": {
                        "downloadUrl": "https://media.greenapi.com/fake.ogg",
                        "mimeType": "audio/ogg",
                        "fileName": "voice.ogg",
                    },
                },
            }
            fake_hyp = SimpleNamespace(
                text="Duration is 5 days and 40 people affected",
                language="en",
                error=None,
                needs_clarification=False,
            )
            with patch("app.whatsapp.agent.GroqWhisperSTT.transcribe_utterance", new=AsyncMock(return_value=fake_hyp)) as mock_stt:
                await handle_whatsapp_webhook(db, voice_edit, client=fake_wa)
                assert mock_stt.call_args.kwargs.get("mode") == "accuracy"
                assert mock_stt.call_args.kwargs.get("preprocess") is True
                assert "Water Supply" in (mock_stt.call_args.kwargs.get("hint_text") or "")
            assert "Heard:" in fake_wa.sent[-1][1]
            assert "Draft updated" in fake_wa.sent[-1][1]

            # 6. Low-confidence voice note triggers clarification cleanly without crashing
            low_hyp = SimpleNamespace(text="blur blur", language="en", error=None, needs_clarification=True)
            voice_low = {**voice_edit, "idMessage": "WA-VOICE-LOW"}
            with patch("app.whatsapp.agent.GroqWhisperSTT.transcribe_utterance", new=AsyncMock(return_value=low_hyp)):
                await handle_whatsapp_webhook(db, voice_low, client=fake_wa)
            assert "wasn't fully sure" in fake_wa.sent[-1][1]

            # 7. Option 4: Polish Description
            await handle_whatsapp_webhook(db, _text_webhook("WA-OPT4", "4"), client=fake_wa)
            assert "polish" in fake_wa.sent[-1][1].lower() or "clear" in fake_wa.sent[-1][1].lower()

            # 8. Option 5: Cancel Draft
            await handle_whatsapp_webhook(db, _text_webhook("WA-OPT5", "5"), client=fake_wa)
            assert "cancelled" in fake_wa.sent[-1][1].lower()
            assert db.get(Draft, "DRF-TEST-READY").status == "CANCELLED"

            # 8b. Option 1: Confirm & Submit creates real GRV-... ticket & syncs to mobile chat session
            db.add(Draft(
                draft_id="DRF-TEST-SUBMIT",
                user_id="USR-APP-1",
                session_id="SES-MOBILE-1",
                status="DRAFT_READY",
                version=1,
                language="en",
                category_id="C004",
                category="Water Supply",
                subcategory="Irregular water supply",
                description="No water supply in CIDCO, Nanded for 3 days affecting 30 people.",
                description_en="No water supply in CIDCO, Nanded for 3 days affecting 30 people.",
                location="CIDCO, Nanded",
                broad_location_taluka="Nanded",
                broad_location_locality="CIDCO",
                urgency="HIGH",
                missing_details_json=["photo_optional"],
                confidence=0.90,
                payload_json={
                    "location_confirmed": True,
                    "location_precision": "locality",
                    "duration_text": "3 days",
                    "affected_people": {"count": 30, "is_approximate": True},
                },
            ))
            db.commit()
            r_sub = await handle_whatsapp_webhook(db, _text_webhook("WA-OPT1", "1"), client=fake_wa)
            sub_reply = fake_wa.sent[-1][1]
            assert r_sub["handled"] is True
            assert "Submitted Successfully" in sub_reply
            assert "GRV-" in sub_reply
            assert "Water Supply Department" in sub_reply
            assert db.get(Draft, "DRF-TEST-SUBMIT").status == "SUBMITTED"
            created_ticket = (
                db.query(Ticket)
                .filter(Ticket.user_id == "USR-APP-1")
                .order_by(Ticket.created_at.desc())
                .first()
            )
            assert created_ticket is not None
            assert created_ticket.ticket_id in sub_reply
            mirrored = (
                db.query(ChatSessionMessage)
                .filter(
                    ChatSessionMessage.session_id == "SES-MOBILE-1",
                    ChatSessionMessage.kind == "ticket",
                    ChatSessionMessage.content == created_ticket.ticket_id,
                )
                .first()
            )
            assert mirrored is not None

            # 9. Cross-user isolation & sensitive redaction
            await handle_whatsapp_webhook(db, _text_webhook("WA-CROSS", "Show details of GRV-20261228-9999"), client=fake_wa)
            assert "Secret sensitive complaint" not in fake_wa.sent[-1][1]
            assert "couldn't find" in fake_wa.sent[-1][1].lower()
            sens_ticket = db.get(Ticket, "GRV-20261228-9999")
            assert "Protected" in format_ticket_details(sens_ticket)
            assert "Secret" not in format_status_notification(sens_ticket, status_to="IN_PROGRESS", message="Secret", restricted=True)

            # 10. History & detail lookup on linked mobile user's ticket
            db.add(Ticket(
                ticket_id="GRV-20261228-0042",
                user_id="USR-APP-1",
                citizen_pseudonym="APP-1",
                category="Water Supply",
                subcategory="Irregular water supply",
                department="Water Supply Department",
                broad_location_taluka="Nanded",
                broad_location_locality="CIDCO",
                status="IN_PROGRESS",
                priority_band="HIGH",
                description="No water supply in CIDCO.",
                summary_en="No water supply in CIDCO.",
            ))
            db.commit()
            await handle_whatsapp_webhook(db, _text_webhook("WA-HIST", "0"), client=fake_wa)
            hist_reply = fake_wa.sent[-1][1]
            assert "*1.*" in hist_reply and "GRV-20261228-0042" in hist_reply
            assert "*new*" in hist_reply and "*cancel*" in hist_reply and "*menu*" in hist_reply
            # Reply by list index "1" right after history
            await handle_whatsapp_webhook(db, _text_webhook("WA-DET-IDX", "1"), client=fake_wa)
            assert "CIDCO" in fake_wa.sent[-1][1] and "Water Supply Department" in fake_wa.sent[-1][1]
            # Reply by short number without GRV- prefix
            await handle_whatsapp_webhook(db, _text_webhook("WA-DET-SHORT", "20261228-0042"), client=fake_wa)
            assert "CIDCO" in fake_wa.sent[-1][1] and "Water Supply Department" in fake_wa.sent[-1][1]
            # Reply by 4-digit tail when unique
            await handle_whatsapp_webhook(db, _text_webhook("WA-DET-TAIL", "0042"), client=fake_wa)
            assert "GRV-20261228-0042" in fake_wa.sent[-1][1]
            # Full GRV-... lookup still works
            await handle_whatsapp_webhook(db, _text_webhook("WA-DET", "GRV-20261228-0042"), client=fake_wa)
            assert "CIDCO" in fake_wa.sent[-1][1] and "Water Supply Department" in fake_wa.sent[-1][1]
            # Bare cancel & menu when no draft is active
            await handle_whatsapp_webhook(db, _text_webhook("WA-CANCEL-IDLE", "cancel"), client=fake_wa)
            assert "no active draft" in fake_wa.sent[-1][1].lower()
            assert "*menu*" in fake_wa.sent[-1][1]
            await handle_whatsapp_webhook(db, _text_webhook("WA-MENU-BTN", "main menu"), client=fake_wa)
            assert "Main Menu" in fake_wa.sent[-1][1]
            # Human-readable RESOLVED_PENDING_CITIZEN label + confirm/dispute shortcuts
            db.get(Ticket, "GRV-20261228-0042").status = "RESOLVED_PENDING_CITIZEN"
            db.commit()
            await handle_whatsapp_webhook(db, _text_webhook("WA-RES-CARD", "20261228-0042"), client=fake_wa)
            res_card = fake_wa.sent[-1][1]
            assert "RESOLVED_PENDING_CITIZEN" not in res_card
            assert "Awaiting Your Confirmation" in res_card
            assert "confirm resolution 20261228-0042" in res_card
            assert "dispute 20261228-0042" in res_card

            # 11. RAG helper uses real retrieve_category_candidates(db, q, q, limit=2) signature
            from app.whatsapp.agent import _rag_category_hint
            mock_hit = [{"category": "Electricity", "subcategory": "Streetlight outage", "fused_score": 0.72}]
            with patch("app.whatsapp.agent.retrieve_category_candidates", return_value=mock_hit) as mock_rag:
                hint = _rag_category_hint(db, "streetlight not working")
                mock_rag.assert_called_once_with(db, "streetlight not working", "streetlight not working", limit=2)
                assert hint == "Electricity · Streetlight outage"

            # 12. Bare "File new gravaince" command must NEVER create a junk District Coordination draft
            # (a) When no open draft exists -> asks what grievance to file, 0 new drafts created
            drafts_before = db.query(Draft).filter(Draft.user_id == "USR-APP-1").count()
            await handle_whatsapp_webhook(db, _text_webhook("WA-NEW-1", "File new gravaince"), client=fake_wa)
            assert "What grievance would you like to file" in fake_wa.sent[-1][1]
            assert db.query(Draft).filter(Draft.user_id == "USR-APP-1").count() == drafts_before

            # (b) When a real open draft exists -> keeps it untouched & shows it
            db.add(Draft(
                draft_id="DRF-REAL-OPEN",
                user_id="USR-APP-1",
                session_id="SES-MOBILE-1",
                status="DRAFT_READY",
                version=1,
                language="en",
                category_id="C004",
                category="Water Supply",
                subcategory="Irregular water supply",
                description="No water supply in Vazirabad for 2 days.",
                description_en="No water supply in Vazirabad for 2 days.",
                location="Vazirabad, Nanded",
                broad_location_taluka="Nanded",
                broad_location_locality="Vazirabad",
                urgency="HIGH",
                missing_details_json=["photo_optional"],
                confidence=0.90,
                payload_json={"location_confirmed": True, "location_precision": "locality"},
            ))
            db.commit()
            await handle_whatsapp_webhook(db, _text_webhook("WA-NEW-2", "File new gravaince"), client=fake_wa)
            assert "already have an active grievance draft" in fake_wa.sent[-1][1]
            assert "DRF-REAL-OPEN" in fake_wa.sent[-1][1]
            assert db.get(Draft, "DRF-REAL-OPEN").description == "No water supply in Vazirabad for 2 days."

            # (c) When only a junk draft exists & user previously sent a real civic issue -> reuses earlier message
            db.get(Draft, "DRF-REAL-OPEN").description = "File new grievance"
            db.commit()
            db.add(ChatSessionMessage(
                message_id="MSG-PRIOR-CIVIC",
                session_id="SES-WA-7875233686",
                sender="citizen",
                kind="text",
                content="No water supply in Shivaji Nagar Nanded for 3 days",
            ))
            db.commit()
            with patch("app.whatsapp.agent.process_intake_message", return_value={
                "draft": {"draft_id": "DRF-REAL-OPEN", "category": "Water Supply", "location": "Shivaji Nagar, Nanded", "can_submit": False},
            }) as mock_intake:
                await handle_whatsapp_webhook(db, _text_webhook("WA-NEW-3", "File new gravaince"), client=fake_wa)
                assert mock_intake.call_args.kwargs["text"] == "No water supply in Shivaji Nagar Nanded for 3 days"
            assert "Using your earlier message" in fake_wa.sent[-1][1]

    asyncio.run(_run())
