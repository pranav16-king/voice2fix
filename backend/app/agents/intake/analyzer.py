"""Intake Agent live voice analysis and dynamic chunked multilingual reply builder (zero hardcoded translations)."""

from __future__ import annotations

from typing import Any

from app.core.mongo_orm import Session

from app.core.translate import translate_text, translate_texts
from app.db.models import CategoryMaster, Department, Draft

_MISSING_DETAIL_PHRASES = {
    "location": "exact street/area location",
    "landmark_or_ward": "nearby landmark or ward number",
    "more_description": "a brief detail of the issue",
}


def _resolve_response_language(response_language: str | None, draft_language: str) -> str:
    norm = (response_language or "").strip().lower()
    if norm in {"en", "mr", "hi"}:
        return norm
    return draft_language if draft_language in {"en", "mr", "hi"} else "en"


def draft_routing(db: Session, draft: Draft) -> dict[str, Any]:
    """Use only the selected leaf. Sibling leaves may have different owners."""
    master = db.get(CategoryMaster, draft.category_id) if draft.category_id else None
    dept = db.get(Department, master.responsible_department_id) if master else None
    if dept and (not dept.is_active or dept.department_id == "D009"):
        dept = None
    return {
        "category_id": draft.category_id,
        "category": master.category if master else draft.category,
        "subcategory": master.subcategory if master else draft.subcategory,
        "department_id": dept.department_id if dept else None,
        "department": dept.department_name if dept else None,
        "sla_days": master.sla_days if master else None,
        "sensitive": bool(master.sensitive) if master else False,
        "identity_hiding": bool(master.identity_hiding) if master else False,
        "auto_resolution_allowed": bool(master.auto_resolution_allowed) if master else False,
    }


def resolve_department_for_draft(db: Session, draft: Draft) -> str:
    return draft_routing(db, draft)["department"] or "Unassigned pending Category Master match"


def localize_category_label(category: str, lang: str, db: Session | None = None) -> str:
    """Translate category name dynamically using GoogleTranslator + cache when lang != 'en'."""
    if not category or not lang or lang == "en":
        return category
    translated, _prov = translate_text(category, source="en", target=lang, db=db)
    return translated or category


def build_live_voice_analysis_and_reply(
    db: Session,
    *,
    draft: Draft,
    transcript: str | None = None,
    stt_result: dict[str, Any] | None = None,
    is_patch: bool = False,
    changed_fields: list[str] | None = None,
    response_language: str | None = None,
    readiness: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build real grounded live voice analysis + dynamically translated officer reply."""
    payload = draft.payload_json or {}
    mem = payload.get("memory") if isinstance(payload.get("memory"), dict) else {}
    facts = mem.get("facts") if isinstance(mem.get("facts"), dict) else {}
    draft_lang = draft.language if draft.language in {"en", "mr", "hi"} else "en"
    lang = _resolve_response_language(response_language or payload.get("response_language"), draft_lang)
    routing = draft_routing(db, draft)
    dept_name = routing["department"] or "Unassigned pending Category Master match"
    cat_raw = draft.category or "General"
    sub_display = draft.subcategory or ""
    issue_label = f"{cat_raw} · {sub_display}" if sub_display else cat_raw
    snap = payload.get("analysis_snapshot") if isinstance(payload.get("analysis_snapshot"), dict) else {}
    pri_val = str(snap.get("priority") or draft.urgency or "MEDIUM").strip().upper()
    pri_label = pri_val.capitalize()
    pri_score = snap.get("priority_score")
    conf_pct = round(float(draft.confidence or 0.0) * 100)
    location_txt = (draft.location or "").strip()
    conv_state = str((readiness or {}).get("conversation_state") or mem.get("conversation_state") or "COLLECTING_DETAILS")
    next_q = (readiness or {}).get("next_question") or mem.get("last_asked_question")
    ready_for_review = bool((readiness or {}).get("ready_for_review")) or conv_state in {
        "READY_FOR_REVIEW",
        "AWAITING_CITIZEN_CONFIRMATION",
    }

    if is_patch:
        changed = changed_fields or ["details"]
        changed_str = ", ".join(changed)
        if next_q:
            bot_message_en = (
                f"Updated draft {draft.draft_id} (v{draft.version}) for {changed_str}. "
                f"{next_q}"
            )
            speak_text_en = f"Updated {changed_str}. {next_q}"
        else:
            bot_message_en = (
                f"Updated draft {draft.draft_id} (v{draft.version}) for {changed_str}. "
                f"Department: {dept_name}, Priority: {pri_label}. "
                "Please review the updated draft and say 'Submit grievance' to submit, or tell me if you want to change anything."
            )
            speak_text_en = (
                f"I updated your draft for {changed_str}. Please review it and say Submit grievance if everything is correct."
            )
    elif ready_for_review and not next_q:
        loc_line = f"Location: {location_txt}" if location_txt else "Location: missing"
        bot_message_en = (
            f"I have collected the required information and prepared draft {draft.draft_id} (v{draft.version}) for your review:\n"
            f"• Category: {issue_label} ({conf_pct}% confidence)\n"
            f"• Department: {dept_name} | Priority: {pri_label}\n"
            f"• {loc_line}\n"
            "Please review the details. You can say 'Submit grievance' to submit it, or tell me if you want to change anything."
        )
        speak_text_en = (
            f"Your {cat_raw} draft is ready for review, assigned to {dept_name}. "
            "Please check the details and say Submit grievance to submit, or tell me what to change."
        )
    else:
        loc_line = f"Location: {location_txt}" if location_txt else "Location: missing"
        ask_line = str(next_q or "Could you tell me the locality and taluka where this issue is happening?").strip()
        bot_message_en = (
            f"Draft {draft.draft_id} (v{draft.version}) updated:\n"
            f"• Category: {issue_label} ({conf_pct}% confidence)\n"
            f"• Department: {dept_name} | Priority: {pri_label}\n"
            f"• {loc_line}\n"
            f"{ask_line}"
        )
        speak_text_en = (
            f"Routed to {dept_name}. {ask_line}"
            if int(draft.version or 1) == 1
            else ask_line
        )

    if lang != "en":
        tr_res = translate_texts([bot_message_en, speak_text_en], source="en", target=lang, db=db)
        translated = tr_res.get("translations") or [bot_message_en, speak_text_en]
        bot_message = translated[0] if len(translated) > 0 and translated[0] else bot_message_en
        speak_text = translated[1] if len(translated) > 1 and translated[1] else speak_text_en
    else:
        bot_message = bot_message_en
        speak_text = speak_text_en

    sentiment = (draft.sentiment_json or {}).get("label", "NEUTRAL")
    detected_speech_lang = payload.get("detected_speech_language") or draft_lang
    confirmed_speech_lang = payload.get("confirmed_speech_language") or draft_lang
    analysis = {
        "detected_language": confirmed_speech_lang,
        "detected_speech_language": detected_speech_lang,
        "confirmed_speech_language": confirmed_speech_lang,
        "response_language": lang,
        "draft_language": draft_lang,
        "transcript": (transcript if transcript is not None else draft.description) or "",
        "verbatim_transcript": payload.get("verbatim_transcript"),
        "corrected_transcript": payload.get("corrected_transcript") or draft.description or "",
        "duration_text": payload.get("duration_text"),
        "issue_duration": payload.get("issue_duration") or (
            (payload.get("analysis_snapshot") or {}).get("issue_duration")
            if isinstance(payload.get("analysis_snapshot"), dict)
            else None
        ),
        "affected_people": payload.get("affected_people") or (
            (payload.get("analysis_snapshot") or {}).get("affected_people")
            if isinstance(payload.get("analysis_snapshot"), dict)
            else None
        ),
        "affected_households": payload.get("affected_households"),
        "affected_households_unit": payload.get("affected_households_unit") or (
            (payload.get("analysis_snapshot") or {}).get("affected_households_unit")
            if isinstance(payload.get("analysis_snapshot"), dict)
            else None
        ),
        "affected_scope": payload.get("affected_scope") or (
            (payload.get("analysis_snapshot") or {}).get("affected_scope")
            if isinstance(payload.get("analysis_snapshot"), dict)
            else None
        ),
        "category_id": draft.category_id,
        "category": draft.category,
        "subcategory": draft.subcategory,
        "department_id": routing["department_id"],
        "department": dept_name,
        "sla_days": routing["sla_days"],
        "sensitive": routing["sensitive"],
        "identity_hiding": routing["identity_hiding"],
        "auto_resolution_allowed": routing["auto_resolution_allowed"],
        "urgency": draft.urgency,
        "priority": pri_val,
        "priority_band": pri_val,
        "priority_score": pri_score,
        "location": location_txt,
        "district": str(facts.get("district") or "").strip(),
        "landmark": str(facts.get("landmark") or "").strip(),
        "street": str(facts.get("street") or "").strip(),
        "conversation_state": conv_state,
        "broad_location_taluka": (draft.broad_location_taluka or "").strip(),
        "broad_location_locality": (draft.broad_location_locality or "").strip(),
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
