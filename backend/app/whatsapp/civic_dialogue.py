"""Citizen WhatsApp case conversations around the existing grievance workflow.

The caller supplies the existing WhatsApp citizen session. Draft collection and
submission remain in the original handler. No message is sent by this module.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import re
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo

_ID = re.compile(r"\b(?:GRV-)?(\d{8}-\d{4})\b|\b(GRV-\d{4}-\d{3,6})\b", re.I)


def _extract_ids(text: str) -> list[str]:
    out: list[str] = []
    for m in _ID.finditer(text or ""):
        val = f"GRV-{m.group(1)}" if m.group(1) else m.group(2).upper()
        if val not in out:
            out.append(val)
    return out
_CONFIRM = re.compile(r"^(confirm action|confirm request|पुष्टी करतो|कार्रवाई की पुष्टि करें)[.!\s]*$", re.I)
_CANCEL = re.compile(r"^(cancel action|cancel request|विनंती रद्द करा|अनुरोध रद्द करें)[.!\s]*$", re.I)
_IST = ZoneInfo("Asia/Kolkata")
_CLOSED = {"CLOSED", "CLOSED_AUTO", "RESOLVED"}
_RESOLVED = _CLOSED | {"RESOLVED_PENDING_CITIZEN"}


@dataclass(frozen=True)
class Request:
    kind: str
    ticket_id: str | None = None
    detail: str = ""
    days: int | None = None


def _match(pattern: str, text: str) -> bool:
    return bool(re.search(pattern, text, re.I))


def classify_request(text: str) -> Request | None:
    """Recognize explicit case tasks; leave ordinary complaints to intake."""
    raw = text.strip()
    if not raw:
        return None
    ids = _extract_ids(raw)
    if len(ids) > 1:
        return Request("choose_ticket")
    tid = ids[0] if ids else None
    if _match(r"^(menu|help|मदत|मदद|विकल्प)[!.?\s]*$", raw):
        return Request("menu")
    if _match(r"\b(?:change|set|switch)\s+(?:my\s+)?language\b|भाषा\s*(?:बदला|बदलें|बदलो)|भाषा बदल", raw):
        lang = next((code for code, pat in (
            ("mr", r"marathi|मराठी|मराठीत"),
            ("hi", r"hindi|हिंदी|हिन्दी"),
            ("en", r"english|इंग्रजी|अंग्रेजी|अंग्रेज़ी"),
        ) if _match(pat, raw)), "")
        return Request("language", detail=lang)
    if _match(r"^stop[.!\s]*$|\b(?:stop|enable|disable|start)\s+(?:optional\s+)?(?:whatsapp\s+)?(?:updates|notifications)\b|(?:सूचना|अपडेट)\s*(?:बंद|चालू)|(?:नोटिफिकेशन|अपडेट)\s*(?:बंद|चालू)", raw):
        off = _match(r"\b(stop|disable)\b|बंद", raw)
        return Request("notifications", detail="off" if off else "on")
    # “Water rate” and “rate of leakage” are complaints, not rating requests.
    if _match(r"^(?:please\s+)?(?:rate\s+(?:GRV-|my\b|the\b|this\b|a\b)|(?:give|leave|provide)\s+(?:a\s+)?(?:rating|feedback)\b|(?:rating|feedback)(?:\s+(?:for|on|about|GRV-)\b|[!.?\s]*$))|^(?:अभिप्राय|फीडबॅक|फीडबैक|रेटिंग)(?:\s|$)", raw):
        return Request("feedback", tid, raw)
    if _match(r"\b(?:dispute|reopen|still not fixed|not (?:actually )?fixed|problem (?:is )?still there|punha ughad|dobara kholo|abhi bhi theek nahi)\b|पुन्हा उघड|तक्रार अजून|समस्या अजून|फिर से खोल|दोबारा खोल|अभी भी (?:समस्या|ठीक नहीं)", raw):
        return Request("dispute", tid, raw)
    if _match(r"\b(?:confirm (?:the )?(?:resolution|fix)|problem (?:is )?fixed|issue (?:is )?resolved)\b|समस्या सुटली|समस्या सोडवली|समस्या हल हो गई", raw):
        return Request("resolve", tid)
    if _match(r"\bescalat(?:e|ion)\b|वरिष्ठांकडे|एस्कलेट|शिकायत आगे", raw):
        return Request("escalate", tid, raw)
    if _match(r"\b(?:nearby|near me)\b|जवळच्या तक्रारी|आसपास की शिकायत", raw) and _match(r"issue|complaint|तक्रार|शिकायत", raw):
        return Request("nearby")
    if _match(r"\b(?:find|which|list|show)\s+(?:(?:the|a)\s+)?(?:responsible\s+)?departments?\b|कोणता विभाग|विभाग कोणता|कौन सा विभाग|विभाग खोज|kontaa vibhag|kaunsa department", raw):
        return Request("department", detail=raw)
    if tid and _match(r"\b(?:status|track|update|progress|where|what happened|sthiti|kay zala)\b|स्थिती|स्टेटस|स्थिति|ट्रॅक|ट्रैक", raw):
        return Request("status", tid)
    if _match(r"\b(?:my\s+(?:open\s+|overdue\s+|closed\s+)?(?:complaints?|grievances?|tickets?)|(?:show|list)\s+(?:my\s+)?(?:open|overdue|closed)\s+(?:cases|complaints|tickets)|majhya takrari|majhi takrar|meri shikayat)\b|माझ्या तक्रारी|माझी तक्रार|मेरी शिकायतें|मेरी शिकायत", raw):
        return Request("history", detail=raw)
    return None


def local_day_count(value: str | None, now: datetime) -> int | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return (now.astimezone(_IST).date() - dt.astimezone(_IST).date()).days
    except (ValueError, TypeError):
        return None


def format_local_datetime(value: str | None) -> str:
    if not value:
        return "—"
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(_IST).strftime("%d %b %Y, %I:%M %p IST")
    except (ValueError, TypeError):
        return "—"


def filter_history(rows: list[dict[str, Any]], text: str, now: datetime) -> list[dict[str, Any]]:
    result = list(rows)
    if _match(r"\boverdue\b|मुदत संपली|समय सीमा पार", text):
        def overdue(row: dict[str, Any]) -> bool:
            if str(row.get("status", "")).upper() in _CLOSED:
                return False
            try:
                due = datetime.fromisoformat(str(row.get("sla_deadline", "")).replace("Z", "+00:00"))
                if due.tzinfo is None:
                    due = due.replace(tzinfo=timezone.utc)
                return due < now
            except (ValueError, TypeError):
                return False
        result = [r for r in result if overdue(r)]
    elif _match(r"\bopen\b|प्रलंबित|खुली|खुले", text):
        result = [r for r in result if str(r.get("status", "")).upper() not in _CLOSED]
    elif _match(r"\bclosed\b|बंद झालेल्या|बंद शिकायत", text):
        result = [r for r in result if str(r.get("status", "")).upper() in _CLOSED]
    age = re.search(r"(?:older than|more than|over)\s+(\d{1,4})\s+days|(?:aadhik|पेक्षा)\s*(\d{1,4})\s*(?:दिवस|दिन)", text, re.I)
    if age:
        days = int(next(v for v in age.groups() if v is not None))
        result = [r for r in result if (n := local_day_count(r.get("created_at"), now)) is not None and n > days]
    elif _match(r"\byesterday\b|कालच्या|कल की", text):
        result = [r for r in result if local_day_count(r.get("created_at"), now) == 1]
    elif _match(r"\btoday\b|आजच्या|आज की", text):
        result = [r for r in result if local_day_count(r.get("created_at"), now) == 0]
    return result


def _say(lang: str, en: str, hi: str, mr: str) -> str:
    return {"en": en, "hi": hi, "mr": mr}.get(lang, en)


def _preview(kind: str, ticket_id: str | None, detail: str, revision: str | None, lang: str) -> tuple[str, dict[str, Any]]:
    label = {
        "dispute": _say(lang, "Reopen for review", "समीक्षा के लिए फिर खोलें", "पुनर्तपासणीसाठी उघडा"),
        "resolve": _say(lang, "Confirm resolution", "समाधान की पुष्टि", "निराकरणाची पुष्टी"),
        "feedback": _say(lang, "Record feedback", "प्रतिक्रिया दर्ज करें", "अभिप्राय नोंदवा"),
        "escalate": _say(lang, "Request escalation review", "वरिष्ठ समीक्षा का अनुरोध", "वरिष्ठांकडे पुनर्तपासणीची विनंती"),
        "language": _say(lang, "Change conversation language", "बातचीत की भाषा बदलें", "संभाषणाची भाषा बदला"),
        "notifications": _say(lang, "Change optional WhatsApp updates", "वैकल्पिक WhatsApp सूचनाएँ बदलें", "ऐच्छिक WhatsApp सूचना बदला"),
    }[kind]
    instruction = _say(lang, "Reply CONFIRM ACTION to proceed or CANCEL ACTION to discard.",
                       "आगे बढ़ने के लिए CONFIRM ACTION या रद्द करने के लिए CANCEL ACTION भेजें।",
                       "पुढे जाण्यासाठी CONFIRM ACTION किंवा रद्द करण्यासाठी CANCEL ACTION पाठवा.")
    preview = {"kind": kind, "ticket_id": ticket_id, "detail": detail[:600],
               "revision": revision, "request_id": uuid4().hex}
    return f"*{label}*\n{ticket_id or ''}\n{detail}\n{instruction}".strip(), {"civic_preview": preview}


def handle_civic_dialogue(db: Any, user: Any, session: Any, text: str, lang: str) -> tuple[str, dict[str, Any]] | None:
    """Handle explicit citizen requests; return None to continue the original intake."""
    from app.db.models import ChatSessionMessage
    from app.core.multilingual import detect_language_with_confidence

    lang = lang if lang in {"en", "hi", "mr"} else "en"
    detected, confidence = detect_language_with_confidence(text, hint=lang)
    if detected in {"en", "hi", "mr"} and confidence >= 0.65:
        lang = detected
    last = (db.query(ChatSessionMessage)
            .filter(ChatSessionMessage.session_id == session.session_id, ChatSessionMessage.sender == "assistant")
            .order_by(ChatSessionMessage.created_at.desc()).first())
    state = dict(getattr(last, "metadata_json", None) or {})
    preview = state.get("civic_preview")
    raw = text.strip()
    if isinstance(preview, dict) and _CANCEL.fullmatch(raw):
        return _say(lang, "Request cancelled.", "अनुरोध रद्द हुआ।", "विनंती रद्द झाली."), {}
    if isinstance(preview, dict) and _CONFIRM.fullmatch(raw):
        return _commit_preview(db, user, preview, lang)
    if _CONFIRM.fullmatch(raw) or _CANCEL.fullmatch(raw):
        return _say(lang, "There is no current request to confirm.", "पुष्टि करने के लिए कोई मौजूदा अनुरोध नहीं है।",
                    "पुष्टी करण्यासाठी सध्या विनंती नाही."), {}

    req = classify_request(raw)
    waiting = state.get("civic_waiting")
    if isinstance(waiting, dict):
        kind = str(waiting.get("kind") or "")
        ids = _extract_ids(raw)
        if req is None and waiting.get("step") == "ticket" and len(ids) == 1:
            req = Request(kind, ids[0], str(waiting.get("detail") or ""))
        elif (req is None or (req.kind == kind and not req.ticket_id)) and waiting.get("step") == "detail" and 3 <= len(raw) <= 600:
            req = Request(kind, waiting.get("ticket_id"), raw)
    if req is None:
        return None
    if req.kind == "menu":
        return _say(lang,
            "Report a problem, track a GRV reference, show my complaints, find a department, dispute a resolution, or change language.",
            "समस्या दर्ज करें, GRV से स्थिति देखें, अपनी शिकायतें देखें, विभाग खोजें या समाधान पर आपत्ति दर्ज करें।",
            "समस्या नोंदवा, GRV ने स्थिती पाहा, माझ्या तक्रारी पाहा, विभाग शोधा किंवा निराकरणावर आक्षेप नोंदवा."), {}
    if req.kind == "choose_ticket":
        return _say(lang, "Please send one GRV reference at a time.", "एक बार में एक GRV नंबर भेजें।", "एका वेळी एकच GRV क्रमांक पाठवा."), {}
    if req.kind == "nearby":
        return _say(lang, "A public nearby-issues summary is not available in this chat. You can report a new issue here.",
                    "इस चैट में आसपास की सार्वजनिक शिकायतों का सार उपलब्ध नहीं है। आप नई शिकायत दर्ज कर सकते हैं।",
                    "या चॅटमध्ये जवळच्या सार्वजनिक तक्रारींचा सारांश उपलब्ध नाही. तुम्ही नवीन तक्रार नोंदवू शकता."), {}
    if req.kind == "history":
        from app.api.grievances import citizen_dashboard
        data = citizen_dashboard(user=user, db=db)
        rows = filter_history(list(data.get("tickets") or []), req.detail, datetime.now(timezone.utc))
        if _match(r"\b(how many|count)\b|किती|कितनी", raw):
            return _say(lang, f"Matching complaints in your account: {len(rows)}.",
                        f"आपके खाते में ऐसी शिकायतें: {len(rows)}.", f"तुमच्या खात्यात अशा तक्रारी {len(rows)} आहेत."), {}
        if not rows:
            return _say(lang, "No matching complaints in your account.", "कोई संबंधित शिकायत नहीं मिली।", "जुळणाऱ्या तक्रारी नाहीत."), {}
        lines = [f"• {r.get('ticket_id')} — {r.get('category') or '—'} · {r.get('status') or '—'}" for r in rows[:10]]
        if len(rows) > 10:
            lines.append(_say(lang, f"Showing 10 of {len(rows)} matches.", f"{len(rows)} में से 10 दिखाए गए हैं।", f"{len(rows)} पैकी 10 दाखवल्या आहेत."))
        return "\n".join(lines), {}
    if req.kind == "department":
        from app.db.models import CategoryMaster, Department
        if _match(r"^(?:list|show)\s+(?:all\s+)?departments[.!?\s]*$", raw):
            departments = db.query(Department).all()
            names = sorted(str(d.department_name) for d in departments if d.is_active)
            return "\n".join("• " + name for name in names) or _say(lang, "No departments are listed.", "कोई विभाग सूचीबद्ध नहीं है।", "विभागांची नोंद नाही."), {}
        categories = db.query(CategoryMaster).all()
        aliases = {
            "water": ("पाणी", "पानी", "pani"), "road": ("रस्ता", "सड़क", "sadak", "pothole"),
            "waste": ("कचरा", "kachra", "garbage"), "electricity": ("वीज", "बिजली", "bijli", "streetlight"),
            "drain": ("नाला", "gutter", "drainage"), "health": ("आरोग्य", "स्वास्थ्य"),
        }
        q = raw.casefold()
        common = {"find", "which", "list", "show", "the", "for", "responsible", "department", "departments"}
        words = {w for w in re.findall(r"[\w\u0900-\u097f]+", q) if len(w) > 2 and w not in common}
        for key, vals in aliases.items():
            if any(v in q for v in (key, *vals)):
                words.add(key)
        hits = []
        for c in categories:
            label = f"{c.category} {c.subcategory} {c.responsible_department}".casefold()
            score = sum(w in label for w in words)
            if score:
                hits.append((score, c.responsible_department, c.category))
        hits.sort(reverse=True)
        seen: set[str] = set()
        lines = []
        for _, department, category in hits:
            if department not in seen:
                seen.add(department)
                lines.append(f"• {department} — {category}")
            if len(lines) == 3:
                break
        return ("\n".join(lines) if lines else _say(lang, "Which civic issue do you mean?", "किस नागरिक समस्या के लिए विभाग चाहिए?", "कोणत्या नागरी समस्येसाठी विभाग हवा आहे?")), {}
    if req.kind in {"language", "notifications"}:
        if req.kind == "language" and not req.detail:
            return _say(lang, "Choose Marathi, Hindi or English.", "मराठी, हिंदी या अंग्रेजी चुनें।", "मराठी, हिंदी किंवा इंग्रजी निवडा."), {}
        return _preview(req.kind, None, req.detail, None, lang)
    if req.kind in {"status", "dispute", "resolve", "feedback", "escalate"}:
        if not req.ticket_id:
            return (_say(lang, "Please send the GRV reference.", "कृपया GRV नंबर भेजें।", "कृपया GRV क्रमांक पाठवा."),
                    {"civic_waiting": {"step": "ticket", "kind": req.kind, "detail": req.detail}})
        from fastapi import HTTPException
        from app.api.grievances import get_grievance
        try:
            row = get_grievance(ticket_id=req.ticket_id, user=user, db=db)["ticket"]
        except HTTPException:
            return _say(lang, "That complaint is unavailable in your account.", "यह शिकायत आपके खाते में उपलब्ध नहीं है।", "ही तक्रार तुमच्या खात्यात उपलब्ध नाही."), {}
        status = str(row.get("status") or "").upper()
        if req.kind == "status":
            return (f"*{req.ticket_id}*\n{row.get('category') or '—'}\n"
                    f"{_say(lang, 'Status', 'स्थिति', 'स्थिती')}: {status or '—'}\n"
                    f"{_say(lang, 'Department', 'विभाग', 'विभाग')}: {row.get('department') or '—'}\n"
                    f"{_say(lang, 'Deadline', 'समय सीमा', 'मुदत')}: {format_local_datetime(row.get('sla_deadline'))}"), {}
        if req.kind == "resolve" and status != "RESOLVED_PENDING_CITIZEN":
            return _say(lang, "This case is not awaiting citizen confirmation.", "यह शिकायत नागरिक की पुष्टि की प्रतीक्षा में नहीं है।", "ही तक्रार नागरिकाच्या पुष्टीची वाट पाहत नाही."), {}
        if req.kind == "dispute" and status not in _RESOLVED:
            return _say(lang, "This case has no reported resolution to dispute yet.", "अभी इस शिकायत का समाधान दर्ज नहीं है।", "या तक्रारीचे निराकरण अद्याप नोंदलेले नाही."), {}
        detail = req.detail
        if req.kind in {"dispute", "escalate"}:
            detail = _ID.sub("", detail)
            detail = re.sub(r"\b(dispute|reopen|escalate|escalation)\b", "", detail, flags=re.I).strip(" :-")
            if len(detail) < 3:
                return (_say(lang, "What is the reason?", "कारण क्या है?", "कारण काय आहे?"),
                        {"civic_waiting": {"step": "detail", "kind": req.kind, "ticket_id": req.ticket_id}})
        if req.kind == "feedback":
            rating = re.search(r"(?<!\d)([1-5१-५])(?!\d)", _ID.sub("", detail))
            if not rating:
                return (_say(lang, "Please give a rating from 1 to 5 and an optional comment.",
                             "1 से 5 तक रेटिंग और चाहें तो टिप्पणी भेजें।", "१ ते ५ रेटिंग आणि हवे असल्यास टिप्पणी पाठवा."),
                        {"civic_waiting": {"step": "detail", "kind": req.kind, "ticket_id": req.ticket_id}})
        if req.kind == "resolve":
            detail = _say(lang, "Citizen confirmed satisfactory resolution.", "नागरिक ने समाधान की पुष्टि की।", "नागरिकाने निराकरणाची पुष्टी केली.")
        return _preview(req.kind, req.ticket_id, detail, row.get("updated_at"), lang)
    return None


def _commit_preview(db: Any, user: Any, preview: dict[str, Any], lang: str) -> tuple[str, dict[str, Any]]:
    """Apply a confirmed civic request using the existing case workflow."""
    from fastapi import HTTPException

    kind = preview.get("kind")
    tid = preview.get("ticket_id")
    detail = str(preview.get("detail") or "")
    request_id = str(preview.get("request_id") or "")
    if not request_id:
        return _say(lang, "Please prepare the request again.", "कृपया अनुरोध फिर तैयार करें।", "कृपया विनंती पुन्हा तयार करा."), {}
    try:
        if kind == "language" and detail in {"en", "hi", "mr"}:
            user.preferred_language = detail
            db.commit()
            return _say(detail, "Conversation language updated.", "बातचीत की भाषा बदल गई।", "संभाषणाची भाषा बदलली."), {}
        if kind == "notifications" and detail in {"on", "off"}:
            channels = dict(user.channels_json or {})
            channels["whatsapp"] = detail == "on"
            user.channels_json = channels
            db.commit()
            return _say(lang, "Optional WhatsApp updates preference saved.", "वैकल्पिक WhatsApp सूचना की पसंद सहेजी गई।",
                        "ऐच्छिक WhatsApp सूचनांची निवड जतन झाली."), {}
        if not tid or kind not in {"dispute", "resolve", "feedback", "escalate"}:
            return _say(lang, "Please prepare the request again.", "कृपया अनुरोध फिर तैयार करें।", "कृपया विनंती पुन्हा तयार करा."), {}

        from app.api.grievances import get_grievance, confirm_resolution, dispute_resolution, DisputeRequest
        row = get_grievance(ticket_id=tid, user=user, db=db)["ticket"]
        if row.get("updated_at") != preview.get("revision"):
            return _say(lang, "The case changed. Please prepare the request again.",
                        "शिकायत बदल गई है। अनुरोध फिर तैयार करें।", "तक्रार बदलली आहे. विनंती पुन्हा तयार करा."), {}
        if kind == "dispute":
            if str(row.get("status") or "").upper() not in _RESOLVED or len(detail.strip()) < 3:
                return _say(lang, "This case cannot be reopened from this request.", "इस अनुरोध से शिकायत दोबारा नहीं खुल सकती।",
                            "या विनंतीतून तक्रार पुन्हा उघडता येत नाही."), {}
            dispute_resolution(ticket_id=tid, body=DisputeRequest(reason=detail), user=user, db=db)
            return _say(lang, f"{tid} reopened for review.", f"{tid} समीक्षा के लिए फिर खोली गई।",
                        f"{tid} पुनर्तपासणीसाठी उघडली."), {}
        if kind == "resolve":
            if str(row.get("status") or "").upper() != "RESOLVED_PENDING_CITIZEN":
                return _say(lang, "This case is no longer awaiting confirmation.", "यह शिकायत अब पुष्टि की प्रतीक्षा में नहीं है।",
                            "या तक्रारीला आता पुष्टीची प्रतीक्षा नाही."), {}
            confirm_resolution(ticket_id=tid, user=user, db=db)
            return _say(lang, f"Resolution confirmed for {tid}.", f"{tid} के समाधान की पुष्टि हुई।",
                        f"{tid} च्या निराकरणाची पुष्टी झाली."), {}
        if kind == "feedback":
            from app.db.models import TicketTimeline
            rating = re.search(r"(?<!\d)([1-5१-५])(?!\d)", _ID.sub("", detail))
            if rating is None:
                return _say(lang, "Please provide a rating from 1 to 5.", "1 से 5 तक रेटिंग दें।", "१ ते ५ रेटिंग द्या."), {}
            event_id = "FB-" + request_id
            if db.get(TicketTimeline, event_id) is None:
                db.add(TicketTimeline(event_id=event_id, ticket_id=tid, event_type="CITIZEN_FEEDBACK",
                                      actor="CITIZEN", actor_id=user.user_id, actor_role="citizen",
                                      reasoning="Citizen submitted feedback.",
                                      details_json={"rating": int(rating.group(1)), "comment": detail[:600]}))
                db.commit()
            return _say(lang, f"Feedback recorded for {tid}.", f"{tid} की प्रतिक्रिया दर्ज हुई।",
                        f"{tid} चा अभिप्राय नोंदवला."), {}
        if kind == "escalate":
            from app.agents.action.agent import execute_tool
            result = execute_tool(db, tool="alert.create", params={
                "ticket_id": tid, "alert_type": "CITIZEN_ESCALATION_REQUEST", "level": "REQUESTED",
                "title": "Citizen requested escalation review", "message": detail,
            }, actor_type="CITIZEN", actor_id=user.user_id, actor_role="citizen", ticket_id=tid,
                idempotency_key="whatsapp-escalation-" + request_id,
                reasoning="Citizen requested escalation review through WhatsApp.")
            db.commit()
            if result.get("status") == "PENDING_APPROVAL":
                return _say(lang, f"Escalation request for {tid} is awaiting review.",
                            f"{tid} का अनुरोध समीक्षा की प्रतीक्षा में है।",
                            f"{tid} ची विनंती पुनर्तपासणीच्या प्रतीक्षेत आहे."), {}
            if result.get("alert_id") or result.get("idempotent_replay"):
                return _say(lang, f"Escalation review requested for {tid}.", f"{tid} के लिए वरिष्ठ समीक्षा का अनुरोध दर्ज हुआ।",
                            f"{tid} साठी वरिष्ठ पुनर्तपासणीची विनंती नोंदली."), {}
    except HTTPException:
        db.rollback()
    except Exception:
        db.rollback()
    return _say(lang, "The request could not be completed. Please check the case status or contact the service desk.",
                "अनुरोध पूरा नहीं हुआ। कृपया स्थिति जाँचें या सहायता केंद्र से संपर्क करें।",
                "विनंती पूर्ण झाली नाही. कृपया स्थिती पाहा किंवा मदत केंद्राशी संपर्क करा."), {}

