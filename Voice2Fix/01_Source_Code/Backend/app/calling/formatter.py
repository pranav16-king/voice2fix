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
_SCARY_OR_TECH_RE = re.compile(
    r"\b(?:"
    r"groq|gemini|openrouter|traceback|stack\s*trace|rate[\s-]*limit(?:ed)?|"
    r"api[\s-]*(?:key|error|limit|timeout|quota)|"
    r"internal\s+server\s+error|service\s+unavailable|network\s+error|system\s+error|unknown\s+error|http\s+error|"
    r"http\s*[45]\d\d|status\s*code\s*[45]\d\d|"
    r"timed?\s*out|timeout|cancell?ed(?:error)?|cancellation(?:error)?|"
    r"exception|jsondecodeerror|keyerror|valueerror|runtimeerror|typeerror|nonetype|"
    r"mongodb|redis|qdrant"
    r")\b|error:\s",
    re.IGNORECASE,
)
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
        "Press 1 or say yes to submit, press 2 to edit, 3 to change location, 4 to polish, or 5 to remove."
    )


def format_voice_submission(sub_res: dict[str, Any], lang: str | None = "en") -> str:
    lk = _norm_lang(lang)
    tid = str(sub_res.get("ticket_id") or "").strip()
    dept = sanitize_for_speech(sub_res.get("department") or "the concerned department")
    spoken_tid = " ".join(tid) if tid else ""
    if lk == "mr":
        return (
            f"तुमची तक्रार यशस्वीरित्या नोंदवली गेली आहे. तुमचा तक्रार क्रमांक {tid} आहे. संबंधित विभाग {dept}. "
            "तुम्ही आता कॉल कट करू शकता, नवीन तक्रारीसाठी बोला, किंवा इतिहासासाठी शून्य दाबा."
        )
    if lk == "hi":
        return (
            f"आपकी शिकायत दर्ज हो गई है। आपका शिकायत नंबर {tid} है। संबंधित विभाग {dept}। "
            "आप अब कॉल काट सकते हैं, नई शिकायत बोल सकते हैं, या इतिहास के लिए शून्य दबाएँ।"
        )
    return (
        f"Your grievance has been submitted successfully. Your tracking ID is {tid or spoken_tid}, routed to {dept}. "
        "You may hang up now, say bye to end the call, press 0 for history, or describe a new grievance."
    )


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


def format_missing_caller_id() -> str:
    return (
        "We could not detect your phone number for this call. "
        "Please call again with caller ID enabled or use the Voice2Fix mobile app or WhatsApp helpline."
    )


def format_progress_prompt(lang: str | None = "en") -> str:
    return {
        "mr": "मी तपासत आहे. कृपया थोडा वेळ थांबा.",
        "hi": "मैं जाँच कर रही हूँ। कृपया थोड़ा इंतज़ार करें।",
        "en": "I'm checking that for you. Please stay on the line.",
    }[_norm_lang(lang)]


def format_voice_retry_prompt(lang: str | None = "en") -> str:
    return {
        "mr": "माफ करा, मला तुमचे बोलणे नीट समजले नाही. कृपया तुमची समस्या पुन्हा एकदा हळू सांगा.",
        "hi": "माफ़ कीजिए, मैं आपकी बात ठीक से समझ नहीं पाई। कृपया अपनी समस्या एक बार फिर धीरे से बताएं।",
        "en": "I'm sorry, I didn't catch that clearly. Please repeat your issue once more.",
    }[_norm_lang(lang)]


def format_invalid_dtmf_prompt(lang: str | None = "en") -> str:
    return {
        "mr": "अवैध पर्याय. मसुदा सबमिटसाठी एक, बदलण्यासाठी दोन, ठिकाणासाठी तीन, सुधारणेसाठी चार, रद्द करण्यासाठी पाच, इतिहासासाठी शून्य किंवा भाषा बदलण्यासाठी नऊ दाबा.",
        "hi": "अमान्य विकल्प। ड्राफ्ट सबमिट के लिए एक, संपादन के लिए दो, स्थान के लिए तीन, सुधारने के लिए चार, रद्द करने के लिए पाँच, इतिहास के लिए शून्य या भाषा बदलने के लिए नौ दबाएँ।",
        "en": "That key is not recognized. Press 1 to submit, 2 to edit, 3 for location, 4 to polish, 5 to cancel, 0 for history, or 9 to change language.",
    }[_norm_lang(lang)]


def format_no_open_draft_prompt(lang: str | None = "en") -> str:
    return {
        "mr": "सध्या कोणताही सक्रिय मसुदा नाही. कृपया तुमची समस्या बोला, जुन्या तक्रारींसाठी शून्य दाबा, किंवा भाषा बदलण्यासाठी नऊ दाबा.",
        "hi": "अभी कोई खुला ड्राफ्ट नहीं है। कृपया अपनी समस्या बोलें, पुरानी शिकायतों के लिए शून्य दबाएँ, या भाषा बदलने के लिए नौ दबाएँ।",
        "en": "There is no open draft right now. Please describe your issue, press 0 for grievance history, or press 9 to change language.",
    }[_norm_lang(lang)]


def format_edit_draft_prompt(lang: str | None = "en") -> str:
    return {
        "mr": "कृपया मसुद्यात काय बदलायचे आहे ते बोला.",
        "hi": "कृपया बताएं कि ड्राफ्ट में क्या बदलना है।",
        "en": "Please tell me what you would like to update in your grievance draft.",
    }[_norm_lang(lang)]


def format_change_location_prompt(lang: str | None = "en") -> str:
    return {
        "mr": "कृपया तक्रारीचे नवीन ठिकाण आणि तालुका सांगा.",
        "hi": "कृपया शिकायत का नया स्थान और तालुका बताएं।",
        "en": "Please say the updated locality, landmark, and taluka for your grievance.",
    }[_norm_lang(lang)]


def contains_scary_or_tech_jargon(text: str | None) -> bool:
    """Return True when text contains provider names, errors, timeouts, or cancellation jargon."""
    return bool(_SCARY_OR_TECH_RE.search(str(text or "")))


def safe_spoken_text(
    text: str | None,
    lang: str | None = "en",
    *,
    fallback: str | None = None,
) -> str:
    """Sanitize speech text and swap in a calm conversational prompt if technical jargon appears."""
    clean = sanitize_for_speech(text)
    if clean and not contains_scary_or_tech_jargon(clean):
        return clean
    return sanitize_for_speech(fallback) if fallback else format_voice_retry_prompt(lang)


_STATIC_CACHEABLE_PROMPTS: frozenset[str] = frozenset(
    sanitize_for_speech(p)
    for p in (
        format_language_menu(),
        *(text for _, text in language_menu_segments()),
        format_missing_caller_id(),
        *(
            prompt
            for lang in ("en", "hi", "mr")
            for prompt in (
                format_language_selected(lang),
                format_language_selected(lang, has_open_draft=True),
                format_voice_welcome(lang, has_open_draft=True),
                format_progress_prompt(lang),
                format_voice_welcome(lang),
                format_invalid_dtmf_prompt(lang),
                format_no_open_draft_prompt(lang),
                format_voice_history([], lang),
                format_voice_retry_prompt(lang),
                format_edit_draft_prompt(lang),
                format_change_location_prompt(lang),
            )
        ),
    )
)


def is_static_cacheable_prompt(text: str | None) -> bool:
    """Return True only for exact known static, non-PII calling prompts safe for shared Redis L2."""
    clean = sanitize_for_speech(text)
    return bool(clean) and clean in _STATIC_CACHEABLE_PROMPTS
