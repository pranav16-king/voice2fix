"""Speech-friendly trilingual (EN / HI / MR) response formatters for Exotel voice calls.

No Markdown symbols or emojis so IVR/TTS engines pronounce replies cleanly and naturally.
"""

from __future__ import annotations

import re
from typing import Any

from app.db.models import Ticket, TicketTimeline

_MD_NOISE_RE = re.compile(r"[*_`#•━]+")
_URL_RE = re.compile(r"https?://\S+")
_MULTI_SPACE_RE = re.compile(r"\s+")
_EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\U00002600-\U000027BF"
    "\U0000FE0F"
    "]+",
    flags=re.UNICODE,
)


def _norm_lang(lang: str | None) -> str:
    code = str(lang or "en").strip().lower().split("-", 1)[0]
    return code if code in {"en", "hi", "mr"} else "en"


def sanitize_for_speech(text: str | None) -> str:
    """Strip markdown formatting, emojis, and raw URLs for clean spoken playback."""
    cleaned = _URL_RE.sub("", str(text or ""))
    cleaned = _EMOJI_RE.sub(" ", cleaned)
    cleaned = _MD_NOISE_RE.sub(" ", cleaned)
    cleaned = cleaned.replace("|", ", ").replace("·", ", ")
    return _MULTI_SPACE_RE.sub(" ", cleaned).strip()


def language_menu_segments() -> list[tuple[str, str]]:
    """Native-voice segments for the post-welcome language selection prompt (MR / HI / EN)."""
    return [
        ("en", "Welcome to Voice2Fix citizen grievance helpline."),
        ("mr", "मराठीसाठी एक दाबा किंवा मराठी बोला."),
        ("hi", "हिंदी के लिए दो दबाएँ या हिंदी बोलें."),
        ("en", "For English, press 3 or say English."),
    ]


def format_language_menu() -> str:
    """Plain-text form of the trilingual language selector prompt."""
    return " ".join(txt for _lang, txt in language_menu_segments())


def format_language_selected(
    lang: str,
    *,
    profile_name: str | None = None,
    has_open_draft: bool = False,
) -> str:
    lk = _norm_lang(lang)
    greet = f" {profile_name.strip()}" if profile_name and not profile_name.startswith("WhatsApp Citizen") else ""
    if lk == "mr":
        extra = " तुमचा एक सक्रिय मसुदा तयार आहे. सबमिट करण्यासाठी एक दाबा." if has_open_draft else ""
        return (
            f"तुम्ही मराठी निवडली आहे{greet}. कृपया तुमची समस्या बोला, "
            f"जुन्या तक्रारींसाठी शून्य दाबा, किंवा भाषा बदलण्यासाठी नऊ दाबा.{extra}"
        )
    if lk == "hi":
        extra = " आपका एक सक्रिय ड्राफ्ट तैयार है। सबमिट करने के लिए एक दबाएँ।" if has_open_draft else ""
        return (
            f"आपने हिंदी चुनी है{greet}। कृपया अपनी समस्या बोलें, "
            f"पुरानी शिकायतों के लिए शून्य दबाएँ, या भाषा बदलने के लिए नौ दबाएँ।{extra}"
        )
    extra = " You have an open draft synced from your account. Press 1 to submit." if has_open_draft else ""
    return (
        f"English selected{greet}. Please describe your issue after the beep, "
        f"press 0 for grievance history, or press 9 to change language.{extra}"
    )


def format_voice_welcome(
    lang: str | None = "en",
    *,
    profile_name: str | None = None,
    has_open_draft: bool = False,
) -> str:
    lk = _norm_lang(lang)
    greet = f" {profile_name.strip()}" if profile_name and not profile_name.startswith("WhatsApp Citizen") else ""
    if lk == "mr":
        extra = " तुमचा एक सक्रिय मसुदा तयार आहे. ऐकण्यासाठी आणि सबमिट करण्यासाठी एक दाबा." if has_open_draft else ""
        return (
            f"नमस्कार{greet}, Voice2Fix नागरी तक्रार हेल्पलाईनवर तुमचे स्वागत आहे. "
            f"कृपया तुमची समस्या थोडक्यात सांगा, किंवा जुन्या तक्रारींसाठी शून्य दाबा.{extra}"
        )
    if lk == "hi":
        extra = " आपका एक सक्रिय ड्राफ्ट तैयार है। सबमिट करने के लिए एक दबाएँ।" if has_open_draft else ""
        return (
            f"नमस्ते{greet}, Voice2Fix नागरिक शिकायत हेल्पलाइन में आपका स्वागत है। "
            f"कृपया अपनी समस्या बताएं, या पुरानी शिकायतों के लिए शून्य दबाएँ।{extra}"
        )
    extra = " You have an open draft synced from your account. Press 1 to confirm and submit." if has_open_draft else ""
    return (
        f"Welcome{greet} to the Voice2Fix citizen grievance helpline. "
        f"Please describe your issue after the beep, or press 0 to hear your grievance history.{extra}"
    )


def format_voice_draft(
    draft_dict: dict[str, Any],
    lang: str | None = "en",
    *,
    source_label: str | None = None,
) -> str:
    lk = _norm_lang(lang)
    cat = sanitize_for_speech(draft_dict.get("category") or draft_dict.get("subcategory") or "civic issue")
    loc = sanitize_for_speech(draft_dict.get("location") or draft_dict.get("broad_location_locality") or "")
    missing = [str(m) for m in (draft_dict.get("missing_details") or []) if m and m != "photo_optional"]
    status = str(draft_dict.get("status") or "").upper()
    sync_note = f" {sanitize_for_speech(source_label)}." if source_label else ""

    if lk == "mr":
        loc_part = f" ठिकाण {loc}." if loc else ""
        if missing:
            need = ", ".join(m.replace("_", " ") for m in missing[:3])
            return f"तुमचा मसुदा {cat} साठी तयार आहे.{loc_part} कृपया अधिक माहिती द्या: {need}.{sync_note}"
        return (
            f"तुमचा {cat} चा मसुदा तयार आहे.{loc_part}{sync_note} "
            "सबमिट करण्यासाठी एक दाबा, बदलण्यासाठी दोन, ठिकाण बदलण्यासाठी तीन, सुधारण्यासाठी चार किंवा रद्द करण्यासाठी पाच दाबा."
        )
    if lk == "hi":
        loc_part = f" स्थान {loc}." if loc else ""
        if missing:
            need = ", ".join(m.replace("_", " ") for m in missing[:3])
            return f"आपका ड्राफ्ट {cat} के लिए तैयार है।{loc_part} कृपया यह जानकारी बताएं: {need}।{sync_note}"
        return (
            f"आपका {cat} का ड्राफ्ट तैयार है।{loc_part}{sync_note} "
            "सबमिट करने के लिए एक दबाएँ, संपादित करने के लिए दो, स्थान बदलने के लिए तीन, सुधारने के लिए चार, या रद्द करने के लिए पाँच दबाएँ।"
        )
    loc_part = f" at {loc}" if loc else ""
    if missing or status == "NEEDS_INFO":
        need = ", ".join(m.replace("_", " ") for m in missing[:3])
        return f"I noted your {cat} complaint{loc_part}.{sync_note} Please tell me: {need}."
    return (
        f"Your {cat} grievance draft{loc_part} is ready.{sync_note} "
        "Press 1 to submit, 2 to edit, 3 to change location, 4 to polish, or 5 to cancel."
    )


def format_voice_submission(sub_res: dict[str, Any], lang: str | None = "en") -> str:
    lk = _norm_lang(lang)
    tid = str(sub_res.get("ticket_id") or "").strip()
    dept = sanitize_for_speech(sub_res.get("department") or "the concerned department")
    spoken_tid = " ".join(tid) if tid else ""
    if lk == "mr":
        return f"तुमची तक्रार यशस्वीरित्या नोंदवली गेली आहे. तुमचा तक्रार क्रमांक {tid} आहे. संबंधित विभाग {dept}."
    if lk == "hi":
        return f"आपकी शिकायत दर्ज हो गई है। आपका शिकायत नंबर {tid} है। संबंधित विभाग {dept}।"
    return f"Your grievance has been submitted successfully. Your tracking ID is {tid or spoken_tid}, routed to {dept}."


def format_voice_history(tickets: list[Ticket], lang: str | None = "en") -> str:
    lk = _norm_lang(lang)
    if not tickets:
        return {
            "mr": "तुमच्या खात्यावर अद्याप कोणतीही तक्रार नोंदवलेली नाही.",
            "hi": "आपके खाते में अभी कोई शिकायत दर्ज नहीं है।",
            "en": "There are no grievances registered under your account yet.",
        }[lk]
    top = tickets[:3]
    parts = []
    for t in top:
        st = sanitize_for_speech(str(t.status or "RECEIVED").replace("_", " ").lower())
        cat = sanitize_for_speech(t.category or "grievance")
        parts.append(f"{t.ticket_id}, {cat}, status {st}")
    joined = ". ".join(parts)
    if lk == "mr":
        return f"तुमच्याकडे एकूण {len(tickets)} तक्रारी आहेत. अलीकडील तक्रारी: {joined}."
    if lk == "hi":
        return f"आपके पास कुल {len(tickets)} शिकायतें हैं। हाल की शिकायतें: {joined}।"
    return f"You have {len(tickets)} grievances. Most recent: {joined}."


def format_voice_ticket(
    ticket: Ticket,
    timeline: list[TicketTimeline],
    lang: str | None = "en",
    *,
    multi_dept_bundle: dict[str, Any] | None = None,
) -> str:
    lk = _norm_lang(lang)
    restricted = bool(
        getattr(ticket, "restricted", False)
        or getattr(ticket, "sensitive", False)
        or getattr(ticket, "identity_hiding", False)
    )
    st = sanitize_for_speech(str(ticket.status or "RECEIVED").replace("_", " ").lower())
    if restricted:
        return {
            "mr": f"तक्रार {ticket.ticket_id} सध्या {st} स्थितीत आहे. सुरक्षिततेसाठी तपशील अॅपमध्ये तपासा.",
            "hi": f"शिकायत {ticket.ticket_id} अभी {st} स्थिति में है। सुरक्षा कारणों से विवरण ऐप में देखें।",
            "en": f"Grievance {ticket.ticket_id} is currently {st}. Protected details are hidden; please check the app.",
        }[lk]
    dept = sanitize_for_speech(ticket.department or "concerned department")
    base = {
        "mr": f"तक्रार {ticket.ticket_id} सध्या {st} स्थितीत आहे. विभाग {dept}.",
        "hi": f"शिकायत {ticket.ticket_id} अभी {st} स्थिति में है। विभाग {dept}।",
        "en": f"Grievance {ticket.ticket_id} is currently {st}, assigned to {dept}.",
    }[lk]
    if multi_dept_bundle and multi_dept_bundle.get("work_orders"):
        pct = int(multi_dept_bundle.get("progress_pct") or 0)
        count = len(multi_dept_bundle.get("work_orders") or [])
        base += f" Multi-department progress is {pct} percent across {count} linked tasks."
    elif timeline:
        latest = sanitize_for_speech(getattr(timeline[0], "reasoning", None) or getattr(timeline[0], "event_type", None) or "")
        if latest:
            base += f" Latest update: {latest}."
    return base


def format_voice_status_notification(
    ticket: Ticket,
    *,
    status_to: str,
    message: str,
    restricted: bool,
    lang: str | None = "en",
) -> str:
    lk = _norm_lang(lang)
    if restricted:
        return {
            "mr": f"Voice2Fix वर तुमच्या तक्रार क्रमांक {ticket.ticket_id} बद्दल नवीन अपडेट आहे. कृपया अॅपमध्ये तपासा.",
            "hi": f"Voice2Fix पर आपकी शिकायत {ticket.ticket_id} के बारे में नया अपडेट है। कृपया ऐप में देखें।",
            "en": f"There is a new update on your Voice2Fix grievance {ticket.ticket_id}. Please check the app for details.",
        }[lk]
    clean_msg = sanitize_for_speech(message)[:220]
    clean_st = sanitize_for_speech(str(status_to or ticket.status or "").replace("_", " ").lower())
    if lk == "mr":
        return f"तक्रार {ticket.ticket_id} ची स्थिती आता {clean_st} आहे. {clean_msg}"
    if lk == "hi":
        return f"शिकायत {ticket.ticket_id} की स्थिति अब {clean_st} है। {clean_msg}"
    return f"Update on grievance {ticket.ticket_id}: status is now {clean_st}. {clean_msg}"
