"""Safe, explainable civic-photo triage layered over the existing vision provider."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.core.image_forensics import fingerprint
from app.core.llm import get_llm_client
from app.core.media import resolve_local_media_path
from app.core.mongo_orm import Session
from app.db.models import Attachment, CategoryMaster, Department


def _taxonomy_rows(db: Session) -> list[dict[str, Any]]:
    return [
        {
            "category_id": row.category_id,
            "category": row.category,
            "subcategory": row.subcategory,
            "responsible_department_id": row.responsible_department_id,
            "responsible_department": row.responsible_department,
            "sla_days": row.sla_days,
        }
        for row in db.query(CategoryMaster).all()
        if row.category and row.subcategory
    ]


def analyze_civic_photo(
    db: Session,
    attachment: Attachment,
    *,
    draft_context: str = "",
    categories: list[dict[str, Any]] | None = None,
    location_context: dict[str, str] | None = None,
    original_image_bytes: bytes | None = None,
) -> dict[str, Any]:
    """Create a provisional vision report from the EXIF-stripped, privacy-filtered stored image."""
    image_bytes = resolve_local_media_path(attachment.filename).read_bytes()
    taxonomy = categories if categories is not None else _taxonomy_rows(db)
    ai = get_llm_client("intake").analyze_image(
        image_bytes,
        content_type=attachment.content_type or "image/jpeg",
        draft_context=draft_context,
        mode="intake",
        categories=taxonomy,
    )

    quality: dict[str, Any]
    authenticity: dict[str, Any]
    try:
        facts = fingerprint(original_image_bytes or image_bytes)
        quality = {
            "width": int((facts.get("size") or [0, 0])[0]),
            "height": int((facts.get("size") or [0, 0])[1]),
            "blur_score": facts.get("blur"),
            "brightness_score": facts.get("brightness"),
            "issues": list(facts.get("quality_issues") or []),
            "usable_for_review": not bool(facts.get("quality_issues")),
        }
        exif = facts.get("exif") or {}
        authenticity = {
            "status": "EDIT_METADATA_HINT" if exif.get("edited_hint") else "NO_EDIT_HINT_FOUND",
            "edited_software_hint": bool(exif.get("edited_hint")),
            "metadata_is_not_proof": True,
            "note": "EXIF metadata can be absent or changed; this is not a manipulation verdict.",
        }
    except Exception:
        quality = {"issues": ["quality check unavailable"], "usable_for_review": None}
        authenticity = {
            "status": "UNABLE_TO_DETERMINE",
            "edited_software_hint": None,
            "metadata_is_not_proof": True,
            "note": "Image metadata could not be checked.",
        }

    exact_duplicates = [
        row for row in db.query(Attachment).filter(Attachment.sha256 == attachment.sha256).all()
        if row.att_id != attachment.att_id
    ]
    issue_rows = ai.get("detected_issues") if isinstance(ai.get("detected_issues"), list) else []
    emergency_review_required = any(
        isinstance(issue, dict)
        and (str(issue.get("severity") or "").upper() == "P1"
             or str(issue.get("emergency_risk") or "").upper() == "YES")
        for issue in issue_rows
    )
    departments: list[dict[str, str]] = []
    seen_departments: set[str] = set()
    for issue in issue_rows:
        if not isinstance(issue, dict):
            continue
        dept_id, dept_name = issue.get("department_id"), issue.get("department")
        if dept_id and dept_id not in seen_departments:
            departments.append({"department_id": str(dept_id), "department": str(dept_name or "")})
            seen_departments.add(str(dept_id))

    matched_category_ids = {
        category_id
        for category_id in [ai.get("suggested_category_id"), *(
            issue.get("category_id") for issue in issue_rows if isinstance(issue, dict)
        )]
        if category_id
    }
    assignment_recommendations = [
        {
            "category_id": row.get("category_id"),
            "department_id": row.get("responsible_department_id"),
            "department": row.get("responsible_department"),
            "officer_assignment": "Resolve through the existing jurisdiction, RBAC and availability workflow.",
        }
        for row in taxonomy
        if row.get("category_id") in matched_category_ids
    ]
    # Fuse place data locally. Ward/locality values are never added to the external vision prompt.
    location_values = {
        str(value).strip().casefold()
        for key, value in (location_context or {}).items()
        if key in {"ward", "locality", "taluka", "location_id"} and str(value).strip()
    }
    for recommendation in assignment_recommendations:
        department_id = recommendation.get("department_id")
        department = db.get(Department, str(department_id)) if department_id else None
        raw_jurisdictions = department.jurisdictions_json if department else []
        jurisdiction_values = (
            {str(value).strip().casefold() for value in raw_jurisdictions if str(value).strip()}
            if isinstance(raw_jurisdictions, list) else set()
        )
        if department and department.jurisdiction_mapping:
            jurisdiction_values.update(
                token.strip().casefold()
                for token in department.jurisdiction_mapping.replace(";", ",").split(",")
                if token.strip()
            )
        recommendation["jurisdiction_match"] = (
            "MATCH" if location_values and jurisdiction_values & location_values
            else "NO_MATCH" if location_values and jurisdiction_values
            else "NOT_CONFIGURED"
        )
        recommendation["jurisdiction_reason"] = (
            "Reported locality matches this department's configured service area."
            if recommendation["jurisdiction_match"] == "MATCH"
            else "The location needs staff review against this department's service area."
        )

    return {
        **ai,
        "report_type": "PRELIMINARY_CIVIC_PHOTO_TRIAGE",
        "report_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "image_quality": quality,
        "image_authenticity": authenticity,
        "privacy_redaction": dict(attachment.privacy_redaction_json or {}),
        "duplicate_image": {
            "exact_match_found": bool(exact_duplicates),
            "exact_match_count": len(exact_duplicates),
            "method": "sha256 of EXIF-stripped, privacy-filtered image",
            "meaning": "A repeated image is a review signal, not proof of fraud or a duplicate grievance.",
        },
        "recommended_departments": departments,
        "assignment_recommendations": assignment_recommendations,
        "reported_location_context": dict(location_context or {}),
        "multimodal_fusion": {
            "image_used": True,
            "complaint_text_or_voice_transcript_used": bool(draft_context.strip()),
            "location_used_locally": bool(location_values),
            "method": "vision-language image/text triage with local jurisdiction and category fusion",
            "structured_location_context_shared_with_external_provider": False,
            "all_claims_are_provisional": True,
        },
        "multi_issue_detected": len(issue_rows) > 1,
        "multi_department_review_required": len(departments) > 1,
        "emergency_review_required": emergency_review_required,
        "authority_mapping": {
            "source": "active category registry",
            "officer_assignment": "not inferred from the photograph; use the existing jurisdiction and assignment workflow",
            "jurisdiction": "must be resolved from the reported location and configured jurisdiction rules",
        },
        "human_review_required": True,
        "verified": False,
    }
