"""Conversational WhatsApp AI Grievance Agent reusing all 6 Voice2Fix agents.

Supports:
  - Saved mobile profile lookup (prioritizing real Voice2Fix mobile-app citizen accounts
    so drafts, tickets, attachments, and chat history sync both ways on WhatsApp + App).
  - Text, voice notes (Groq Whisper + Silero ONNX VAD + draft-aware domain prompt),
    evidence photos (EXIF stripped + vision note), and GPS location pins (Nanded taluka).
  - Explicit pending-action state machine fixing all 5 draft options:
    1 Confirm & Submit · 2 Edit Draft · 3 Change Location · 4 Polish · 5 Cancel.
  - Exact-once message dedupe in MongoDB collection `whatsapp_processed_messages`.
"""

from __future__ import annotations

import logging
import re
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from app.agents.intake.agent import (
    cancel_draft,
    confirm_draft_and_run_pipeline,
    patch_draft_by_instruction,
    polish_text_for_draft,
    process_intake_message,
    serialize_draft,
)
from app.agents.intake.draft_commands import is_new_grievance_command
from app.agents.rag import index_attachment
from app.core.audit import log_ai_audit, log_human_audit
from app.core.config import get_settings
from app.core.llm import get_llm_client
from app.core.media import MediaValidationError, store_media_attachment
from app.services.civic_vision import analyze_civic_photo
from app.core.mongo import get_mongo_database
from app.core.mongo_orm import DuplicateRecordError, Session
from app.core.security import hash_password
from app.db.models import (
    Attachment,
    CategoryMaster,
    ChatSession,
    ChatSessionMessage,
    Draft,
    Ticket,
    TicketTimeline,
    User,
)
from app.services.dataset_rag import retrieve_category_candidates
from app.services.ai_security import analyze_and_guard_input, link_security_event
from app.voice.stt.groq import AudioValidationError, GroqWhisperSTT, STTUnavailableError
from app.whatsapp.client import GreenApiClient
from app.whatsapp.civic_dialogue import handle_civic_dialogue
from app.whatsapp.orchestrator_hook import _last_pending_state, format_multi_dept_tracking, try_handle_multi_dept_message
from app.whatsapp.config import (
    mask_chat_id,
    nearest_nanded_taluka,
    normalize_phone_digits,
    phone_variants,
    to_chat_id,
)
from app.whatsapp.formatter import (
    format_draft_card,
    format_edit_prompt,
    format_history_list,
    format_location_prompt,
    format_quick_menu_footer,
    format_status_notification,
    format_submission_card,
    format_ticket_details,
    format_welcome,
)

logger = logging.getLogger("voice2fix.whatsapp.agent")

_DEDUPE_COLLECTION = "whatsapp_processed_messages"
_CLOSED_DRAFT_STATUSES = frozenset({"SUBMITTED", "CANCELLED", "CONFIRMED"})

_GRV_RE = re.compile(r"\b(?:GRV[-\s]?)?(\d{8})[-\s]?(\d{4})\b|\b(GRV-\d{4}-\d{3,6})\b", re.IGNORECASE)
_SHORT_TAIL_RE = re.compile(r"^#?(\d{4})$")
_HISTORY_INDEX_RE = re.compile(r"^#?([1-9]\d?)$")
_GREETING_RE = re.compile(
    r"^(hi|hello|hey|namaskar|namaste|help|menu|main\s+menu|start|home|options|profile|me|नमस्कार|नमस्ते|हॅलो|हेलो|मदत|मदद|मेनू|मुख्य\s+मेनू)[!.?\s]*$",
    re.IGNORECASE,
)
_NEW_SHORT_RE = re.compile(r"^(new|file\s+new|create\s+new|नवीन|नई)[!.?\s]*$", re.IGNORECASE)
_CANCEL_ANY_RE = re.compile(r"^(cancel|exit|quit|reset|रद्द|रद्द\s*करा|रद्द\s*करें)[!.?\s]*$", re.IGNORECASE)
_CIVIC_ACTION_VERB_RE = re.compile(
    r"\b(dispute|reopen|confirm\s+(?:the\s+)?(?:resolution|fix)|problem\s+(?:is\s+)?fixed|issue\s+(?:is\s+)?resolved|"
    r"escalat(?:e|ion)|rate|rating|feedback)\b|पुन्हा\s+उघड|समस्या\s+सुटली|समस्या\s+हल|वरिष्ठ|अभिप्राय|रेटिंग",
    re.IGNORECASE,
)
_SHOW_DRAFT_RE = re.compile(r"^(draft|show\s+draft|my\s+draft|resume\s+draft|review(\s+draft)?|मसुदा|ड्राफ्ट)[!.?\s]*$", re.IGNORECASE)
_HISTORY_RE = re.compile(
    r"^(0|0️⃣|history|my\s+(grievances?|complaints?|tickets?|history)|show\s+(my\s+)?(grievance\s+)?history|"
    r"माझी\s+तक्रार|माझा\s+इतिहास|तक्रार\s+इतिहास|इतिहास|मेरी\s+शिकायत|शिकायत\s+इतिहास)[!.?\s]*$",
    re.IGNORECASE,
)
_SUBMIT_RE = re.compile(
    r"^(1|1️⃣|confirm(\s*&\s*|\s+and\s+)?submit|submit(\s+(draft|it|this|complaint|grievance))?|yes,?\s*submit|"
    r"सबमिट\s*करा|पुष्टी\s*करा|तक्रार\s*नोंदवा|सबमिट\s*करें|दर्ज\s*करें)[!.?\s]*$",
    re.IGNORECASE,
)
_EDIT_RE = re.compile(
    r"^(2|2️⃣|edit(\s+draft)?|modify(\s+draft)?|update\s+draft|संपादित\s*करा|बदल\s*करा|संपादित\s*करें)[!.?\s]*$",
    re.IGNORECASE,
)
_LOCATION_RE = re.compile(
    r"^(3|3️⃣|change\s+location|update\s+location|edit\s+location|location|स्थान\s*बदला|ठिकाण\s*बदला|जगह\s*बदलें)[!.?\s]*$",
    re.IGNORECASE,
)
_POLISH_RE = re.compile(
    r"^(4|4️⃣|polish(\s+description)?|improve(\s+description)?|सुधारणा|पॉलिश)[!.?\s]*$",
    re.IGNORECASE,
)
_CANCEL_RE = re.compile(
    r"^(5|5️⃣|cancel(\s+draft)?|discard(\s+draft)?|रद्द\s*करा|रद्द\s*करें)[!.?\s]*$",
    re.IGNORECASE,
)
_BARE_YES_RE = re.compile(r"^(yes|yep|yeah|ok|okay|sure|confirm|हो|होय|ठीक\s*आहे|हाँ|हां|जी)[!.?\s]*$", re.IGNORECASE)
_BARE_NO_RE = re.compile(r"^(no|nope|not\s+now|नाही|नको|नहीं)[!.?\s]*$", re.IGNORECASE)


_dedupe_indexed_clients: set[int] = set()
_wa_user_cache: dict[tuple[int, str], tuple[float, str, bool]] = {}


def _mark_message_seen(id_message: str) -> bool:
    """Atomically claim idMessage in MongoDB; returns False if already processed."""
    clean = (id_message or "").strip()
    if not clean:
        return True
    mongo_db = get_mongo_database()
    if mongo_db is None:
        return True
    coll = mongo_db[_DEDUPE_COLLECTION]
    client_key = id(getattr(mongo_db, "client", mongo_db))
    if client_key not in _dedupe_indexed_clients:
        try:
            coll.create_index("expires_at", expireAfterSeconds=0)
            _dedupe_indexed_clients.add(client_key)
        except Exception:
            pass
    try:
        coll.insert_one({
            "_id": clean,
            "created_at": datetime.now(timezone.utc),
            "expires_at": datetime.now(timezone.utc) + timedelta(days=7),
        })
        return True
    except Exception as exc:
        if "DuplicateKey" in type(exc).__name__ or "E11000" in str(exc):
            return False
        logger.debug("WhatsApp dedupe write skipped (%s)", type(exc).__name__)
        return True


def _format_phone_display(digits: str) -> str:
    if len(digits) == 12 and digits.startswith("91"):
        return f"+91 {digits[2:7]} {digits[7:]}"
    return f"+{digits}" if digits else ""


def resolve_or_create_whatsapp_user(
    db: Session,
    *,
    chat_id: str,
    sender_name: str | None = None,
) -> tuple[User, bool]:
    """Resolve incoming WhatsApp number to the real saved citizen account when available."""
    digits = normalize_phone_digits(chat_id)
    last10 = digits[-10:] if len(digits) >= 10 else digits
    use_cache = get_settings().app_env != "test"
    cache_key = (id(getattr(db, "client", db)), digits)
    now_mono = time.monotonic()
    if use_cache and digits:
        cached = _wa_user_cache.get(cache_key)
        if cached is not None and cached[0] > now_mono:
            cached_user = db.get(User, cached[1])
            if cached_user is not None and bool(getattr(cached_user, "is_active", True)) and cached_user.role == "citizen":
                return cached_user, cached[2]
            _wa_user_cache.pop(cache_key, None)

    variants = phone_variants(chat_id)
    citizens = db.query(User).filter(User.role == "citizen", User.mobile_number.in_(variants)).all() if variants else []
    exact_registered: list[User] = []
    exact_wa: list[User] = []
    for u in citizens:
        if not bool(getattr(u, "is_active", True)):
            continue
        if str(u.user_id).startswith("USR-WA-") or str(u.email).endswith(".voice2fix.local"):
            exact_wa.append(u)
        else:
            exact_registered.append(u)

    if not exact_registered and not exact_wa:
        # Fallback for irregularly formatted numbers (spaces/dashes) stored in Atlas.
        for u in db.query(User).filter(User.role == "citizen").all():
            if not bool(getattr(u, "is_active", True)):
                continue
            u_digits = normalize_phone_digits(u.mobile_number)
            if not u_digits:
                continue
            if u_digits == digits or (len(last10) == 10 and u_digits[-10:] == last10):
                if str(u.user_id).startswith("USR-WA-") or str(u.email).endswith(".voice2fix.local"):
                    exact_wa.append(u)
                else:
                    exact_registered.append(u)

    if exact_registered:
        chosen = exact_registered[0]
        ch = dict(chosen.channels_json or {})
        if not ch.get("whatsapp"):
            ch["whatsapp"] = True
            chosen.channels_json = ch
            db.commit()
        if use_cache and digits:
            _wa_user_cache[cache_key] = (now_mono + 60.0, chosen.user_id, True)
        return chosen, True

    if exact_wa:
        chosen = exact_wa[0]
        clean_name = (sender_name or "").strip()[:80]
        if clean_name and str(chosen.full_name).startswith("WhatsApp Citizen"):
            chosen.full_name = clean_name
            db.commit()
        if use_cache and digits:
            _wa_user_cache[cache_key] = (now_mono + 60.0, chosen.user_id, False)
        return chosen, False

    synth_email = f"wa.{digits}@whatsapp.voice2fix.local"
    existing_email = db.query(User).filter(User.email == synth_email).first()
    if existing_email is not None:
        return existing_email, False

    display_name = (sender_name or "").strip()[:80] or f"WhatsApp Citizen ({last10[-4:]})"
    user_id = f"USR-WA-{last10}" if len(last10) == 10 else f"USR-WA-{uuid.uuid4().hex[:10].upper()}"
    user = User(
        user_id=user_id,
        full_name=display_name,
        email=synth_email,
        mobile_number=digits,
        password_hash=hash_password(secrets.token_urlsafe(24)),
        role="citizen",
        pseudonym=f"WA-{uuid.uuid4().hex[:8].upper()}",
        preferred_language="en",
        channels_json={
            "in_app": True,
            "push": True,
            "email": False,
            "whatsapp": True,
            "quiet_hours": {"enabled": False, "start": "22:00", "end": "07:00"},
        },
        is_active=True,
    )
    try:
        db.add(user)
        db.commit()
        db.refresh(user)
        return user, False
    except DuplicateRecordError:
        db.rollback()
        existing = db.query(User).filter(User.user_id == user_id).first() or db.query(User).filter(User.email == synth_email).first()
        return existing, False  # type: ignore[return-value]


def _ensure_wa_session(db: Session, user: User, chat_id: str) -> ChatSession:
    digits = normalize_phone_digits(chat_id)
    session_id = f"SES-WA-{digits[-10:]}"
    sess = db.get(ChatSession, session_id)
    if sess is not None:
        if sess.user_id != user.user_id and str(sess.user_id).startswith("USR-WA-"):
            sess.user_id = user.user_id
            db.commit()
        return sess
    sess = ChatSession(session_id=session_id, user_id=user.user_id, title="WhatsApp Assistant")
    try:
        db.add(sess)
        db.commit()
        db.refresh(sess)
        return sess
    except DuplicateRecordError:
        db.rollback()
        existing = db.get(ChatSession, session_id)
        if existing is not None:
            return existing
        raise


def _open_drafts_for_user(db: Session, user_id: str) -> list[Draft]:
    rows = (
        db.query(Draft)
        .filter(Draft.user_id == user_id, Draft.status.notin_(tuple(_CLOSED_DRAFT_STATUSES)))
        .order_by(Draft.updated_at.desc())
        .all()
    )
    return [d for d in rows if str(d.status or "").strip().upper() not in _CLOSED_DRAFT_STATUSES]


def _pick_latest_open_draft(open_drafts: list[Draft], wa_session_id: str) -> tuple[Draft | None, str | None]:
    for d in open_drafts:
        if d.session_id == wa_session_id:
            return d, "whatsapp"
    if open_drafts:
        return open_drafts[0], "mobile"
    return None, None


def _latest_open_draft(db: Session, user_id: str, wa_session_id: str) -> tuple[Draft | None, str | None]:
    """Return (draft, source) checking WhatsApp session first, then synced mobile-app drafts."""
    return _pick_latest_open_draft(_open_drafts_for_user(db, user_id), wa_session_id)


def _get_pending_action(draft: Draft | None) -> str | None:
    if draft is None:
        return None
    val = (draft.payload_json or {}).get("whatsapp_pending_action")
    return str(val).strip().lower() if val else None


def _set_pending_action(db: Session, draft: Draft, action: str | None) -> None:
    payload = dict(draft.payload_json or {})
    if action:
        payload["whatsapp_pending_action"] = action
    else:
        payload.pop("whatsapp_pending_action", None)
    draft.payload_json = payload
    db.commit()


def _profile_summary(
    db: Session,
    user: User,
    chat_id: str,
    is_registered: bool,
    *,
    open_draft_count: int | None = None,
) -> dict[str, Any]:
    digits = normalize_phone_digits(chat_id or user.mobile_number)
    ticket_count = db.query(Ticket).filter(Ticket.user_id == user.user_id).count()
    draft_cnt = open_draft_count if open_draft_count is not None else len(_open_drafts_for_user(db, user.user_id))
    return {
        "is_registered_profile": is_registered,
        "full_name": user.full_name,
        "phone_display": _format_phone_display(digits),
        "email": user.email,
        "ticket_count": ticket_count,
        "open_draft_count": draft_cnt,
    }


def _persist_turn(
    db: Session,
    *,
    session: ChatSession,
    user_text: str,
    bot_text: str,
    source_mode: str = "TEXT",
    meta: dict[str, Any] | None = None,
) -> None:
    try:
        latest = (
            db.query(ChatSessionMessage)
            .filter(ChatSessionMessage.session_id == session.session_id)
            .order_by(ChatSessionMessage.created_at.desc())
            .first()
        )
        message_at = datetime.now(timezone.utc)
        message_at = message_at.replace(microsecond=(message_at.microsecond // 1000) * 1000)
        if latest is not None and latest.created_at is not None:
            latest_at = latest.created_at
            if latest_at.tzinfo is None:
                latest_at = latest_at.replace(tzinfo=timezone.utc)
            else:
                latest_at = latest_at.astimezone(timezone.utc)
            if message_at <= latest_at:
                message_at = latest_at + timedelta(milliseconds=1)
        db.add(ChatSessionMessage(
            message_id=f"MSG-{uuid.uuid4().hex}",
            session_id=session.session_id,
            sender="citizen",
            kind="text",
            content=user_text[:4000],
            metadata_json={"channel": "whatsapp", "source_mode": source_mode},
            created_at=message_at,
        ))
        db.add(ChatSessionMessage(
            message_id=f"MSG-{uuid.uuid4().hex}",
            session_id=session.session_id,
            sender="assistant",
            kind="text",
            content=bot_text[:4000],
            metadata_json={"channel": "whatsapp", **(meta or {})},
            created_at=message_at + timedelta(milliseconds=1),
        ))
        session.updated_at = datetime.now(timezone.utc)
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.debug("WhatsApp session persistence skipped (%s)", type(exc).__name__)


def _draft_card_for_lang(db: Session, draft: Draft, lang: str, draft_source: str | None) -> str:
    label = "Synced from Mobile App" if draft_source == "mobile" else None
    return format_draft_card(serialize_draft(db, draft), lang, source_label=label)


def _extract_incoming(payload: dict[str, Any]) -> dict[str, Any] | None:
    if not isinstance(payload, dict):
        return None
    if payload.get("typeWebhook") != "incomingMessageReceived":
        return None
    sender_data = payload.get("senderData") or {}
    chat_id = to_chat_id(sender_data.get("chatId") or sender_data.get("sender"))
    if not chat_id:
        return None
    msg_data = payload.get("messageData") or {}
    msg_type = str(msg_data.get("typeMessage") or "")
    out: dict[str, Any] = {
        "chat_id": chat_id,
        "id_message": str(payload.get("idMessage") or ""),
        "sender_name": str(sender_data.get("senderName") or sender_data.get("senderContactName") or "").strip(),
        "type": msg_type,
        "text": "",
        "file_url": "",
        "mime_type": "",
        "file_name": "",
        "latitude": None,
        "longitude": None,
        "location_name": "",
        "location_address": "",
    }
    if msg_type == "textMessage":
        out["text"] = str((msg_data.get("textMessageData") or {}).get("textMessage") or "").strip()
    elif msg_type == "extendedTextMessage":
        out["text"] = str((msg_data.get("extendedTextMessageData") or {}).get("text") or "").strip()
    elif msg_type == "quotedMessage":
        out["text"] = str((msg_data.get("extendedTextMessageData") or {}).get("text") or "").strip()
    elif msg_type in {"buttonsResponseMessage", "templateButtonReplyMessage", "listResponseMessage", "interactiveButtonsResponse"}:
        bd = msg_data.get(f"{msg_type}Data") or msg_data.get("buttonsResponseMessage") or {}
        out["text"] = str(bd.get("selectedButtonText") or bd.get("selectedDisplayText") or bd.get("title") or bd.get("selectedButtonId") or "").strip()
    elif msg_type == "audioMessage":
        fd = msg_data.get("fileMessageData") or {}
        out["file_url"] = str(fd.get("downloadUrl") or "")
        out["mime_type"] = str(fd.get("mimeType") or "audio/ogg")
        out["file_name"] = str(fd.get("fileName") or "voice.ogg")
    elif msg_type == "imageMessage":
        fd = msg_data.get("fileMessageData") or {}
        out["file_url"] = str(fd.get("downloadUrl") or "")
        out["mime_type"] = str(fd.get("mimeType") or "image/jpeg")
        out["file_name"] = str(fd.get("fileName") or "evidence.jpg")
        out["text"] = str(fd.get("caption") or "").strip()
    elif msg_type == "locationMessage":
        ld = msg_data.get("locationMessageData") or {}
        out["latitude"] = ld.get("latitude")
        out["longitude"] = ld.get("longitude")
        out["location_name"] = str(ld.get("nameLocation") or "").strip()
        out["location_address"] = str(ld.get("address") or "").strip()
    return out


async def _handle_voice_note(
    db: Session,
    client: GreenApiClient,
    incoming: dict[str, Any],
    *,
    draft: Draft | None = None,
) -> tuple[str | None, str | None, bool, str | None]:
    """Download & transcribe WhatsApp voice note with Silero ONNX VAD + whisper-large-v3."""
    if not incoming.get("file_url"):
        return None, None, False, "Could not access that voice note. Please resend it or type your message."
    try:
        audio_bytes, _ct = client.download_file(incoming["file_url"])
        hints: list[str] = []
        if draft is not None:
            for item in (draft.category, draft.subcategory, draft.broad_location_locality, draft.broad_location_taluka):
                val = str(item or "").strip()
                if val and val not in hints:
                    hints.append(val)
        hint_text = ", ".join(hints)[:120]
        stt = GroqWhisperSTT(db=db)
        hyp = await stt.transcribe_utterance(
            audio_bytes,
            filename=incoming.get("file_name") or "voice.ogg",
            language="auto",
            hint_text=hint_text,
            mode="accuracy",
            preprocess=True,
        )
        if hyp.error or not hyp.text.strip():
            return None, hyp.language, False, "I could not clearly hear that voice note. Please speak closer to the mic or type your message."
        return hyp.text.strip(), hyp.language, bool(hyp.needs_clarification), None
    except (AudioValidationError, ValueError):
        return None, None, False, "That voice note format or length is unsupported (max 25s). Please resend a shorter note or type."
    except (STTUnavailableError, TimeoutError):
        return None, None, False, "Voice transcription is temporarily busy. Please type your message or resend shortly."


def _handle_image_evidence(
    db: Session,
    client: GreenApiClient,
    user: User,
    session: ChatSession,
    draft: Draft | None,
    draft_source: str | None,
    incoming: dict[str, Any],
) -> str:
    caption = incoming.get("text") or ""
    if draft is None and caption:
        process_intake_message(
            db, user=user, text=caption, session_id=session.session_id, source_mode="TEXT",
        )
        draft, draft_source = _latest_open_draft(db, user.user_id, session.session_id)

    if draft is None:
        return (
            "📷 I received your photo! First, please describe the civic issue "
            "(text or voice note + locality/taluka), then resend the photo to attach it as evidence."
        )
    if not incoming.get("file_url"):
        return "Could not download that photo. Please resend it."

    existing_cnt = db.query(Attachment).filter(Attachment.draft_id == draft.draft_id).count()
    if existing_cnt >= 3:
        return f"Maximum 3 photos are already attached to draft `{draft.draft_id}`.\n\n{_draft_card_for_lang(db, draft, draft.language or user.preferred_language, draft_source)}"

    try:
        raw_bytes, ct = client.download_file(incoming["file_url"], max_bytes=5 * 1024 * 1024)
        stored = store_media_attachment(
            db,
            raw_bytes=raw_bytes,
            original_filename=incoming.get("file_name") or "evidence.jpg",
            content_type=ct or incoming.get("mime_type") or "image/jpeg",
            uploaded_by=user.user_id,
            draft_id=draft.draft_id,
            commit=False,
        )
        att = db.get(Attachment, stored["att_id"])
        if att is not None:
            ai_note = analyze_civic_photo(
                db,
                att,
                draft_context=draft.description_en or draft.description or caption,
                original_image_bytes=raw_bytes,
                location_context={
                    "location_id": str(draft.location_id or ""),
                    "taluka": str(draft.broad_location_taluka or ""),
                    "locality": str(draft.broad_location_locality or ""),
                },
            )
            att.vision_note_json = ai_note
            att.contains_faces = bool((att.privacy_redaction_json or {}).get("faces_blurred")) or bool(
                ai_note.get("contains_faces", False)
            )
            log_ai_audit(
                db,
                agent="intake",
                model=str(ai_note.get("model") or "vision-fallback"),
                confidence=float(ai_note.get("confidence", 0.5)),
                reasoning=f"WhatsApp photo note (unverified) for {att.att_id}",
                action="IMAGE_ANALYSED",
                output_ref=f"attachments/{att.att_id}",
                trace_id=draft.trace_id,
            )
            index_attachment(
                db, att, category=draft.category or "", subcategory=draft.subcategory or "",
                restricted=bool(draft.is_possibly_sensitive), trace_id=draft.trace_id,
            )
        draft.missing_details_json = [m for m in (draft.missing_details_json or []) if m != "photo_optional"]
        log_human_audit(
            db, actor="CITIZEN", actor_id=user.user_id, action="IMAGE_ATTACHED",
            reasoning=f"Attached WhatsApp photo {stored['att_id']} to draft {draft.draft_id}.",
            output_ref=f"attachments/{stored['att_id']}", trace_id=draft.trace_id, commit=True,
        )
        card = _draft_card_for_lang(db, draft, draft.language or user.preferred_language, draft_source)
        return f"📷 Evidence photo attached (EXIF stripped, synced with mobile app).\n\n{card}"
    except (MediaValidationError, ValueError) as exc:
        return f"Could not attach photo: {exc}"


def _rag_category_hint(db: Session, text: str) -> str | None:
    """Use Qdrant vector DB taxonomy retrieval to enrich patch/clarification feedback."""
    try:
        hits = retrieve_category_candidates(db, text, text, limit=2)
        if hits and float(hits[0].get("fused_score") or 0) >= 0.45:
            top = hits[0]
            cat = str(top.get("category") or "").strip()
            sub = str(top.get("subcategory") or "").strip()
            return f"{cat} · {sub}" if sub else cat
    except Exception:
        pass
    return None


def _recent_unfiled_citizen_issue(db: Session, session_id: str) -> str | None:
    """Find a recent real civic description already sent in this WhatsApp chat before 'file new grievance'."""
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=20)
    rows = (
        db.query(ChatSessionMessage)
        .filter(ChatSessionMessage.session_id == session_id, ChatSessionMessage.sender == "citizen")
        .order_by(ChatSessionMessage.created_at.desc())
        .limit(8)
        .all()
    )
    for row in rows:
        created = row.created_at
        if isinstance(created, datetime):
            aware = created if created.tzinfo is not None else created.replace(tzinfo=timezone.utc)
            if aware < cutoff:
                continue
        txt = str(row.content or "").strip()
        if len(txt) < 12 or txt.startswith("["):
            continue
        if (
            _GREETING_RE.match(txt)
            or _HISTORY_RE.match(txt)
            or _SHOW_DRAFT_RE.match(txt)
            or _GRV_RE.search(txt)
            or _SUBMIT_RE.match(txt)
            or _EDIT_RE.match(txt)
            or _LOCATION_RE.match(txt)
            or _POLISH_RE.match(txt)
            or _CANCEL_RE.match(txt)
            or _BARE_YES_RE.match(txt)
            or _BARE_NO_RE.match(txt)
            or is_new_grievance_command(txt)
        ):
            continue
        return txt
    return None


def _last_assistant_meta(db: Session, session_id: str) -> dict[str, Any]:
    row = (
        db.query(ChatSessionMessage)
        .filter(ChatSessionMessage.session_id == session_id, ChatSessionMessage.sender == "assistant")
        .order_by(ChatSessionMessage.created_at.desc())
        .first()
    )
    return dict(getattr(row, "metadata_json", None) or {})


def _normalize_grv_id(text: str) -> str | None:
    m = _GRV_RE.search(text or "")
    if not m:
        return None
    if m.group(1) and m.group(2):
        return f"GRV-{m.group(1)}-{m.group(2)}"
    if m.group(3):
        return m.group(3).upper()
    return None


def _normalize_grv_mentions(text: str) -> str:
    def _repl(m: re.Match[str]) -> str:
        if m.group(1) and m.group(2):
            return f"GRV-{m.group(1)}-{m.group(2)}"
        return m.group(0).upper()
    return _GRV_RE.sub(_repl, text or "")


def _resolve_ticket_lookup(
    db: Session,
    *,
    user_id: str,
    session_id: str,
    text: str,
) -> tuple[Ticket | None, str | None]:
    """Resolve full GRV-..., short YYYYMMDD-NNNN, 4-digit suffix, or history index #N."""
    raw = (text or "").strip()
    norm_id = _normalize_grv_id(raw)
    if norm_id:
        return (
            db.query(Ticket).filter(Ticket.ticket_id == norm_id, Ticket.user_id == user_id).first(),
            norm_id,
        )
    tail_m = _SHORT_TAIL_RE.match(raw)
    if tail_m:
        suffix = f"-{tail_m.group(1)}"
        matches = [
            t
            for t in db.query(Ticket).filter(Ticket.user_id == user_id).order_by(Ticket.created_at.desc()).all()
            if str(t.ticket_id or "").upper().endswith(suffix)
        ]
        if len(matches) == 1:
            return matches[0], matches[0].ticket_id
        if len(matches) > 1:
            return None, f"MULTIPLE:{tail_m.group(1)}"
        return None, tail_m.group(1)
    idx_m = _HISTORY_INDEX_RE.match(raw)
    if idx_m:
        last_meta = _last_assistant_meta(db, session_id)
        if last_meta.get("screen") == "history":
            hist_ids = list(last_meta.get("history_ticket_ids") or [])
            idx = int(idx_m.group(1))
            if 1 <= idx <= len(hist_ids):
                tid = str(hist_ids[idx - 1])
                return (
                    db.query(Ticket).filter(Ticket.ticket_id == tid, Ticket.user_id == user_id).first(),
                    tid,
                )
    return None, None


def _ask_what_grievance(lang: str) -> str:
    lk = lang if lang in {"en", "hi", "mr"} else "en"
    body = {
        "mr": (
            "📝 *नवीन तक्रार नोंदवायची आहे का?*\n"
            "कृपया तुम्हाला कोणती समस्या नोंदवायची आहे ते *मजकूर* किंवा *व्हॉइस नोट* मध्ये पाठवा:\n"
            "• उदा. _\"शिवाजी नगर, नांदेड येथे ३ दिवसांपासून पाणी येत नाही, २५ लोक प्रभावित आहेत\"_\n"
            "• तुम्ही *Location Pin* (📎 → Location) आणि *फोटो* देखील पाठवू शकता."
        ),
        "hi": (
            "📝 *नई शिकायत दर्ज करनी है?*\n"
            "कृपया अपनी समस्या *टेक्स्ट* या *वॉइस नोट* में लिखकर/बोलकर भेजें:\n"
            "• उदाहरण: _\"शिवाजी नगर, नांदेड़ में 3 दिनों से पानी नहीं आ रहा है, 25 लोग प्रभावित हैं\"_\n"
            "• आप *Location Pin* (📎 → Location) और *फोटो* भी भेज सकते हैं।"
        ),
        "en": (
            "📝 *What grievance would you like to file?*\n"
            "Please describe your civic issue by *text* or *voice note* — include the problem, location (locality/taluka), and duration:\n"
            "• e.g. _\"No water supply in Shivaji Nagar, Nanded for 3 days, affecting 25 people\"_\n"
            "• You can also share a 📍 *Location Pin* (📎 → Location) and optional *photo*."
        ),
    }[lk]
    return f"{body}\n{format_quick_menu_footer(lk)}"


def _reply_lang_for(draft: Draft | None, user: User) -> str:
    d_lang = str(draft.language or "").strip().lower() if draft is not None else ""
    if d_lang in {"en", "hi", "mr"}:
        return d_lang
    u_lang = str(user.preferred_language or "").strip().lower()
    return u_lang if u_lang in {"en", "hi", "mr"} else "en"


def _apply_pending_edit_or_location(
    db: Session,
    *,
    user: User,
    draft: Draft,
    draft_source: str | None,
    pending: str,
    text: str,
    source_mode: str,
    voice_prefix: str,
) -> tuple[str, dict[str, Any]]:
    lang = _reply_lang_for(draft, user)
    instruction = f"Update location to {text}" if pending == "change_location" else text
    patch_draft_by_instruction(db, user=user, draft=draft, instruction=instruction)
    db.refresh(draft)
    _set_pending_action(db, draft, None)
    if pending == "change_location":
        lead = {
            "mr": f"📍 ठिकाण अपडेट झाले: *{draft.location or text}*",
            "hi": f"📍 स्थान अपडेट हो गया: *{draft.location or text}*",
            "en": f"📍 Location updated: *{draft.location or text}*",
        }[lang]
    else:
        hint = _rag_category_hint(db, text) if source_mode in {"VOICE", "TEXT"} else None
        lead = {
            "mr": f"✅ मसुदा अपडेट झाला (v{draft.version}).",
            "hi": f"✅ ड्राफ्ट अपडेट हो गया (v{draft.version})।",
            "en": f"✅ Draft updated (v{draft.version}).",
        }[lang]
        if hint and hint.lower() not in f"{draft.category} {draft.subcategory}".lower():
            lead += f"\n_Vector match suggestion: {hint}_"
    card = _draft_card_for_lang(db, draft, lang, draft_source)
    return f"{voice_prefix}{lead}\n\n{card}", {"draft_id": draft.draft_id, "draft_action": pending}


async def handle_whatsapp_webhook(
    db: Session,
    payload: dict[str, Any],
    *,
    client: GreenApiClient | None = None,
    send_reply: bool = True,
) -> dict[str, Any]:
    """Process one Green API incoming webhook payload end-to-end and reply on WhatsApp."""
    incoming = _extract_incoming(payload)
    if incoming is None:
        return {"handled": False, "reason": "ignored_event_type"}

    if not _mark_message_seen(incoming["id_message"]):
        return {"handled": False, "reason": "duplicate_message"}

    wa = client or GreenApiClient()
    chat_id = incoming["chat_id"]
    user, is_registered = resolve_or_create_whatsapp_user(db, chat_id=chat_id, sender_name=incoming.get("sender_name"))
    session = _ensure_wa_session(db, user, chat_id)
    open_drafts = _open_drafts_for_user(db, user.user_id)
    draft, draft_source = _pick_latest_open_draft(open_drafts, session.session_id)
    open_draft_count = len(open_drafts)
    source_mode = "TEXT"
    lang_hint: str | None = None
    msg_type = incoming["type"]

    reply_text = ""
    meta: dict[str, Any] = {"msg_type": msg_type, "linked_profile": is_registered}
    reply_lang = _reply_lang_for(draft, user)

    if msg_type == "imageMessage":
        reply_text = _handle_image_evidence(db, wa, user, session, draft, draft_source, incoming)
        _persist_turn(db, session=session, user_text=incoming.get("text") or "[photo evidence]", bot_text=reply_text, meta=meta)
    elif msg_type == "locationMessage":
        lat, lng = incoming.get("latitude"), incoming.get("longitude")
        if isinstance(lat, (int, float)) and isinstance(lng, (int, float)):
            taluka, dist_km = nearest_nanded_taluka(float(lat), float(lng))
            parts = [p for p in (incoming.get("location_name"), incoming.get("location_address"), taluka) if p]
            loc_str = ", ".join(dict.fromkeys(parts)) or f"GPS ({lat:.5f}, {lng:.5f})"
            if draft is not None:
                p_json = dict(draft.payload_json or {})
                p_json["latitude"] = float(lat)
                p_json["longitude"] = float(lng)
                p_json["location_source"] = "whatsapp_gps"
                p_json.pop("whatsapp_pending_action", None)
                draft.payload_json = p_json
                db.commit()
                instruction = f"Update location to {loc_str}" + (f" (taluka {taluka})" if taluka else "")
                patch_draft_by_instruction(db, user=user, draft=draft, instruction=instruction)
                db.refresh(draft)
                dist_txt = f" (~{dist_km} km from {taluka})" if taluka and dist_km is not None else ""
                reply_text = f"📍 Location pin saved: *{loc_str}*{dist_txt}\n\n{_draft_card_for_lang(db, draft, _reply_lang_for(draft, user), draft_source)}"
                meta["draft_id"] = draft.draft_id
            else:
                reply_text = (
                    f"📍 Got your location: *{loc_str}*.\n"
                    "Now please describe the civic issue at this location (text or voice note)."
                )
        else:
            reply_text = "Could not read that location pin. Please resend a Location Pin or type your locality and taluka."
        _persist_turn(db, session=session, user_text="[location pin]", bot_text=reply_text, meta=meta)
    else:
        voice_prefix = ""
        if msg_type == "audioMessage":
            source_mode = "VOICE"
            transcript, detected_lang, needs_clar, err_msg = await _handle_voice_note(db, wa, incoming, draft=draft)
            if err_msg or not transcript:
                reply_text = err_msg or "Could not transcribe voice note."
                _persist_turn(db, session=session, user_text="[voice note]", bot_text=reply_text, source_mode="VOICE", meta=meta)
                send_res: dict[str, Any] = {"ok": False}
                if send_reply:
                    send_res = wa.send_message(chat_id, reply_text, quoted_message_id=incoming["id_message"] or None)
                return {"handled": True, "reply_sent": bool(send_res.get("ok")), "chat_id_masked": mask_chat_id(chat_id), "reply": reply_text}
            if needs_clar:
                reply_text = (
                    f"🎙️ *Heard:* _{transcript}_\n\n"
                    "I wasn't fully sure about that recording. Please resend a clearer voice note or type your message."
                )
                _persist_turn(db, session=session, user_text=transcript, bot_text=reply_text, source_mode="VOICE", meta=meta)
                send_res = {"ok": False}
                if send_reply:
                    send_res = wa.send_message(chat_id, reply_text, quoted_message_id=incoming["id_message"] or None)
                return {"handled": True, "reply_sent": bool(send_res.get("ok")), "chat_id_masked": mask_chat_id(chat_id), "reply": reply_text}
            text = transcript
            lang_hint = detected_lang if detected_lang in {"mr", "hi", "en"} else None
            voice_prefix = f"🎙️ *Heard:* _{text}_\n\n"
        else:
            text = incoming.get("text") or ""

        pending = _get_pending_action(draft)
        security_notice = ""
        sec_res = None
        is_exact_nav = bool(text) and pending is None and any(
            pat.match(text)
            for pat in (
                _GREETING_RE,
                _HISTORY_RE,
                _SHOW_DRAFT_RE,
                _NEW_SHORT_RE,
                _CANCEL_ANY_RE,
                _SUBMIT_RE,
                _EDIT_RE,
                _LOCATION_RE,
                _POLISH_RE,
                _CANCEL_RE,
                _BARE_YES_RE,
                _BARE_NO_RE,
                _SHORT_TAIL_RE,
                _HISTORY_INDEX_RE,
            )
        )
        if text and not is_exact_nav:
            sec_res = analyze_and_guard_input(
                db,
                text=text,
                source="whatsapp",
                user_id=user.user_id,
                authenticated_role=user.role,
                grievance_id=None,
                draft_id=draft.draft_id if draft else None,
                lang=lang_hint or reply_lang,
                is_sandbox=False,
                persist=True,
                persist_clean=False,
                include_category=False,
            )
            if sec_res.get("prompt_injection_detected"):
                meta["security_event_id"] = sec_res.get("event_id")
                meta["blocked_actions"] = list(sec_res.get("blocked_actions") or [])
                security_notice = str(sec_res.get("citizen_notice") or "").strip()
                genuine_clean = str(sec_res.get("genuine_grievance") or "").strip()
                if not genuine_clean:
                    reply_text = (
                        f"{voice_prefix}{security_notice or 'I cannot process unauthorized instructions.'}\n\n"
                        f"{_ask_what_grievance(reply_lang)}"
                    ).strip()
                    send_res: dict[str, Any] = {"ok": False}
                    if send_reply and reply_text:
                        send_res = wa.send_message(chat_id, reply_text, quoted_message_id=incoming["id_message"] or None)
                    _persist_turn(db, session=session, user_text=text, bot_text=reply_text, source_mode=source_mode, meta=meta)
                    return {
                        "handled": True,
                        "reply_sent": bool(send_res.get("ok")),
                        "chat_id_masked": mask_chat_id(chat_id),
                        "user_id": user.user_id,
                        "linked_profile": is_registered,
                        "security_event_id": sec_res.get("event_id"),
                        "blocked_actions": list(sec_res.get("blocked_actions") or []),
                        "reply": reply_text,
                    }
                text = genuine_clean
                voice_prefix = f"{voice_prefix}{security_notice}\n\n"

        # Existing draft controls retain precedence over case conversations.
        draft_control = draft is not None and any(
            pattern.match(text) for pattern in (
                _SHOW_DRAFT_RE, _SUBMIT_RE, _EDIT_RE, _LOCATION_RE,
                _POLISH_RE, _CANCEL_RE, _BARE_YES_RE, _BARE_NO_RE,
            )
        )
        multi_dept_pending = _last_pending_state(db, session.session_id) if draft is None else None
        is_short_tail_only = bool(text) and bool(_SHORT_TAIL_RE.match(text)) and not _GRV_RE.search(text)
        # Normalize short grievance numbers (e.g. "20261229-0002") for action commands.
        normalized_for_civic = _normalize_grv_mentions(text) if text else text
        ticket_lookup_match, ticket_lookup_ref = (
            _resolve_ticket_lookup(db, user_id=user.user_id, session_id=session.session_id, text=text)
            if (
                text
                and pending is None
                and not draft_control
                and not (multi_dept_pending is not None and is_short_tail_only)
                and not _CIVIC_ACTION_VERB_RE.search(text)
                and not _HISTORY_RE.match(text)
                and not _GREETING_RE.match(text)
            )
            else (None, None)
        )
        # Existing draft controls, greetings, and explicit ticket detail lookups retain precedence.
        civic_reply = None
        if (
            text
            and pending is None
            and not draft_control
            and not _GREETING_RE.match(text)
            and not _HISTORY_RE.match(text)
            and not _SHOW_DRAFT_RE.match(text)
            and ticket_lookup_ref is None
            and not _NEW_SHORT_RE.match(text)
            and not _CANCEL_ANY_RE.match(text)
        ):
            civic_reply = handle_civic_dialogue(db, user, session, normalized_for_civic, lang_hint or reply_lang)

        if civic_reply is not None:
            reply_text, civic_meta = civic_reply
            if voice_prefix:
                reply_text = f"{voice_prefix}{reply_text}".strip()
            meta.update(civic_meta)
        elif not text or _GREETING_RE.match(text):
            prof = _profile_summary(db, user, chat_id, is_registered, open_draft_count=open_draft_count)
            reply_text = format_welcome(
                reply_lang,
                profile=prof,
                open_draft_id=draft.draft_id if draft else None,
                open_draft_source=draft_source,
            )
            meta["screen"] = "menu"
        elif ticket_lookup_ref is not None:
            if ticket_lookup_ref.startswith("MULTIPLE:"):
                suffix = ticket_lookup_ref.split(":", 1)[1]
                reply_text = (
                    f"More than one grievance ends with *{suffix}*. Please reply with the full number "
                    f"(e.g. *20261229-{suffix}*) or reply *0* to choose from your numbered history.\n"
                    f"{format_quick_menu_footer(reply_lang, has_open_draft=draft is not None)}"
                )
            elif ticket_lookup_match is None:
                reply_text = (
                    f"I couldn't find grievance *{ticket_lookup_ref}* under your account.\n"
                    f"{format_quick_menu_footer(reply_lang, has_open_draft=draft is not None)}"
                )
            else:
                timeline = (
                    db.query(TicketTimeline)
                    .filter(TicketTimeline.ticket_id == ticket_lookup_match.ticket_id)
                    .order_by(TicketTimeline.created_at.desc())
                    .all()
                )
                reply_text = format_ticket_details(
                    ticket_lookup_match,
                    timeline,
                    reply_lang,
                    has_open_draft=draft is not None,
                )
                if getattr(ticket_lookup_match, "grievance_type", None) == "MULTI_DEPARTMENT":
                    orch_section = format_multi_dept_tracking(db, ticket_lookup_match)
                    if orch_section:
                        reply_text = f"{reply_text}\n\n{orch_section}"
                meta["ticket_id"] = ticket_lookup_match.ticket_id
                meta["screen"] = "ticket_detail"
        elif _HISTORY_RE.match(text):
            tickets = db.query(Ticket).filter(Ticket.user_id == user.user_id).order_by(Ticket.created_at.desc()).all()
            reply_text = format_history_list(tickets, reply_lang, has_open_draft=draft is not None)
            meta["screen"] = "history"
            meta["history_ticket_ids"] = [t.ticket_id for t in tickets[:10]]
        elif is_new_grievance_command(text) or _NEW_SHORT_RE.match(text):
            if draft is not None and not is_new_grievance_command(draft.description or ""):
                lead = {
                    "mr": f"📝 तुमचा मसुदा `{draft.draft_id}` आधीच सक्रिय आहे.\nतो पुढे न्यायचा आहे का, की नवीन तक्रारीसाठी *5* पाठवून रद्द करायचा?",
                    "hi": f"📝 आपका ड्राफ्ट `{draft.draft_id}` पहले से खुला है।\nइसे जारी रखना है, या नई शिकायत के लिए *5* भेजकर रद्द करना है?",
                    "en": f"📝 You already have an active grievance draft (`{draft.draft_id}`).\nContinue with it below, or reply *5* to cancel it and start a new one.",
                }[reply_lang]
                reply_text = f"{voice_prefix}{lead}\n\n{_draft_card_for_lang(db, draft, reply_lang, draft_source)}"
                meta["draft_id"] = draft.draft_id
            else:
                prior_issue = _recent_unfiled_citizen_issue(db, session.session_id)
                if prior_issue:
                    res = process_intake_message(
                        db,
                        user=user,
                        text=prior_issue,
                        session_id=session.session_id,
                        draft_id=None,
                        language_hint=lang_hint,
                        source_mode=source_mode,
                    )
                    updated_draft, updated_src = _latest_open_draft(db, user.user_id, session.session_id)
                    res_draft = res.get("draft") if isinstance(res.get("draft"), dict) else None
                    if res_draft is not None:
                        card = format_draft_card(
                            res_draft,
                            reply_lang,
                            source_label="Synced from Mobile App" if updated_src == "mobile" else None,
                        )
                        reply_text = f"{voice_prefix}📝 Using your earlier message: _{prior_issue[:160]}_\n\n{card}"
                        meta["draft_id"] = res_draft.get("draft_id")
                    else:
                        reply_text = f"{voice_prefix}{_ask_what_grievance(reply_lang)}"
                else:
                    reply_text = f"{voice_prefix}{_ask_what_grievance(reply_lang)}"
        elif draft is not None and _SHOW_DRAFT_RE.match(text):
            reply_text = f"{voice_prefix}{_draft_card_for_lang(db, draft, reply_lang, draft_source)}"
        elif draft is not None and (_SUBMIT_RE.match(text) or (pending == "confirm_submit" and _BARE_YES_RE.match(text))):
            try:
                _set_pending_action(db, draft, None)
                from app.services.reliability import idempotent_submit_draft

                idem_key = f"wa-submit-{draft.draft_id}-v{draft.version}"
                try:
                    sub_res = idempotent_submit_draft(
                        db,
                        user=user,
                        draft_id=draft.draft_id,
                        idempotency_key=idem_key,
                        source="whatsapp",
                        expected_version=draft.version,
                        submit_anyway=False,
                    )
                except RuntimeError:
                    sub_res = confirm_draft_and_run_pipeline(
                        db,
                        user=user,
                        draft=draft,
                        submit_anyway=False,
                        expected_version=draft.version,
                    )
                ticket_id = str(sub_res.get("ticket_id") or "").strip()
                if sub_res.get("already_submitted") and ticket_id:
                    reply_text = f"{voice_prefix}Your grievance has already been submitted. Reference number: *{ticket_id}*."
                    meta["ticket_id"] = ticket_id
                else:
                    if ticket_id:
                        target_sess = db.get(ChatSession, draft.session_id) or session
                        db.add(ChatSessionMessage(
                            message_id=f"MSG-{uuid.uuid4().hex}",
                            session_id=target_sess.session_id,
                            sender="assistant",
                            kind="ticket",
                            content=ticket_id,
                            metadata_json={
                                "channel": "whatsapp",
                                "ticket_id": ticket_id,
                                "status": sub_res.get("status"),
                                "department": sub_res.get("department"),
                            },
                        ))
                        target_sess.updated_at = datetime.now(timezone.utc)
                        db.commit()
                    reply_text = f"{voice_prefix}{format_submission_card(sub_res, reply_lang)}"
                    meta["ticket_id"] = ticket_id
            except ValueError as exc:
                err_s = str(exc)
                if "location" in err_s.lower():
                    _set_pending_action(db, draft, "change_location")
                reply_text = (
                    f"{voice_prefix}⚠️ *Cannot submit yet:* {err_s}\n\n"
                    f"{_draft_card_for_lang(db, draft, reply_lang, draft_source)}"
                )
        elif draft is not None and _EDIT_RE.match(text):
            _set_pending_action(db, draft, "edit_draft")
            reply_text = format_edit_prompt(draft.draft_id, reply_lang)
        elif draft is not None and _LOCATION_RE.match(text):
            _set_pending_action(db, draft, "change_location")
            reply_text = format_location_prompt(draft.draft_id, reply_lang)
        elif draft is not None and _POLISH_RE.match(text):
            _set_pending_action(db, draft, None)
            before_desc = str(draft.description or "").strip()
            polished = polish_text_for_draft(db, user=user, draft=draft, apply_to_draft=True)
            db.refresh(draft)
            improved = str(polished.get("improved") or draft.description or "").strip()
            card = _draft_card_for_lang(db, draft, reply_lang, draft_source)
            if improved and improved != before_desc:
                reply_text = (
                    f"✨ *Description polished:*\n"
                    f"• *Before:* _{before_desc[:220]}_\n"
                    f"• *After:* _{improved[:300]}_\n\n{card}"
                )
            else:
                reply_text = f"✨ Your description is already clear and concise!\n\n{card}"
        elif draft is not None and _CANCEL_RE.match(text):
            _set_pending_action(db, draft, None)
            cancel_draft(db, user=user, draft=draft)
            reply_text = {
                "mr": f"❌ मसुदा `{draft.draft_id}` रद्द केला आहे.\n{format_quick_menu_footer(reply_lang)}",
                "hi": f"❌ ड्राफ्ट `{draft.draft_id}` रद्द कर दिया गया है।\n{format_quick_menu_footer(reply_lang)}",
                "en": f"❌ Draft `{draft.draft_id}` cancelled.\n{format_quick_menu_footer(reply_lang)}",
            }[reply_lang]
            meta["screen"] = "menu"
        elif draft is None and _CANCEL_ANY_RE.match(text):
            if multi_dept_pending is not None:
                reply_text = f"Cancelled your pending multi-department complaint.\n{format_quick_menu_footer(reply_lang)}"
                meta["multi_dept_pending"] = None
                meta["multi_dept_cancelled"] = True
            else:
                reply_text = {
                    "mr": f"रद्द करण्यासाठी सध्या कोणताही सक्रिय मसुदा नाही.\n{format_quick_menu_footer(reply_lang)}",
                    "hi": f"रद्द करने के लिए अभी कोई खुला ड्राफ्ट नहीं है।\n{format_quick_menu_footer(reply_lang)}",
                    "en": f"There is no active draft to cancel right now.\n{format_quick_menu_footer(reply_lang)}",
                }[reply_lang]
            meta["screen"] = "menu"
        elif draft is not None and pending in {"edit_draft", "change_location"}:
            reply_text, extra_meta = _apply_pending_edit_or_location(
                db,
                user=user,
                draft=draft,
                draft_source=draft_source,
                pending=pending,
                text=text,
                source_mode=source_mode,
                voice_prefix=voice_prefix,
            )
            meta.update(extra_meta)
        elif draft is not None and str(draft.status or "").upper() == "DRAFT_READY" and _BARE_YES_RE.match(text):
            _set_pending_action(db, draft, "confirm_submit")
            reply_text = {
                "mr": f"मसुदा `{draft.draft_id}` सबमिट करण्यास तयार आहे.\nसबमिट करण्यासाठी *1* (किंवा पुन्हा *हो*) पाठवा · *2* संपादित करा · *3* स्थान बदला · *5* रद्द करा.",
                "hi": f"ड्राफ्ट `{draft.draft_id}` सबमिट करने के लिए तैयार है।\nसबमिट करने के लिए *1* (या फिर से *हाँ*) भेजें · *2* संपादित करें · *3* स्थान बदलें · *5* रद्द करें।",
                "en": f"Draft `{draft.draft_id}` is ready to submit.\nReply *1* (or *Yes* again) to confirm & submit · *2* Edit · *3* Change Location · *4* Polish · *5* Cancel.",
            }[reply_lang]
        elif draft is not None and _BARE_NO_RE.match(text):
            _set_pending_action(db, draft, None)
            reply_text = (
                f"No problem — draft `{draft.draft_id}` was not submitted.\n"
                "Reply *2* to edit, *3* to change location, *5* to cancel, or send a message anytime."
            )
        else:
            multi_res = try_handle_multi_dept_message(
                db, user=user, session=session, draft=draft, text=text, lang=lang_hint or reply_lang,
            )
            if multi_res is not None:
                m_reply, m_meta = multi_res
                reply_text = f"{voice_prefix}{m_reply}".strip()
                meta.update(m_meta)
                if sec_res and m_meta.get("ticket_id"):
                    link_security_event(db, sec_res.get("event_id"), ticket_id=m_meta["ticket_id"])
            else:
                res = process_intake_message(
                    db,
                    user=user,
                    text=text,
                    session_id=draft.session_id if draft is not None else session.session_id,
                    draft_id=draft.draft_id if draft else None,
                    language_hint=lang_hint,
                    source_mode=source_mode,
                    security_checked=True,
                )
                new_draft = res.get("draft") if isinstance(res.get("draft"), dict) else {}
                if sec_res and new_draft.get("draft_id"):
                    link_security_event(db, sec_res.get("event_id"), draft_id=new_draft["draft_id"])
                bot_msg = str(res.get("bot_message") or "").strip()
                analysis = res.get("analysis") if isinstance(res.get("analysis"), dict) else {}
                detected_lang = str(analysis.get("detected_language") or "").strip().lower()
                eff_lang = detected_lang if detected_lang in {"mr", "hi", "en"} else reply_lang
                if detected_lang in {"mr", "hi", "en"} and user.preferred_language != detected_lang:
                    user.preferred_language = detected_lang
                    db.commit()
                updated_draft, updated_src = _latest_open_draft(db, user.user_id, session.session_id)
                res_draft = res.get("draft") if isinstance(res.get("draft"), dict) else None
                if res_draft is not None:
                    short_note = bot_msg.split("\n")[0].strip() if bot_msg else ""
                    if "prepared draft" in short_note.lower() or "collected the required" in short_note.lower():
                        short_note = ""
                    card = format_draft_card(
                        res_draft,
                        eff_lang,
                        source_label="Synced from Mobile App" if updated_src == "mobile" else None,
                    )
                    reply_text = f"{voice_prefix}{short_note + chr(10) + chr(10) if short_note else ''}{card}".strip()
                    meta["draft_id"] = res_draft.get("draft_id")
                elif updated_draft is not None and res.get("draft_updated"):
                    reply_text = f"{voice_prefix}{bot_msg}\n\n{_draft_card_for_lang(db, updated_draft, eff_lang, updated_src)}".strip()
                    meta["draft_id"] = updated_draft.draft_id
                else:
                    reply_text = f"{voice_prefix}{bot_msg}".strip() or format_welcome(
                        eff_lang,
                        profile=_profile_summary(db, user, chat_id, is_registered),
                        open_draft_id=updated_draft.draft_id if updated_draft else None,
                        open_draft_source=updated_src,
                    )

        send_res = {"ok": False}
        if send_reply and reply_text:
            send_res = wa.send_message(chat_id, reply_text, quoted_message_id=incoming["id_message"] or None)
        _persist_turn(db, session=session, user_text=text, bot_text=reply_text, source_mode=source_mode, meta=meta)
        return {
            "handled": True,
            "reply_sent": bool(send_res.get("ok")),
            "chat_id_masked": mask_chat_id(chat_id),
            "user_id": user.user_id,
            "linked_profile": is_registered,
            "security_event_id": meta.get("security_event_id"),
            "blocked_actions": list(meta.get("blocked_actions") or []),
            "reply": reply_text,
        }

    send_res = {"ok": False}
    if send_reply and reply_text:
        send_res = wa.send_message(chat_id, reply_text, quoted_message_id=incoming["id_message"] or None)
    return {
        "handled": True,
        "reply_sent": bool(send_res.get("ok")),
        "chat_id_masked": mask_chat_id(chat_id),
        "user_id": user.user_id,
        "linked_profile": is_registered,
        "security_event_id": meta.get("security_event_id"),
        "blocked_actions": list(meta.get("blocked_actions") or []),
        "reply": reply_text,
    }


__all__ = [
    "handle_whatsapp_webhook",
    "resolve_or_create_whatsapp_user",
    "format_status_notification",
]
