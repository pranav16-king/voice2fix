"""Intake Agent live voice analysis and localized Marathi/Hindi/English spoken reply builder."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.multilingual import detect_spoken_language, enrich_english_for_classification
from app.db.models import CategoryMaster, Department, Draft

_URGENCY_LABELS = {
    "LOW": {"en": "Low", "mr": "कमी", "hi": "कम"},
    "MEDIUM": {"en": "Medium", "mr": "मध्यम", "hi": "मध्यम"},
    "HIGH": {"en": "High", "mr": "उच्च", "hi": "उच्च"},
    "CRITICAL": {"en": "Critical", "mr": "अत्यंत तातडीचे", "hi": "अति गंभीर"},
}

_CATEGORY_TRANSLATIONS = {
    "Roads and Footpaths": {"mr": "रस्ते व पदपथ", "hi": "सड़कें और फुटपाथ"},
    "Water Supply": {"mr": "पाणी पुरवठा", "hi": "जल आपूर्ति"},
    "Sanitation and Waste": {"mr": "स्वच्छता व कचरा", "hi": "स्वच्छता और कचरा"},
    "Drainage and Sewerage": {"mr": "गटार व सांडपाणी", "hi": "नाली और सीवरेज"},
    "Street Lighting and Electricity": {"mr": "पथदिवे व वीज", "hi": "स्ट्रीट लाइट और बिजली"},
    "Public Health and Hygiene": {"mr": "सार्वजनिक आरोग्य", "hi": "सार्वजनिक स्वास्थ्य"},
    "Parks and Public Spaces": {"mr": "उद्याने व सार्वजनिक जागा", "hi": "पार्क और सार्वजनिक स्थान"},
    "Traffic and Transport": {"mr": "वाहतूक व परिवहन", "hi": "यातायात और परिवहन"},
    "Municipal Administration": {"mr": "महानगरपालिका प्रशासन", "hi": "नगर प्रशासन"},
}

_MISSING_DETAIL_LABELS = {
    "location": {
        "en": "exact street/area location",
        "mr": "अचूक ठिकाण किंवा रस्ता/भाग",
        "hi": "सटीक स्थान या गली/मोहल्ला",
    },
    "landmark_or_ward": {
        "en": "nearby landmark or ward number",
        "mr": "जवळची खूण किंवा प्रभाग क्रमांक",
        "hi": "पास का लैंडमार्क या वार्ड नंबर",
    },
    "more_description": {
        "en": "a brief detail of the issue",
        "mr": "समस्येचे थोडे अधिक वर्णन",
        "hi": "समस्या का थोड़ा और विवरण",
    },
}



def resolve_department_for_draft(db: Session, draft: Draft) -> str:
    """Resolve the real Department name from SQLite CategoryMaster / Department tables."""
    if draft.category_id:
        master = db.get(CategoryMaster, draft.category_id)
        if master is not None:
            dept = db.get(Department, master.responsible_department_id)
            if dept is not None and dept.department_name:
                return dept.department_name
            if master.responsible_department:
                return master.responsible_department
    if draft.category:
        master = (
            db.query(CategoryMaster)
            .filter(CategoryMaster.category == draft.category)
            .first()
        )
        if master is not None and master.responsible_department:
            return master.responsible_department
    return "District Grievance Coordination Cell"


def localize_category_label(category: str, lang: str) -> str:
    if lang in {"mr", "hi"} and category in _CATEGORY_TRANSLATIONS:
        return _CATEGORY_TRANSLATIONS[category][lang]
    return category


def build_live_voice_analysis_and_reply(
    db: Session,
    *,
    draft: Draft,
    transcript: str | None = None,
    stt_result: dict[str, Any] | None = None,
    is_patch: bool = False,
    changed_fields: list[str] | None = None,
) -> dict[str, Any]:
    """Build real grounded live voice analysis + localized chat & TTS response."""
    lang = draft.language if draft.language in {"en", "mr", "hi"} else "en"
    dept_name = resolve_department_for_draft(db, draft)
    cat_display = localize_category_label(draft.category or "General", lang)
    sub_display = draft.subcategory or ""
    issue_label = f"{cat_display} · {sub_display}" if sub_display and lang == "en" else cat_display
    urg_key = (draft.urgency or "MEDIUM").upper()
    urg_label = _URGENCY_LABELS.get(urg_key, _URGENCY_LABELS["MEDIUM"]).get(lang, urg_key)
    conf_pct = round(float(draft.confidence or 0.0) * 100)
    missing = [m for m in (draft.missing_details_json or []) if m != "photo_optional"]
    missing_prompts = [
        _MISSING_DETAIL_LABELS[m][lang]
        for m in missing
        if m in _MISSING_DETAIL_LABELS
    ]

    location_txt = (draft.location or "").strip()

    if is_patch:
        changed = changed_fields or ["details"]
        changed_str = ", ".join(changed)
        if lang == "mr":
            bot_message = (
                f"ठीक आहे! तुमचा मसुदा {draft.draft_id} (आवृत्ती {draft.version}) अपडेट केला आहे "
                f"({changed_str}). विभाग: {dept_name}, तातडी: {urg_label}."
            )
            speak_text = (
                f"मसुदा अपडेट केला आहे. संबंधित विभाग {dept_name} आणि तातडी {urg_label} आहे. "
                + (f"ठिकाण {location_txt} नोंदवले आहे. " if location_txt else "")
                + "खात्री असल्यास तक्रार नोंदवा."
            )
        elif lang == "hi":
            bot_message = (
                f"ठीक है! आपका ड्राफ्ट {draft.draft_id} (संस्करण {draft.version}) अपडेट कर दिया गया है "
                f"({changed_str})। विभाग: {dept_name}, प्राथमिकता: {urg_label}।"
            )
            speak_text = (
                f"ड्राफ्ट अपडेट हो गया है। संबंधित विभाग {dept_name} और प्राथमिकता {urg_label} है। "
                + (f"स्थान {location_txt} दर्ज किया गया है। " if location_txt else "")
                + "विवरण सही होने पर शिकायत सबमिट करें।"
            )
        else:
            bot_message = (
                f"Updated draft {draft.draft_id} (v{draft.version}) for {changed_str}. "
                f"Department: {dept_name}, Urgency: {urg_label}."
            )
            speak_text = (
                f"I have updated your draft. Assigned department is {dept_name} with {urg_label} urgency. "
                + (f"Location is set to {location_txt}. " if location_txt else "")
                + "Review and confirm whenever you are ready."
            )
    else:
        if lang == "mr":
            loc_line = f"ठिकाण: {location_txt}" if location_txt else "ठिकाण: अद्याप अस्पष्ट"
            ask_line = (
                f"पुढे जाण्यासाठी कृपया {', '.join(missing_prompts)} सांगा."
                if missing_prompts
                else "तुम्ही खालील मसुदा तपासून 'खात्री करून तक्रार नोंदवा' दाबू शकता किंवा फोटो जोडू शकता."
            )
            bot_message = (
                f"मी तुमची तक्रार समजून घेतली आहे.\n"
                f"• प्रकार: {issue_label} (अंदाज {conf_pct}%)\n"
                f"• विभाग: {dept_name} | तातडी: {urg_label}\n"
                f"• {loc_line}\n"
                f"{ask_line}"
            )
            speak_text = (
                f"तुमची {cat_display} विषयी तक्रार {dept_name} विभागासाठी {urg_label} तातडीने तयार केली आहे. "
                + (f"ठिकाण {location_txt} नोंदवले आहे. " if location_txt else "")
                + ask_line
            )
        elif lang == "hi":
            loc_line = f"स्थान: {location_txt}" if location_txt else "स्थान: अभी स्पष्ट नहीं"
            ask_line = (
                f"आगे बढ़ने के लिए कृपया {', '.join(missing_prompts)} बताएं।"
                if missing_prompts
                else "कृपया नीचे ड्राफ्ट जांचें, और सही होने पर शिकायत सबमिट करें या फ़ोटो जोड़ें।"
            )
            bot_message = (
                f"मैंने आपकी शिकायत समझ ली है।\n"
                f"• श्रेणी: {issue_label} (विश्वास {conf_pct}%)\n"
                f"• विभाग: {dept_name} | प्राथमिकता: {urg_label}\n"
                f"• {loc_line}\n"
                f"{ask_line}"
            )
            speak_text = (
                f"आपकी {cat_display} संबंधी शिकायत {dept_name} विभाग के लिए {urg_label} प्राथमिकता के साथ तैयार है। "
                + (f"स्थान {location_txt} दर्ज किया गया है। " if location_txt else "")
                + ask_line
            )
        else:
            loc_line = f"Location: {location_txt}" if location_txt else "Location: missing"
            ask_line = (
                f"Could you also share {', '.join(missing_prompts)}?"
                if missing_prompts
                else "Please review the draft below, attach an optional photo, and confirm to submit."
            )
            bot_message = (
                f"Live AI analysis ready for draft {draft.draft_id}:\n"
                f"• Category: {issue_label} ({conf_pct}% confidence)\n"
                f"• Department: {dept_name} | Urgency: {urg_label}\n"
                f"• {loc_line}\n"
                f"{ask_line}"
            )
            speak_text = (
                f"I understood your complaint under {cat_display}, routed to {dept_name} with {urg_label} urgency. "
                + (f"Location detected is {location_txt}. " if location_txt else "")
                + ask_line
            )

    sentiment = (draft.sentiment_json or {}).get("label", "NEUTRAL")
    analysis = {
        "detected_language": lang,
        "transcript": (transcript if transcript is not None else draft.description) or "",
        "category_id": draft.category_id,
        "category": draft.category,
        "subcategory": draft.subcategory,
        "department": dept_name,
        "urgency": draft.urgency,
        "location": location_txt,
        "sentiment": sentiment,
        "confidence": round(float(draft.confidence or 0.0), 4),
        "missing_details": list(draft.missing_details_json or []),
        "stt_provider": (stt_result or {}).get("provider", "text_input"),
        "model": (stt_result or {}).get("model", "multilingual-nlp-v1"),
        "verified": False,
    }
    return {
        "bot_message": bot_message,
        "speak_text": speak_text,
        "analysis": analysis,
    }
