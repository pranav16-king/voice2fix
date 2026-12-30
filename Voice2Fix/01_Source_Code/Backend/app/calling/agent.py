"""Shared Exotel Calling AI Grievance Agent reusing the WhatsApp & Mobile backend.

Every call resolves to the same citizen `User` account (mobile number match first),
reads/writes the same `Draft`, `Ticket`, `ChatSessionMessage`, RAG, multi-department
orchestrator, prompt-injection guard, and 6-agent pipeline used by WhatsApp and Mobile.
"""

from __future__ import annotations

import logging
import re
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
from app.calling.client import ExotelClient
from app.calling.config import mask_phone, normalize_phone_digits
from app.calling.formatter import (
    format_language_menu,
    format_language_selected,
    format_voice_draft,
    format_voice_history,
    format_voice_submission,
    format_voice_ticket,
    format_voice_welcome,
    sanitize_for_speech,
)
from app.calling.service import record_call_session
from app.core.mongo import get_mongo_database
from app.core.mongo_orm import DuplicateRecordError, Session
from app.core.multilingual import detect_spoken_language
from app.db.models import ChatSession, ChatSessionMessage, Draft, Ticket, TicketTimeline, User
from app.services.ai_security import analyze_and_guard_input, link_security_event
from app.services.orchestrator import get_orchestration_bundle
from app.services.reliability import idempotent_submit_draft
from app.voice.stt.groq import AudioValidationError, GroqWhisperSTT, STTUnavailableError
from app.whatsapp.agent import (
    _CLOSED_DRAFT_STATUSES,
    _get_pending_action,
    _latest_open_draft,
    _normalize_grv_mentions,
    _open_drafts_for_user,
    _pick_latest_open_draft,
    _resolve_ticket_lookup,
    _set_pending_action,
    resolve_or_create_whatsapp_user,
)
from app.whatsapp.civic_dialogue import handle_civic_dialogue
from app.whatsapp.orchestrator_hook import try_handle_multi_dept_message

logger = logging.getLogger("voice2fix.calling.agent")

_DEDUPE_COLLECTION = "calling_processed_events"
_dedupe_indexed_clients: set[int] = set()

_MENU_RE = re.compile(r"^(9|\*|menu|help|start|main\s+menu|namaskar|namaste|hi|hello|नमस्कार|नमस्ते|मेनू|मदत|मदद)[!.?\s]*$", re.IGNORECASE)
_HISTORY_RE = re.compile(r"^(0|history|my\s+(grievances?|complaints?|tickets?)|इतिहास|माझी\s+तक्रार|मेरी\s+शिकायत)[!.?\s]*$", re.IGNORECASE)
_SUBMIT_RE = re.compile(r"^(1|submit|confirm(\s+and\s+submit)?|yes\s+submit|सबमिट|पुष्टी|दर्ज)[!.?\s]*$", re.IGNORECASE)
_EDIT_RE = re.compile(r"^(2|edit(\s+draft)?|modify(\s+draft)?|संपादित|बदल)[!.?\s]*$", re.IGNORECASE)
_LOCATION_RE = re.compile(r"^(3|(change|update)\s+location|स्थान\s*बदला|ठिकाण\s*बदला|जगह\s*बदलें)[!.?\s]*$", re.IGNORECASE)
_POLISH_RE = re.compile(r"^(4|polish(\s+description)?|improve|सुधारणा|पॉलिश)[!.?\s]*$", re.IGNORECASE)
_CANCEL_RE = re.compile(r"^(5|cancel(\s+draft)?|discard|रद्द|रद्द\s*करा|रद्द\s*करें)[!.?\s]*$", re.IGNORECASE)
_CHANGE_LANG_RE = re.compile(r"^(9|\*|change\s+language|switch\s+language|भाषा\s*बदला|भाषा\s*बदलें)[!.?\s]*$", re.IGNORECASE)
_LANG_MR_RE = re.compile(r"\b(marathi|mr|one|ek|1)\b|मराठी|एक", re.IGNORECASE)
_LANG_HI_RE = re.compile(r"\b(hindi|hi|two|do|2)\b|हिंदी|हिन्दी|दो", re.IGNORECASE)
_LANG_EN_RE = re.compile(r"\b(english|eng|en|three|teen|3)\b|इंग्रजी|अंग्रेजी|अंग्रेज़ी|तीन", re.IGNORECASE)
_TERMINAL_CALL_STATUSES = frozenset({"completed", "failed", "busy", "no-answer", "canceled", "cancelled"})


def parse_language_choice(text: str | None, *, dtmf_digit: str | None = None) -> str | None:
    """Resolve explicit DTMF (1=MR, 2=HI, 3=EN) or spoken language selection."""
    digit = (dtmf_digit or "").strip()
    if digit == "1":
        return "mr"
    if digit == "2":
        return "hi"
    if digit == "3":
        return "en"
    clean = (text or "").strip()
    if not clean:
        return None
    if clean == "1" or (len(clean.split()) <= 4 and _LANG_MR_RE.search(clean) and not _LANG_HI_RE.search(clean) and not _LANG_EN_RE.search(clean)):
        return "mr"
    if clean == "2" or (len(clean.split()) <= 4 and _LANG_HI_RE.search(clean) and not _LANG_MR_RE.search(clean) and not _LANG_EN_RE.search(clean)):
        return "hi"
    if clean == "3" or (len(clean.split()) <= 4 and _LANG_EN_RE.search(clean) and not _LANG_MR_RE.search(clean) and not _LANG_HI_RE.search(clean)):
        return "en"
    return None


def _mark_event_seen(event_key: str) -> bool:
    """Atomically claim an Exotel event ID in MongoDB; returns False if already processed."""
    clean = (event_key or "").strip()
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
        logger.debug("Calling dedupe write skipped (%s)", type(exc).__name__)
        return True


def _ensure_call_session(db: Session, user: User, phone: str) -> ChatSession:
    digits = normalize_phone_digits(phone)
    session_id = f"SES-CALL-{digits[-10:]}"
    sess = db.get(ChatSession, session_id)
    if sess is not None:
        if sess.user_id != user.user_id and str(sess.user_id).startswith("USR-WA-"):
            sess.user_id = user.user_id
            db.commit()
        return sess
    sess = ChatSession(session_id=session_id, user_id=user.user_id, title="Calling Assistant")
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


def _persist_turn(
    db: Session,
    *,
    session: ChatSession,
    user_text: str,
    bot_text: str,
    call_sid: str,
    meta: dict[str, Any] | None = None,
) -> None:
    try:
        db.add(ChatSessionMessage(
            message_id=f"MSG-{uuid.uuid4().hex}",
            session_id=session.session_id,
            sender="citizen",
            kind="text",
            content=user_text[:4000],
            metadata_json={"channel": "exotel_call", "call_sid": call_sid, "source_mode": "VOICE"},
        ))
        db.add(ChatSessionMessage(
            message_id=f"MSG-{uuid.uuid4().hex}",
            session_id=session.session_id,
            sender="assistant",
            kind="text",
            content=bot_text[:4000],
            metadata_json={"channel": "exotel_call", "call_sid": call_sid, **(meta or {})},
        ))
        session.updated_at = datetime.now(timezone.utc)
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.debug("Calling session persistence skipped (%s)", type(exc).__name__)


def _reply_lang(draft: Draft | None, user: User, hint: str | None = None) -> str:
    if hint and hint.strip().lower() in {"mr", "hi", "en"}:
        return hint.strip().lower()
    if draft is not None and str(draft.language or "").strip().lower() in {"mr", "hi", "en"}:
        return str(draft.language).strip().lower()
    pref = str(user.preferred_language or "").strip().lower()
    return pref if pref in {"mr", "hi", "en"} else "en"


def _spoken_draft(db: Session, draft: Draft, lang: str, draft_source: str | None) -> str:
    src_label = (
        "Synced from Mobile App"
        if draft_source == "mobile"
        else ("Synced from WhatsApp" if draft_source == "whatsapp" else None)
    )
    return format_voice_draft(serialize_draft(db, draft), lang, source_label=src_label)


def _draft_source_label(draft: Draft, call_session_id: str) -> str | None:
    if draft.session_id == call_session_id:
        return None
    if str(draft.session_id or "").startswith("SES-WA-"):
        return "whatsapp"
    return "mobile"


def _pick_synced_draft(db: Session, user_id: str, call_session_id: str) -> tuple[Draft | None, str | None]:
    drafts = _open_drafts_for_user(db, user_id)
    draft, raw_src = _pick_latest_open_draft(drafts, call_session_id)
    if draft is None:
        return None, None
    if raw_src == "whatsapp":
        return draft, None
    return draft, _draft_source_label(draft, call_session_id)


def handle_calling_turn(
    db: Session,
    *,
    caller_phone: str,
    text: str,
    call_sid: str,
    dtmf_digit: str | None = None,
    language_hint: str | None = None,
    locked_language: str | None = None,
    sender_name: str | None = None,
) -> dict[str, Any]:
    """Run one spoken or DTMF caller turn through the shared Voice2Fix grievance backend."""
    user, is_registered = resolve_or_create_whatsapp_user(
        db,
        chat_id=caller_phone,
        sender_name=sender_name,
    )
    session = _ensure_call_session(db, user, caller_phone)
    draft, draft_source = _pick_synced_draft(db, user.user_id, session.session_id)

    effective_text = (dtmf_digit or text or "").strip()
    locked = (locked_language or "").strip().lower()
    if locked not in {"mr", "hi", "en"}:
        locked = ""
    detected_hint = locked or language_hint
    if not detected_hint and text and not dtmf_digit:
        detected_hint = detect_spoken_language(text, hint=user.preferred_language or "en")
    lang = locked or _reply_lang(draft, user, hint=detected_hint)
    if locked and user.preferred_language != locked:
        user.preferred_language = locked
        db.commit()
    pending = _get_pending_action(draft)
    meta: dict[str, Any] = {
        "call_sid": call_sid,
        "linked_profile": is_registered,
        "dtmf": dtmf_digit,
    }
    sec_res = None
    security_notice = ""

    is_nav = bool(effective_text) and pending is None and any(
        pat.match(effective_text)
        for pat in (_MENU_RE, _HISTORY_RE, _SUBMIT_RE, _EDIT_RE, _LOCATION_RE, _POLISH_RE, _CANCEL_RE)
    )
    if effective_text and not is_nav and not dtmf_digit:
        sec_res = analyze_and_guard_input(
            db,
            text=effective_text,
            source="voice",
            user_id=user.user_id,
            authenticated_role=user.role,
            draft_id=draft.draft_id if draft else None,
            lang=lang,
            is_sandbox=False,
            persist=True,
            persist_clean=False,
            include_category=False,
        )
        if sec_res.get("prompt_injection_detected"):
            meta["security_event_id"] = sec_res.get("event_id")
            meta["blocked_actions"] = list(sec_res.get("blocked_actions") or [])
            security_notice = sanitize_for_speech(sec_res.get("citizen_notice") or "")
            genuine = str(sec_res.get("genuine_grievance") or "").strip()
            if not genuine:
                reply_text = (
                    f"{security_notice or 'I cannot process unauthorized instructions.'} "
                    f"{format_voice_welcome(lang, profile_name=user.full_name, has_open_draft=draft is not None)}"
                ).strip()
                _persist_turn(db, session=session, user_text=effective_text, bot_text=reply_text, call_sid=call_sid, meta=meta)
                return {
                    "ok": True,
                    "call_sid": call_sid,
                    "user_id": user.user_id,
                    "linked_profile": is_registered,
                    "language": lang,
                    "reply": reply_text,
                    "security_event_id": meta.get("security_event_id"),
                    "blocked_actions": meta.get("blocked_actions") or [],
                }
            effective_text = genuine

    reply_text = ""
    draft_control = draft is not None and any(
        p.match(effective_text) for p in (_SUBMIT_RE, _EDIT_RE, _LOCATION_RE, _POLISH_RE, _CANCEL_RE)
    )
    ticket_match, ticket_ref = (
        _resolve_ticket_lookup(db, user_id=user.user_id, session_id=session.session_id, text=effective_text)
        if (effective_text and pending is None and not draft_control and not _MENU_RE.match(effective_text) and not _HISTORY_RE.match(effective_text) and not dtmf_digit)
        else (None, None)
    )
    civic_reply = None
    if (
        effective_text
        and not dtmf_digit
        and pending is None
        and not draft_control
        and not _MENU_RE.match(effective_text)
        and not _HISTORY_RE.match(effective_text)
        and ticket_ref is None
    ):
        civic_reply = handle_civic_dialogue(db, user, session, _normalize_grv_mentions(effective_text), lang)

    if civic_reply is not None:
        c_text, c_meta = civic_reply
        reply_text = sanitize_for_speech(c_text)
        meta.update(c_meta)
    elif _CHANGE_LANG_RE.match(effective_text):
        reply_text = format_language_menu()
        meta["screen"] = "select_language"
    elif not effective_text or _MENU_RE.match(effective_text):
        reply_text = format_voice_welcome(lang, profile_name=user.full_name, has_open_draft=draft is not None)
        meta["screen"] = "menu"
    elif draft is None and any(p.match(effective_text) for p in (_SUBMIT_RE, _EDIT_RE, _LOCATION_RE, _POLISH_RE, _CANCEL_RE)):
        reply_text = {
            "mr": "सध्या कोणताही सक्रिय मसुदा नाही. कृपया तुमची समस्या बोला, जुन्या तक्रारींसाठी शून्य दाबा, किंवा भाषा बदलण्यासाठी नऊ दाबा.",
            "hi": "अभी कोई खुला ड्राफ्ट नहीं है। कृपया अपनी समस्या बोलें, पुरानी शिकायतों के लिए शून्य दबाएँ, या भाषा बदलने के लिए नौ दबाएँ।",
            "en": "There is no open draft right now. Please describe your issue, press 0 for grievance history, or press 9 to change language.",
        }[lang]
        meta["screen"] = "menu"
    elif _HISTORY_RE.match(effective_text):
        tickets = db.query(Ticket).filter(Ticket.user_id == user.user_id).order_by(Ticket.created_at.desc()).all()
        reply_text = format_voice_history(tickets, lang)
        meta["screen"] = "history"
        meta["history_ticket_ids"] = [t.ticket_id for t in tickets[:10]]
    elif ticket_ref is not None:
        if ticket_match is None:
            reply_text = f"I could not find grievance {ticket_ref} under your account."
        else:
            timeline = (
                db.query(TicketTimeline)
                .filter(TicketTimeline.ticket_id == ticket_match.ticket_id)
                .order_by(TicketTimeline.created_at.desc())
                .all()
            )
            bundle = (
                get_orchestration_bundle(db, ticket_match, actor_role="citizen", actor_dept_id=None)
                if getattr(ticket_match, "grievance_type", None) == "MULTI_DEPARTMENT"
                else None
            )
            reply_text = format_voice_ticket(ticket_match, timeline, lang, multi_dept_bundle=bundle)
            meta["ticket_id"] = ticket_match.ticket_id
    elif draft is not None and _SUBMIT_RE.match(effective_text):
        try:
            _set_pending_action(db, draft, None)
            idem_key = f"call-submit-{draft.draft_id}-v{draft.version}"
            try:
                sub_res = idempotent_submit_draft(
                    db,
                    user=user,
                    draft_id=draft.draft_id,
                    idempotency_key=idem_key,
                    source="calling",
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
            tid = str(sub_res.get("ticket_id") or "").strip()
            if sub_res.get("already_submitted") and tid:
                reply_text = f"Your grievance was already submitted. Tracking ID is {tid}."
            else:
                reply_text = format_voice_submission(sub_res, lang)
            meta["ticket_id"] = tid
        except ValueError as exc:
            err_s = sanitize_for_speech(str(exc)).rstrip(".")
            if "location" in err_s.lower():
                _set_pending_action(db, draft, "change_location")
            reply_text = f"Cannot submit yet. {err_s}. {_spoken_draft(db, draft, lang, draft_source)}"
    elif draft is not None and _EDIT_RE.match(effective_text):
        _set_pending_action(db, draft, "edit_draft")
        reply_text = {
            "mr": "कृपया मसुद्यात काय बदलायचे आहे ते बोला.",
            "hi": "कृपया बताएं कि ड्राफ्ट में क्या बदलना है।",
            "en": "Please tell me what you would like to update in your grievance draft.",
        }[lang]
    elif draft is not None and _LOCATION_RE.match(effective_text):
        _set_pending_action(db, draft, "change_location")
        reply_text = {
            "mr": "कृपया तक्रारीचे नवीन ठिकाण आणि तालुका सांगा.",
            "hi": "कृपया शिकायत का नया स्थान और तालुका बताएं।",
            "en": "Please say the updated locality, landmark, and taluka for your grievance.",
        }[lang]
    elif draft is not None and _POLISH_RE.match(effective_text):
        _set_pending_action(db, draft, None)
        polish_text_for_draft(db, user=user, draft=draft, apply_to_draft=True)
        db.refresh(draft)
        reply_text = f"Description polished. {_spoken_draft(db, draft, lang, draft_source)}"
    elif draft is not None and _CANCEL_RE.match(effective_text):
        _set_pending_action(db, draft, None)
        cancel_draft(db, user=user, draft=draft)
        reply_text = {
            "mr": f"मसुदा {draft.draft_id} रद्द केला आहे. नवीन तक्रार सांगण्यासाठी बोला.",
            "hi": f"ड्राफ्ट {draft.draft_id} रद्द कर दिया गया है। नई शिकायत बताने के लिए बोलें।",
            "en": f"Draft {draft.draft_id} has been cancelled. You can describe a new grievance anytime.",
        }[lang]
        meta["screen"] = "menu"
    elif draft is not None and pending in {"edit_draft", "change_location"}:
        instruction = f"Update location to {effective_text}" if pending == "change_location" else effective_text
        patch_draft_by_instruction(db, user=user, draft=draft, instruction=instruction)
        db.refresh(draft)
        _set_pending_action(db, draft, None)
        lead = "Location updated." if pending == "change_location" else "Draft updated."
        reply_text = f"{lead} {_spoken_draft(db, draft, lang, draft_source)}"
        meta["draft_id"] = draft.draft_id
    elif is_new_grievance_command(effective_text) and draft is not None:
        reply_text = (
            f"You already have an open draft {draft.draft_id}. "
            f"Press 5 to cancel it, or press 1 to submit it. {_spoken_draft(db, draft, lang, draft_source)}"
        )
        meta["draft_id"] = draft.draft_id
    else:
        multi_res = try_handle_multi_dept_message(
            db, user=user, session=session, draft=draft, text=effective_text, lang=lang,
        )
        if multi_res is not None:
            m_reply, m_meta = multi_res
            reply_text = sanitize_for_speech(m_reply)
            meta.update(m_meta)
            if sec_res and m_meta.get("ticket_id"):
                link_security_event(db, sec_res.get("event_id"), ticket_id=m_meta["ticket_id"])
        else:
            res = process_intake_message(
                db,
                user=user,
                text=(
                    f"[Respond strictly in {'Marathi' if locked == 'mr' else ('Hindi' if locked == 'hi' else 'English')}] {effective_text}"
                    if locked
                    else effective_text
                ),
                session_id=draft.session_id if draft is not None else session.session_id,
                draft_id=draft.draft_id if draft else None,
                language_hint=lang,
                source_mode="VOICE",
                security_checked=True,
            )
            res_draft = res.get("draft") if isinstance(res.get("draft"), dict) else None
            if sec_res and res_draft and res_draft.get("draft_id"):
                link_security_event(db, sec_res.get("event_id"), draft_id=res_draft["draft_id"])
            analysis = res.get("analysis") if isinstance(res.get("analysis"), dict) else {}
            d_lang = str(analysis.get("detected_language") or "").strip().lower()
            if not locked and d_lang in {"mr", "hi", "en"} and user.preferred_language != d_lang:
                user.preferred_language = d_lang
                lang = d_lang
                db.commit()
            updated_draft, updated_src = _pick_synced_draft(db, user.user_id, session.session_id)
            if res_draft is not None:
                reply_text = format_voice_draft(
                    res_draft,
                    lang,
                    source_label=(
                        "Synced from Mobile App"
                        if updated_src == "mobile"
                        else ("Synced from WhatsApp" if updated_src == "whatsapp" else None)
                    ),
                )
                meta["draft_id"] = res_draft.get("draft_id")
            else:
                bot_msg = sanitize_for_speech(res.get("bot_message") or "")
                reply_text = bot_msg or format_voice_welcome(
                    lang,
                    profile_name=user.full_name,
                    has_open_draft=updated_draft is not None,
                )

    if security_notice and security_notice not in reply_text:
        reply_text = f"{security_notice} {reply_text}".strip()

    _persist_turn(db, session=session, user_text=effective_text, bot_text=reply_text, call_sid=call_sid, meta=meta)
    record_call_session(
        {
            "call_sid": call_sid,
            "direction": "inbound",
            "phone_masked": mask_phone(caller_phone),
            "user_id": user.user_id,
            "linked_profile": is_registered,
            "language": lang,
            "ticket_id": meta.get("ticket_id"),
            "draft_id": meta.get("draft_id"),
            "last_reply": reply_text[:500],
            "provider": "exotel",
        }
    )
    return {
        "ok": True,
        "call_sid": call_sid,
        "user_id": user.user_id,
        "linked_profile": is_registered,
        "language": lang,
        "reply": reply_text,
        "ticket_id": meta.get("ticket_id"),
        "draft_id": meta.get("draft_id"),
        "security_event_id": meta.get("security_event_id"),
        "blocked_actions": meta.get("blocked_actions") or [],
    }


async def handle_exotel_recording(
    db: Session,
    *,
    call_sid: str,
    caller_phone: str,
    recording_url: str,
    language_hint: str | None = None,
    client: ExotelClient | None = None,
) -> dict[str, Any]:
    """Download an Exotel recording, transcribe via Groq Whisper + Silero VAD, and run agent turn."""
    event_key = f"rec:{call_sid}:{recording_url}"
    if not _mark_event_seen(event_key):
        return {"handled": False, "reason": "duplicate_recording"}

    ex = client or ExotelClient()
    try:
        audio_bytes, _ct = ex.download_recording(recording_url)
        stt = GroqWhisperSTT(db=db)
        hyp = await stt.transcribe_utterance(
            audio_bytes,
            filename="exotel_call.mp3",
            language=language_hint or "auto",
            mode="accuracy",
            preprocess=True,
        )
        if hyp.error or not hyp.text.strip():
            return {
                "handled": True,
                "call_sid": call_sid,
                "transcript": "",
                "reply": "I could not clearly hear your message. Please repeat your grievance after the beep.",
            }
        turn = handle_calling_turn(
            db,
            caller_phone=caller_phone,
            text=hyp.text.strip(),
            call_sid=call_sid,
            language_hint=hyp.language if hyp.language in {"mr", "hi", "en"} else language_hint,
        )
        return {
            "handled": True,
            "transcript": hyp.text.strip(),
            "needs_clarification": bool(hyp.needs_clarification),
            **turn,
        }
    except (AudioValidationError, ValueError) as exc:
        return {"handled": False, "reason": "invalid_recording", "detail": str(exc)}
    except (STTUnavailableError, TimeoutError):
        return {
            "handled": True,
            "call_sid": call_sid,
            "transcript": "",
            "reply": "Voice transcription is temporarily busy. Please try again shortly.",
        }


async def handle_exotel_webhook(
    db: Session,
    params: dict[str, Any],
    *,
    client: ExotelClient | None = None,
) -> dict[str, Any]:
    """Handle Exotel Passthru / StatusCallback requests (GET query, POST form, or JSON)."""
    call_sid = str(params.get("CallSid") or params.get("call_sid") or "").strip()
    caller = str(params.get("From") or params.get("CallFrom") or params.get("caller") or "").strip()
    to_num = str(params.get("To") or params.get("CallTo") or "").strip()
    status_val = str(params.get("Status") or params.get("CallStatus") or params.get("EventType") or "").strip().lower()
    digits = str(params.get("digits") or params.get("Digits") or "").strip().strip('"')
    recording_url = str(params.get("RecordingUrl") or params.get("recording_url") or "").strip()
    speech_text = str(params.get("SpeechResult") or params.get("text") or "").strip()
    direction = str(params.get("Direction") or "inbound").strip().lower()

    if not call_sid:
        return {"handled": False, "reason": "missing_call_sid"}

    if recording_url:
        return await handle_exotel_recording(
            db,
            call_sid=call_sid,
            caller_phone=caller or to_num,
            recording_url=recording_url,
            client=client,
        )

    event_key = f"wh:{call_sid}:{status_val or 'passthru'}:{digits or '-'}:{len(speech_text)}"
    if not _mark_event_seen(event_key):
        return {"handled": False, "reason": "duplicate_event"}

    record_call_session(
        {
            "call_sid": call_sid,
            "direction": direction,
            "phone_masked": mask_phone(caller or to_num),
            "status": status_val or "in-progress",
            "duration_s": params.get("RecordingDuration") or params.get("Duration") or params.get("DialCallDuration"),
            "provider": "exotel",
        }
    )

    if status_val in _TERMINAL_CALL_STATUSES and not digits and not speech_text:
        return {"handled": True, "call_sid": call_sid, "status": status_val, "reply": ""}

    if not caller and not to_num:
        return {"handled": True, "call_sid": call_sid, "status": status_val or "logged", "reply": ""}

    return {
        "handled": True,
        **handle_calling_turn(
            db,
            caller_phone=caller or to_num,
            text=speech_text,
            dtmf_digit=digits or None,
            call_sid=call_sid,
        ),
    }


__all__ = [
    "handle_calling_turn",
    "handle_exotel_recording",
    "handle_exotel_webhook",
    "parse_language_choice",
]
