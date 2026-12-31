"""Shared Exotel Calling AI Grievance Agent reusing the WhatsApp & Mobile backend.

Every call resolves to the same citizen `User` account (mobile number match first),
reads/writes the same `Draft`, `Ticket`, `ChatSessionMessage`, RAG, multi-department
orchestrator, prompt-injection guard, and 6-agent pipeline used by WhatsApp and Mobile.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from app.agents.intake.agent import (
    cancel_draft,
    patch_draft_by_instruction,
    polish_text_for_draft,
    process_intake_message,
    serialize_draft,
)
from app.agents.intake.draft_commands import is_new_grievance_command
from app.calling.client import ExotelClient
from app.calling.config import mask_phone, normalize_phone_digits
from app.calling.formatter import (
    contains_scary_or_tech_jargon,
    format_change_location_prompt,
    format_edit_draft_prompt,
    format_invalid_dtmf_prompt,
    format_language_menu,
    format_language_selected,
    format_no_open_draft_prompt,
    format_voice_draft,
    format_voice_history,
    format_voice_retry_prompt,
    format_voice_submission,
    format_voice_ticket,
    format_voice_welcome,
    safe_spoken_text,
    sanitize_for_speech,
)
from app.calling.service import record_call_session
from app.core.mongo import get_mongo_database
from app.core.llm import calling_turn_budget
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
_SPOKEN_CONFIRM_RE = re.compile(
    r"^(?:yes|yeah|yep|yup|ok|okay|sure|confirm|go\s+ahead|proceed|submit\s+it|please\s+submit|"
    r"haan|ha|han|theek\s+hai|thik\s+hai|bhejo|send\s+it|ho|hoy|pathva|"
    r"हाँ|हा|ठीक\s+है|दर्ज\s+करो|दर्ज\s+करें|हो|होय|पाठवा|नोंदवा|हो\s+सबमिट)[!.?,\s]*$",
    re.IGNORECASE,
)
_GOODBYE_RE = re.compile(
    r"^(?:bye|goodbye|good\s+bye|thank\s+you|thanks|thank\s+you\s+so\s+much|done|that'?s\s+all|"
    r"no\s+thanks|no\s+thank\s+you|nothing\s+else|end\s+call|hang\s+up|cut\s+the\s+call|bas|"
    r"dhanyawad|dhanyavad|alvida|nahi|shukriya|"
    r"धन्यवाद|आभार|बस|नाही|नहीं|अलविदा|बाय|शुक्रिया|ठीक\s+आहे\s+धन्यवाद)[!.?,\s]*$",
    re.IGNORECASE,
)
_EDIT_RE = re.compile(r"^(2|edit(\s+draft)?|modify(\s+draft)?|संपादित|बदल)[!.?\s]*$", re.IGNORECASE)
_LOCATION_RE = re.compile(r"^(3|(change|update)\s+location|स्थान\s*बदला|ठिकाण\s*बदला|जगह\s*बदलें)[!.?\s]*$", re.IGNORECASE)
_POLISH_RE = re.compile(r"^(4|polish(\s+description)?|improve|सुधारणा|पॉलिश)[!.?\s]*$", re.IGNORECASE)
_CANCEL_RE = re.compile(r"^(5|cancel(\s+draft)?|discard|रद्द|रद्द\s*करा|रद्द\s*करें)[!.?\s]*$", re.IGNORECASE)
_CHANGE_LANG_RE = re.compile(r"^(9|\*|change\s+language|switch\s+language|भाषा\s*बदला|भाषा\s*बदलें)[!.?\s]*$", re.IGNORECASE)
_LANG_MR_RE = re.compile(r"\b(marathi|mr|one|ek|1)\b|मराठी|एक", re.IGNORECASE)
_LANG_HI_RE = re.compile(r"\b(hindi|hi|two|do|2)\b|हिंदी|हिन्दी|दो", re.IGNORECASE)
_LANG_EN_RE = re.compile(r"\b(english|eng|en|three|teen|3)\b|इंग्रजी|अंग्रेजी|अंग्रेज़ी|तीन", re.IGNORECASE)
_LANG_SELECTOR_EXACT_RE = re.compile(
    r"^(?:(?:press|select|choose|option|number|num|दाबा|दबाएँ|दबाएं)\s*)?"
    r"(?P<tok>1|2|3|one|two|three|ek|do|teen|marathi|hindi|english|eng|mr|hi|en|मराठी|एक|हिंदी|हिन्दी|दो|इंग्रजी|अंग्रेजी|अंग्रेज़ी|तीन)"
    r"(?:\s+(?:please|pls|plz|daaba|daba|दाबा|दबाएँ|दबाएं|language|भाषा|bola|boli|निवडा|चुनें|चाहिए|हवे|हवा|for\s+(?:marathi|hindi|english)|in\s+(?:marathi|hindi|english)))*[!.?,\s]*$",
    re.IGNORECASE,
)
_LANG_PREFIX_RE = re.compile(
    r"^(?:(?:in|for|please|language|भाषा)\s+)?(?P<lang>marathi|मराठी|hindi|हिंदी|हिन्दी|english|eng|इंग्रजी|अंग्रेजी|अंग्रेज़ी)(?:\s+(?:language|भाषा))?[\s,.:;!?-]+(?P<rest>.+)$",
    re.IGNORECASE,
)
_LANG_FILLER_RE = re.compile(
    r"^(?:please|pls|plz|language|भाषा|select|choose|option|bola|boli|bolto|bolte|daaba|daba|दाबा|दबाएँ|दबाएं|निवडा|चुनें|चाहिए|हवे|हवा|करा|करें|बोल|बोलना|है|आहे|in|for|me|mein|madhe|मध्ये|में)[!.?,\s]*$",
    re.IGNORECASE,
)
_TERMINAL_CALL_STATUSES = frozenset({"completed", "failed", "busy", "no-answer", "canceled", "cancelled"})


def _lang_token_to_code(token: str) -> str | None:
    low = (token or "").strip().lower()
    if low in {"1", "one", "ek", "mr", "marathi", "मराठी", "एक"}:
        return "mr"
    if low in {"2", "two", "do", "hi", "hindi", "हिंदी", "हिन्दी", "दो"}:
        return "hi"
    if low in {"3", "three", "teen", "en", "eng", "english", "इंग्रजी", "अंग्रेजी", "अंग्रेज़ी", "तीन"}:
        return "en"
    return None


def split_language_choice_and_text(
    text: str | None,
    *,
    dtmf_digit: str | None = None,
) -> tuple[str | None, str]:
    """Return (lang_code, remaining_complaint) for pure or combined language-selection utterances.

    Prevents numeric words inside complaints (e.g. 'two days no water') from being
    misread as language switches, and keeps the complaint when callers say
    'Marathi, majhya ghari pani nahi yet'.
    """
    digit = (dtmf_digit or "").strip()
    if digit in {"1", "2", "3"}:
        return _lang_token_to_code(digit), ""
    clean = (text or "").strip()
    if not clean:
        return None, ""
    exact = _LANG_SELECTOR_EXACT_RE.match(clean)
    if exact:
        return _lang_token_to_code(exact.group("tok")), ""
    pref = _LANG_PREFIX_RE.match(clean)
    if pref:
        lang_code = _lang_token_to_code(pref.group("lang"))
        rest = (pref.group("rest") or "").strip()
        if lang_code and rest:
            # Treat short trailing filler (e.g. "Marathi please bola") as a pure selection.
            tokens = [t for t in rest.split() if t]
            if all(_LANG_FILLER_RE.match(t) for t in tokens):
                return lang_code, ""
            return lang_code, rest
    # Only allow bare unambiguous language names inside short utterances (<=4 words).
    if len(clean.split()) <= 4:
        has_mr = bool(re.search(r"\bmarathi\b|मराठी", clean, re.IGNORECASE))
        has_hi = bool(re.search(r"\bhindi\b|हिंदी|हिन्दी", clean, re.IGNORECASE))
        has_en = bool(re.search(r"\b(?:english|eng)\b|इंग्रजी|अंग्रेजी|अंग्रेज़ी", clean, re.IGNORECASE))
        if (has_mr, has_hi, has_en).count(True) == 1:
            code = "mr" if has_mr else ("hi" if has_hi else "en")
            remainder = re.sub(r"\b(?:marathi|hindi|english|eng)\b|मराठी|हिंदी|हिन्दी|इंग्रजी|अंग्रेजी|अंग्रेज़ी", "", clean, flags=re.IGNORECASE).strip(" ,.:;!?-")
            if not remainder or all(_LANG_FILLER_RE.match(t) for t in remainder.split()):
                return code, ""
            return code, remainder
    return None, clean


def parse_language_choice(text: str | None, *, dtmf_digit: str | None = None) -> str | None:
    """Resolve explicit DTMF (1=MR, 2=HI, 3=EN) or pure spoken language selection."""
    lang_code, remainder = split_language_choice_and_text(text, dtmf_digit=dtmf_digit)
    return lang_code if (lang_code and not remainder) else None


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


@calling_turn_budget()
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
    persist_session: bool = True,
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

    draft_ready_for_confirm = (
        draft is not None
        and pending is None
        and str(draft.status or "").upper() == "DRAFT_READY"
    )
    is_spoken_submit = draft_ready_for_confirm and bool(_SPOKEN_CONFIRM_RE.match(effective_text))
    is_goodbye = (
        draft is None
        and pending is None
        and not dtmf_digit
        and bool(_GOODBYE_RE.match(effective_text))
    )
    is_nav = bool(effective_text) and pending is None and (
        is_spoken_submit
        or is_goodbye
        or any(
            pat.match(effective_text)
            for pat in (_MENU_RE, _HISTORY_RE, _SUBMIT_RE, _EDIT_RE, _LOCATION_RE, _POLISH_RE, _CANCEL_RE)
        )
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
            if contains_scary_or_tech_jargon(security_notice):
                security_notice = ""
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
    draft_control = draft is not None and (
        is_spoken_submit
        or any(p.match(effective_text) for p in (_SUBMIT_RE, _EDIT_RE, _LOCATION_RE, _POLISH_RE, _CANCEL_RE))
    )
    ticket_match, ticket_ref = (
        _resolve_ticket_lookup(db, user_id=user.user_id, session_id=session.session_id, text=effective_text)
        if (effective_text and pending is None and not draft_control and not is_goodbye and not _MENU_RE.match(effective_text) and not _HISTORY_RE.match(effective_text) and not dtmf_digit)
        else (None, None)
    )
    civic_reply = None
    if (
        effective_text
        and not dtmf_digit
        and pending is None
        and not draft_control
        and not is_goodbye
        and not _CHANGE_LANG_RE.match(effective_text)
        and not _MENU_RE.match(effective_text)
        and not _HISTORY_RE.match(effective_text)
        and ticket_ref is None
    ):
        civic_reply = handle_civic_dialogue(db, user, session, _normalize_grv_mentions(effective_text), lang)

    if is_goodbye:
        reply_text = {
            "mr": "Voice2Fix वापरल्याबद्दल धन्यवाद. तुम्ही आता कॉल कट करू शकता. नमस्कार.",
            "hi": "Voice2Fix का उपयोग करने के लिए धन्यवाद। आप अब कॉल काट सकते हैं। नमस्ते।",
            "en": "Thank you for calling Voice2Fix. Your session is complete and you may hang up now. Goodbye.",
        }[lang]
        meta["screen"] = "goodbye"
    elif civic_reply is not None:
        c_text, c_meta = civic_reply
        reply_text = safe_spoken_text(c_text, lang, fallback=format_voice_retry_prompt(lang))
        meta.update(c_meta)
    elif _CHANGE_LANG_RE.match(effective_text):
        if draft is not None and pending is not None:
            _set_pending_action(db, draft, None)
        reply_text = format_language_menu()
        meta["screen"] = "select_language"
    elif dtmf_digit and not any(
        p.match(effective_text)
        for p in (_MENU_RE, _HISTORY_RE, _SUBMIT_RE, _EDIT_RE, _LOCATION_RE, _POLISH_RE, _CANCEL_RE)
    ):
        reply_text = format_invalid_dtmf_prompt(lang)
        meta["screen"] = "menu"
    elif not effective_text or _MENU_RE.match(effective_text):
        reply_text = format_voice_welcome(lang, profile_name=user.full_name, has_open_draft=draft is not None)
        meta["screen"] = "menu"
    elif draft is None and any(p.match(effective_text) for p in (_SUBMIT_RE, _EDIT_RE, _LOCATION_RE, _POLISH_RE, _CANCEL_RE)):
        reply_text = format_no_open_draft_prompt(lang)
        meta["screen"] = "menu"
    elif _HISTORY_RE.match(effective_text):
        tickets = db.query(Ticket).filter(Ticket.user_id == user.user_id).order_by(Ticket.created_at.desc()).all()
        reply_text = format_voice_history(tickets, lang)
        meta["screen"] = "history"
        meta["history_ticket_ids"] = [t.ticket_id for t in tickets[:10]]
    elif ticket_ref is not None:
        if ticket_match is None:
            reply_text = {
                "mr": f"तुमच्या खात्यावर तक्रार क्रमांक {ticket_ref} सापडला नाही.",
                "hi": f"आपके खाते में शिकायत संख्या {ticket_ref} नहीं मिली।",
                "en": f"I could not find grievance {ticket_ref} under your account.",
            }[lang]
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
    elif draft is not None and (_SUBMIT_RE.match(effective_text) or is_spoken_submit):
        try:
            _set_pending_action(db, draft, None)
            idem_key = f"call-submit-{draft.draft_id}-v{draft.version}"
            # Never retry outside the idempotency guard after an ambiguous DB failure.
            sub_res = idempotent_submit_draft(
                db,
                user=user,
                draft_id=draft.draft_id,
                idempotency_key=idem_key,
                source="calling",
                expected_version=draft.version,
                submit_anyway=False,
            )
            tid = str(sub_res.get("ticket_id") or "").strip()
            if not tid:
                raise RuntimeError("Submission has no tracking ID")
            if sub_res.get("already_submitted"):
                reply_text = {
                    "mr": f"तुमची तक्रार आधीच नोंदवली गेली आहे. तुमचा तक्रार क्रमांक {tid} आहे.",
                    "hi": f"आपकी शिकायत पहले ही दर्ज की जा चुकी है। आपका शिकायत नंबर {tid} है।",
                    "en": f"Your grievance was already submitted. Tracking ID is {tid}.",
                }[lang]
            else:
                reply_text = format_voice_submission(sub_res, lang)
            meta["ticket_id"] = tid
            meta["screen"] = "submitted"
        except ValueError as exc:
            err_s = sanitize_for_speech(str(exc)).rstrip(".")
            if "location" in err_s.lower():
                _set_pending_action(db, draft, "change_location")
                lead = {
                    "mr": "सबमिट करण्यापूर्वी कृपया तक्रारीचे ठिकाण आणि तालुका सांगा.",
                    "hi": "सबमिट करने से पहले कृपया शिकायत का स्थान और तालुका बताएं।",
                    "en": "Before submitting, please tell me the locality and taluka for your grievance.",
                }[lang]
                reply_text = f"{lead} {_spoken_draft(db, draft, lang, draft_source)}"
            elif not err_s or contains_scary_or_tech_jargon(err_s):
                lead = {
                    "mr": "आता मसुदा सबमिट करता आला नाही. कृपया तपशील तपासून पुन्हा प्रयत्न करा.",
                    "hi": "अभी ड्राफ्ट सबमिट नहीं हो पाया। कृपया विवरण जाँचकर फिर से प्रयास करें।",
                    "en": "I could not submit your draft just now. Please review it and try again in a moment.",
                }[lang]
                reply_text = f"{lead} {_spoken_draft(db, draft, lang, draft_source)}"
            else:
                lead = {
                    "mr": f"सध्या सबमिट करता येत नाही. {err_s}.",
                    "hi": f"अभी सबमिट नहीं किया जा सकता। {err_s}।",
                    "en": f"Cannot submit yet. {err_s}.",
                }[lang]
                reply_text = f"{lead} {_spoken_draft(db, draft, lang, draft_source)}"
        except Exception as exc:
            db.rollback()
            logger.warning("Calling draft submit failed call_sid=%s err=%s", call_sid, type(exc).__name__)
            reply_text = {
                "mr": "तक्रार नोंदवताना थोडा विलंब झाला. कृपया एक दाबून पुन्हा प्रयत्न करा किंवा थोड्या वेळाने बोला.",
                "hi": "शिकायत दर्ज करने में थोड़ी परेशानी आई। कृपया एक दबाकर फिर से प्रयास करें।",
                "en": "I could not complete the submission just now. Please press 1 to try again in a moment.",
            }[lang]
    elif draft is not None and _EDIT_RE.match(effective_text):
        _set_pending_action(db, draft, "edit_draft")
        reply_text = format_edit_draft_prompt(lang)
    elif draft is not None and _LOCATION_RE.match(effective_text):
        _set_pending_action(db, draft, "change_location")
        reply_text = format_change_location_prompt(lang)
    elif draft is not None and _POLISH_RE.match(effective_text):
        try:
            _set_pending_action(db, draft, None)
            polish_text_for_draft(db, user=user, draft=draft, apply_to_draft=True)
            db.refresh(draft)
            lead = {
                "mr": "वर्णन सुधारले आहे.",
                "hi": "विवरण सुधार दिया गया है।",
                "en": "Description polished.",
            }[lang]
            reply_text = f"{lead} {_spoken_draft(db, draft, lang, draft_source)}"
        except Exception as exc:
            db.rollback()
            logger.warning("Calling draft polish failed call_sid=%s err=%s", call_sid, type(exc).__name__)
            lead = {
                "mr": "सध्या वर्णन सुधारता आले नाही, पण तुमचा मसुदा सुरक्षित आहे.",
                "hi": "अभी विवरण सुधारा नहीं जा सका, लेकिन आपका ड्राफ्ट सुरक्षित है।",
                "en": "I could not polish the description just now, but your draft is saved.",
            }[lang]
            reply_text = f"{lead} {_spoken_draft(db, draft, lang, draft_source)}"
    elif draft is not None and _CANCEL_RE.match(effective_text):
        try:
            _set_pending_action(db, draft, None)
            cancel_draft(db, user=user, draft=draft)
            reply_text = {
                "mr": f"मसुदा {draft.draft_id} काढून टाकला आहे. नवीन तक्रार सांगण्यासाठी बोला.",
                "hi": f"ड्राफ्ट {draft.draft_id} हटा दिया गया है। नई शिकायत बताने के लिए बोलें।",
                "en": f"Draft {draft.draft_id} has been removed. You can describe a new grievance anytime.",
            }[lang]
            meta["screen"] = "menu"
        except Exception as exc:
            db.rollback()
            logger.warning("Calling draft removal failed call_sid=%s err=%s", call_sid, type(exc).__name__)
            reply_text = format_voice_retry_prompt(lang)
    elif draft is not None and pending in {"edit_draft", "change_location"}:
        try:
            instruction = f"Update location to {effective_text}" if pending == "change_location" else effective_text
            patch_draft_by_instruction(db, user=user, draft=draft, instruction=instruction)
            db.refresh(draft)
            _set_pending_action(db, draft, None)
            if pending == "change_location":
                lead = {"mr": "ठिकाण अपडेट केले आहे.", "hi": "स्थान अपडेट कर दिया गया है।", "en": "Location updated."}[lang]
            else:
                lead = {"mr": "मसुदा अपडेट केला आहे.", "hi": "ड्राफ्ट अपडेट कर दिया गया है।", "en": "Draft updated."}[lang]
            reply_text = f"{lead} {_spoken_draft(db, draft, lang, draft_source)}"
            meta["draft_id"] = draft.draft_id
        except Exception as exc:
            db.rollback()
            logger.warning("Calling draft update failed call_sid=%s err=%s", call_sid, type(exc).__name__)
            reply_text = format_voice_retry_prompt(lang)
    elif is_new_grievance_command(effective_text) and draft is not None:
        lead = {
            "mr": f"तुमचा मसुदा {draft.draft_id} आधीच तयार आहे. तो काढण्यासाठी पाच दाबा किंवा सबमिट करण्यासाठी एक दाबा.",
            "hi": f"आपका ड्राफ्ट {draft.draft_id} पहले से खुला है। इसे हटाने के लिए पाँच दबाएँ या सबमिट करने के लिए एक दबाएँ।",
            "en": f"You already have an open draft {draft.draft_id}. Press 5 to remove it, or press 1 to submit it.",
        }[lang]
        reply_text = f"{lead} {_spoken_draft(db, draft, lang, draft_source)}"
        meta["draft_id"] = draft.draft_id
    else:
        multi_res = None
        try:
            multi_res = try_handle_multi_dept_message(
                db, user=user, session=session, draft=draft, text=effective_text, lang=lang,
            )
        except Exception as exc:
            db.rollback()
            logger.warning("Calling multi-dept turn failed call_sid=%s err=%s", call_sid, type(exc).__name__)
        if multi_res is not None:
            m_reply, m_meta = multi_res
            reply_text = safe_spoken_text(m_reply, lang, fallback=format_voice_retry_prompt(lang))
            meta.update(m_meta)
            if sec_res and m_meta.get("ticket_id"):
                link_security_event(db, sec_res.get("event_id"), ticket_id=m_meta["ticket_id"])
        else:
            try:
                res = process_intake_message(
                    db,
                    user=user,
                    text=effective_text,
                    session_id=draft.session_id if draft is not None else session.session_id,
                    draft_id=draft.draft_id if draft else None,
                    language_hint=lang,
                    response_language=locked or None,
                    source_mode="VOICE",
                    security_checked=True,
                )
            except Exception as exc:
                db.rollback()
                logger.warning("Calling intake turn failed call_sid=%s err=%s", call_sid, type(exc).__name__)
                res = {}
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
                if str(res_draft.get("status") or "").upper() == "DRAFT_READY":
                    meta["screen"] = "draft_ready"
            else:
                fallback_msg = (
                    format_voice_retry_prompt(lang)
                    if not res
                    else format_voice_welcome(
                        lang,
                        profile_name=user.full_name,
                        has_open_draft=updated_draft is not None,
                    )
                )
                reply_text = safe_spoken_text(res.get("bot_message"), lang, fallback=fallback_msg)

    reply_text = safe_spoken_text(reply_text, lang)
    if security_notice and security_notice not in reply_text:
        reply_text = f"{security_notice} {reply_text}".strip()

    _persist_turn(db, session=session, user_text=effective_text, bot_text=reply_text, call_sid=call_sid, meta=meta)
    if persist_session:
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
        "screen": meta.get("screen"),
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
    if not await asyncio.to_thread(_mark_event_seen, event_key):
        return {"handled": False, "reason": "duplicate_recording"}

    ex = client or ExotelClient()
    try:
        audio_bytes, _ct = await asyncio.to_thread(ex.download_recording, recording_url)
        stt = GroqWhisperSTT(db=db)
        hyp = await stt.transcribe_utterance(
            audio_bytes,
            filename="exotel_call.mp3",
            require_speech=True,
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
        turn = await asyncio.to_thread(
            handle_calling_turn,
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
    except (AudioValidationError, ValueError):
        return {"handled": False, "reason": "invalid_recording", "reply": format_voice_retry_prompt(language_hint)}
    except (STTUnavailableError, TimeoutError):
        return {
            "handled": True,
            "call_sid": call_sid,
            "transcript": "",
            "reply": "I'm sorry, I couldn't process your voice message right now. Please try again in a moment.",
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
    digit_value = params.get("digits", params.get("Digits"))
    digits = str(digit_value if digit_value is not None else "").strip().strip('"')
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

    speech_hash = hashlib.sha256(speech_text.encode("utf-8")).hexdigest()[:12] if speech_text else "-"
    # The same command can be intentional on later turns. Prefer Exotel's unique event ID.
    sequence = params.get("EventSid") or params.get("SequenceNumber")
    event_key = f"wh:{call_sid}:{status_val or 'passthru'}:{digits or '-'}:{speech_hash}"
    if sequence is not None:
        event_key = f"wh:{call_sid}:event:{sequence}"
    if not await asyncio.to_thread(_mark_event_seen, event_key):
        return {"handled": False, "reason": "duplicate_event"}

    await asyncio.to_thread(
        record_call_session,
        {
            "call_sid": call_sid,
            "direction": direction,
            "phone_masked": mask_phone(caller or to_num),
            "status": status_val or "in-progress",
            "duration_s": params.get("RecordingDuration") or params.get("Duration") or params.get("DialCallDuration"),
            "provider": "exotel",
        },
    )

    if status_val in _TERMINAL_CALL_STATUSES and not digits and not speech_text:
        return {"handled": True, "call_sid": call_sid, "status": status_val, "reply": ""}

    if not caller and not to_num:
        return {"handled": True, "call_sid": call_sid, "status": status_val or "logged", "reply": ""}

    turn = await asyncio.to_thread(
        handle_calling_turn,
        db,
        caller_phone=caller or to_num,
        text=speech_text,
        dtmf_digit=digits or None,
        call_sid=call_sid,
    )
    return {"handled": True, **turn}


__all__ = [
    "handle_calling_turn",
    "handle_exotel_recording",
    "handle_exotel_webhook",
    "parse_language_choice",
    "split_language_choice_and_text",
]
