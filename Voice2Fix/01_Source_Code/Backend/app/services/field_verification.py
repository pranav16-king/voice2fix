"""Extension 04: field evidence, automatic checks and the human decision.

Every submission is a new, preserved version. Checks produce findings in three separate
lists (MATCHED / SUSPICIOUS / UNCERTAIN) with a reason each; there is no combined score.
No check approves anything: only a reviewer who did not submit the evidence can.
"""

from __future__ import annotations

import hashlib
import math
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any

from pymongo.errors import DuplicateKeyError

from app.core import image_forensics as forensics
from app.core.config import get_settings
from app.core.llm import get_llm_client
from app.core.media import MediaValidationError, store_media_attachment
from app.core.mongo import get_mongo_database
from app.core.mongo_orm import Session
from app.core.rbac import SENSITIVE_ROLES
from app.db.models import Attachment, Ticket, User, WorkOrder
from app.services import evidence_storage, response_requests as requests, tasks
from app.services import verification_policy as vp

MATCHED, SUSPICIOUS, UNCERTAIN = "MATCHED", "SUSPICIOUS", "UNCERTAIN"
INSUFFICIENT = "INSUFFICIENT"  # an overall result only: the photos cannot be judged
PENDING, APPROVED, REJECTED = "PENDING_REVIEW", "APPROVED", "REJECTED"
MORE, REINSPECT, ESCALATED, SUPERSEDED = (
    "MORE_EVIDENCE_REQUIRED", "REINSPECTION_REQUIRED", "ESCALATED", "SUPERSEDED")
_DECIDABLE = {PENDING, ESCALATED}
ACTIONS = {"approve": APPROVED, "reject": REJECTED, "request_more": MORE, "reinspect": REINSPECT, "escalate": ESCALATED}
CAVEAT = ("Automatic checks cannot prove that a repair happened or that anyone did anything wrong. "
          "A reviewer decides.")
_CAPTURE_SOURCE_RE = re.compile(r"^[A-Z0-9_-]{1,32}$")


class EvidenceError(Exception):
    def __init__(self, message: str, status_code: int = 409) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _db():
    return get_mongo_database()


def _cases():
    collection = _db()["evidence_submissions"]
    collection.create_index([("ticket_id", 1), ("version", 1)], unique=True)
    collection.create_index([("ticket_id", 1), ("idempotency_key", 1)], sparse=True)
    return collection


def _images():
    collection = _db()["evidence_images"]
    collection.create_index("sha256")
    collection.create_index("ticket_id")
    return collection


def get(evidence_id: str) -> dict[str, Any]:
    doc = _cases().find_one({"_id": evidence_id})
    if not doc:
        raise EvidenceError("Evidence submission not found.", 404)
    return doc


def for_ticket(ticket_id: str) -> list[dict[str, Any]]:
    return sorted(_cases().find({"ticket_id": ticket_id}), key=lambda d: d["version"])


def all_cases() -> list[dict[str, Any]]:
    return sorted(_cases().find({}), key=lambda d: d["created_at"], reverse=True)


def blocks_resolution(ticket: Ticket) -> str | None:
    """Why this grievance may not be marked resolved yet. None when evidence is not in play."""
    versions = for_ticket(ticket.ticket_id)
    # One verdict per task (and one for evidence about the grievance as a whole): all must pass.
    for latest in _latest_by_task(versions).values():
        reason = _why_not_approved(ticket, latest)
        if reason:
            return reason
    if requests.has_open_evidence_request(ticket.ticket_id):
        return f"'{ticket.ticket_id}' is waiting for the requested field verification evidence."
    return None


def _latest_by_task(versions: list[dict]) -> dict[str | None, dict]:
    return {doc.get("task_id"): doc for doc in versions}  # versions arrive oldest first


def _why_not_approved(ticket: Ticket, latest: dict) -> str | None:
    about = f" (task {latest['task_id']})" if latest.get("task_id") else ""
    if latest["review_status"] != APPROVED:
        return (f"Field evidence {latest['evidence_id']}{about} for '{ticket.ticket_id}' is "
                f"{latest['review_status'].replace('_', ' ').lower()}; a reviewer must approve it first.")
    if int(ticket.reopen_count or 0) > latest["reopen_count"]:
        return f"'{ticket.ticket_id}' was reopened after that approval; new field evidence is needed."
    if str(latest.get("repair_type") or "PERMANENT").upper() == "TEMPORARY":
        return (f"Field evidence {latest['evidence_id']}{about} records a temporary repair. "
                "Submit and approve permanent repair evidence before closing the grievance.")
    return None


def blocks_task(ticket: Ticket, task_id: str) -> str | None:
    """Why this task may not be verified as completed yet."""
    latest = _latest_by_task(for_ticket(ticket.ticket_id)).get(task_id)
    return _why_not_approved(ticket, latest) if latest else None


def _task_for(ticket: Ticket, user: User, task_id: str | None) -> dict[str, Any] | None:
    """The task this evidence belongs to. A helping department is limited to its own tasks."""
    flow = tasks.load(ticket.ticket_id)
    mine = [t for t in (flow or {}).get("tasks", [])
            if user.role == "department" and t["department_id"] == user.department_id
            and t["status"] != "CANCELLED"]
    if task_id:
        task = next((t for t in (flow or {}).get("tasks", []) if t["task_id"] == task_id), None)
        if task is None:
            raise EvidenceError("That task does not belong to this grievance.", 404)
        if user.role == "department" and task["department_id"] != user.department_id:
            raise EvidenceError("That task belongs to another department.", 403)
        return task
    if user.role == "department" and ticket.department_id != user.department_id:
        if len(mine) != 1:
            raise EvidenceError("Choose which of your department's tasks this evidence is for.", 422)
        return mine[0]
    return None


def complaint_photos(db: Session, ticket: Ticket) -> list[Attachment]:
    rows = list(db.query(Attachment).filter(Attachment.ticket_id == ticket.ticket_id).all())
    if ticket.draft_id:
        known = {r.att_id for r in rows}
        rows += [r for r in db.query(Attachment).filter(Attachment.draft_id == ticket.draft_id).all()
                 if r.att_id not in known]
    return [r for r in rows if r.uploaded_by == ticket.user_id]


def _local_bytes(att: Attachment) -> bytes | None:
    path = get_settings().uploads_dir / att.filename
    if path.is_file():
        return path.read_bytes()
    return evidence_storage.get(att.filename)


def _utc(value: datetime | str | None) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _finding(findings: list[dict], category: str, check: str, message: str) -> None:
    findings.append({"category": category, "check": check, "message": message})


def _clean_text(value: str | None, max_len: int) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text[:max_len] if text else None


def _clean_capture_source(value: str | None, label: str = "capture_source") -> str | None:
    text = _clean_text(value, 32)
    if text is None:
        return None
    upper = text.upper()
    if not _CAPTURE_SOURCE_RE.match(upper):
        raise EvidenceError(f"Invalid {label} value.", 422)
    return upper


def _finite_float(value: Any, label: str) -> float | None:
    if value is None:
        return None
    try:
        out = float(value)
    except (ValueError, TypeError, OverflowError) as exc:
        raise EvidenceError(f"{label} must be a valid number.", 422) from exc
    if not math.isfinite(out):
        raise EvidenceError(f"{label} must be a finite number.", 422)
    return out


def _validate_sensor_bundle(role: str, raw: dict[str, Any] | None) -> dict[str, Any]:
    src = raw if isinstance(raw, dict) else {}
    lat = _finite_float(src.get("latitude"), f"{role}_latitude")
    lon = _finite_float(src.get("longitude"), f"{role}_longitude")
    if (lat is None) != (lon is None):
        raise EvidenceError(f"Give both {role}_latitude and {role}_longitude, or neither.", 422)
    if lat is not None and not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        raise EvidenceError(f"The {role} coordinates are not valid.", 422)
    acc = _finite_float(src.get("accuracy_m"), f"{role}_accuracy_m")
    if acc is not None and acc < 0:
        raise EvidenceError(f"{role}_accuracy_m must be non-negative.", 422)
    alt = _finite_float(src.get("altitude_m"), f"{role}_altitude_m")
    heading = _finite_float(src.get("heading_deg"), f"{role}_heading_deg")
    if heading is not None:
        if not (0.0 <= heading <= 360.0):
            raise EvidenceError(f"{role}_heading_deg must be between 0 and 360.", 422)
        heading = round(heading % 360.0, 2)
    pitch = _finite_float(src.get("pitch_deg"), f"{role}_pitch_deg")
    if pitch is not None and not (-180.0 <= pitch <= 180.0):
        raise EvidenceError(f"{role}_pitch_deg must be between -180 and 180.", 422)
    roll = _finite_float(src.get("roll_deg"), f"{role}_roll_deg")
    if roll is not None and not (-180.0 <= roll <= 180.0):
        raise EvidenceError(f"{role}_roll_deg must be between -180 and 180.", 422)
    captured_raw = _clean_text(src.get("captured_at"), 40)
    captured_iso: str | None = None
    if captured_raw is not None:
        try:
            parsed = _utc(captured_raw)
        except ValueError as exc:
            raise EvidenceError(f"{role}_captured_at must be a valid ISO timestamp.", 422) from exc
        captured_iso = parsed.isoformat() if parsed else None
    tz = _clean_text(src.get("timezone"), 32)
    capture_source = _clean_capture_source(src.get("capture_source"), f"{role}_capture_source")
    return {
        "latitude": lat,
        "longitude": lon,
        "accuracy_m": acc,
        "altitude_m": alt,
        "heading_deg": heading,
        "pitch_deg": round(pitch, 2) if pitch is not None else None,
        "roll_deg": round(roll, 2) if roll is not None else None,
        "captured_at": captured_iso,
        "timezone": tz,
        "capture_source": capture_source,
    }


def _work_order_id_for(db: Session, ticket: Ticket, task: dict[str, Any] | None) -> str | None:
    if isinstance(task, dict) and task.get("work_order_id"):
        return str(task["work_order_id"])
    try:
        rows = list(db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket.ticket_id).all())
    except Exception:
        return None
    if not rows:
        return None
    if isinstance(task, dict) and task.get("department_id"):
        dept_rows = [w for w in rows if w.department_id == task["department_id"]]
        if len(dept_rows) == 1:
            return dept_rows[0].work_order_id
    return rows[0].work_order_id if len(rows) == 1 else None


# --- Checks ---------------------------------------------------------------------------------
def _compare(a: dict, b: dict, policy: dict[str, Any] | None = None) -> dict[str, Any]:
    settings = get_settings()
    pol = policy or {}
    phash_max = int(pol.get("phash_max_distance", settings.evidence_phash_max_distance))
    corr_min = float(pol.get("copy_correlation_min", settings.evidence_copy_correlation))
    if pol.get("enable_crop_detection") is False:
        if a["sha256"] == b["sha256"]:
            return {
                "match_type": forensics.EXACT,
                "score": 1.0,
                "method": "sha256",
                "threshold": "identical bytes (crop detection disabled by policy)",
                "phash_distance": 0,
                "dhash_distance": 0,
                "inliers": None,
                "matched_features": None,
                "inlier_ratio": None,
                "overlap_ratio": 1.0,
                "correlation": 1.0,
            }
        return {
            "match_type": forensics.NONE,
            "score": 0.0,
            "method": "sha256-only",
            "threshold": "crop detection disabled by policy",
            "phash_distance": None,
            "dhash_distance": None,
            "inliers": None,
            "matched_features": None,
            "inlier_ratio": None,
            "overlap_ratio": None,
            "correlation": None,
        }
    return forensics.compare(a, b, phash_max=phash_max, correlation_min=corr_min)


def _check_reuse(
    findings: list[dict],
    ticket_id: str,
    photos: list[dict],
    *,
    policy: dict[str, Any] | None = None,
) -> list[dict]:
    if policy and policy.get("enable_duplicate_detection") is False:
        _finding(findings, UNCERTAIN, "reuse", "Duplicate detection is disabled by active policy (DISABLED_BY_POLICY).")
        return []
    images = _images()
    meta_projection = {
        "_id": 1,
        "evidence_id": 1,
        "ticket_id": 1,
        "att_id": 1,
        "thumbnail_uri": 1,
        "sha256": 1,
        "created_at": 1,
        "print.sha256": 1,
        "print.phash": 1,
        "print.dhash": 1,
    }
    stored_meta = list(images.find({"ticket_id": {"$ne": ticket_id}}, meta_projection))
    crop_enabled = not (policy and policy.get("enable_crop_detection") is False)
    full_prints: dict[Any, dict[str, Any] | None] = {}
    matches: list[dict] = []
    for photo in photos:
        best: dict[str, Any] | None = None
        photo_sha = photo["print"]["sha256"]
        for other in stored_meta:
            other_meta_print = other.get("print") or {}
            other_sha = other_meta_print.get("sha256") or other.get("sha256")
            if not crop_enabled or (other_sha and photo_sha == other_sha):
                other_print = {"sha256": other_sha}
            else:
                oid = other["_id"]
                if oid not in full_prints:
                    full_doc = images.find_one({"_id": oid}, {"print": 1})
                    full_prints[oid] = (full_doc or {}).get("print")
                other_print = full_prints[oid]
                if not other_print:
                    continue
            result = _compare(photo["print"], other_print, policy=policy)
            if result["match_type"] not in {forensics.EXACT, forensics.HIGH, forensics.POSSIBLE}:
                continue
            found = {"role": photo["role"], "photo_id": photo["photo_id"], "matched_photo_id": other["_id"],
                     "matched_evidence_id": other["evidence_id"], "matched_ticket_id": other["ticket_id"],
                     "matched_at": other["created_at"], "matched_att_id": other["att_id"],
                     "matched_thumbnail_uri": other["thumbnail_uri"], **result}
            matches.append(found)
            order = {forensics.EXACT: 3, forensics.HIGH: 2, forensics.POSSIBLE: 1}
            if best is None or order[found["match_type"]] > order[best["match_type"]]:
                best = found
        role = photo["role"]
        if best is None:
            _finding(findings, MATCHED, f"reuse:{role}", f"No strong duplicate of the {role} photo in stored evidence.")
        elif best["match_type"] == forensics.EXACT:
            _finding(findings, SUSPICIOUS, f"reuse:{role}",
                     f"Exact image match: the {role} photo was already submitted as evidence for another grievance "
                     f"({best['matched_evidence_id']}). This is a review signal, not proof of misconduct.")
        elif best["match_type"] == forensics.HIGH:
            _finding(findings, SUSPICIOUS, f"reuse:{role}",
                     f"The {role} photo looks like a cropped, resized or re-saved copy of a photo in "
                     f"{best['matched_evidence_id']} (similarity {best['score']}).")
        else:
            _finding(findings, UNCERTAIN, f"reuse:{role}",
                     f"The {role} photo shares some visual features with {best['matched_evidence_id']}. "
                     "It may be the same place photographed again.")
    return matches


def _check_scene(
    findings: list[dict],
    photos: list[dict],
    complaint: list[tuple[Attachment, dict]],
    *,
    policy: dict[str, Any] | None = None,
    before_is_citizen_baseline: bool = False,
) -> dict[str, Any]:
    settings = get_settings()
    pol = policy or {}
    phash_max = int(pol.get("phash_max_distance", settings.evidence_phash_max_distance))
    corr_min = float(pol.get("copy_correlation_min", settings.evidence_copy_correlation))
    before = next(p for p in photos if p["role"] == "before")
    after = next(p for p in photos if p["role"] == "after")
    # Always compute full visual/homography pair stats for viewpoint & environmental analysis.
    pair = forensics.compare(before["print"], after["print"], phash_max=phash_max, correlation_min=corr_min)
    if pair["match_type"] == forensics.EXACT:
        _finding(findings, SUSPICIOUS, "scene:before-after", "The before and after photos are the same file.")
    elif pair["match_type"] in {forensics.HIGH, forensics.POSSIBLE}:
        _finding(findings, MATCHED, "scene:before-after",
                 "Before and after photos share fixed visual features, so they appear to show a similar scene.")
    else:
        _finding(findings, UNCERTAIN, "scene:before-after",
                 "Could not confirm that before and after show the same place (different angle, lighting or location).")
    if before_is_citizen_baseline:
        _finding(findings, MATCHED, "scene:complaint",
                 "Using the citizen's original grievance photograph as the before baseline.")
        return pair
    if not complaint:
        _finding(findings, UNCERTAIN, "scene:complaint", "The complaint has no original photograph to compare with.")
        return pair
    results = [_compare(c, before["print"], policy=policy) for _, c in complaint]
    kinds = {r["match_type"] for r in results}
    if forensics.EXACT in kinds or forensics.HIGH in kinds:
        _finding(findings, UNCERTAIN, "scene:complaint",
                 "The officer's before photo is a copy of the citizen's photo, so it is not independent evidence.")
    elif forensics.POSSIBLE in kinds:
        _finding(findings, MATCHED, "scene:complaint",
                 "The before photo shares visual features with the citizen's original photograph.")
    else:
        _finding(findings, UNCERTAIN, "scene:complaint",
                 "The before photo could not be matched to the citizen's photograph by visual features.")
    return pair


def _check_quality(findings: list[dict], photos: list[dict]) -> None:
    for photo in photos:
        if photo["print"]["quality_issues"]:
            _finding(findings, UNCERTAIN, f"quality:{photo['role']}",
                     f"The {photo['role']} photo is {', '.join(photo['print']['quality_issues'])}.")


def _check_location(
    findings: list[dict],
    ticket: Ticket,
    claimed: dict,
    photos: list[dict],
    *,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    pol = policy or {}
    near = int(pol.get("location_match_m", settings.evidence_location_match_m))
    far = max(near, int(pol.get("location_tolerance_m", settings.evidence_location_approx_m)))
    exif = [(p["role"], p["print"]["exif"]) for p in photos if p["print"]["exif"]["latitude"] is not None]
    out: dict[str, Any] = {
        "status": "UNABLE_TO_VERIFY",
        "distance_m": None,
        "tolerance_m": far,
        "submitted": claimed,
        "photo_gps": [{"role": r, "latitude": e["latitude"], "longitude": e["longitude"]} for r, e in exif],
    }
    if pol.get("enable_location_verification") is False:
        out["status"] = "DISABLED_BY_POLICY"
        _finding(findings, UNCERTAIN, "location", "Location verification is disabled by active policy.")
        return out
    point = None
    if claimed.get("latitude") is not None:
        point = (claimed["latitude"], claimed["longitude"], "submitted coordinates")
    elif exif:
        point = (exif[-1][1]["latitude"], exif[-1][1]["longitude"], "photo metadata")
    if point is None:
        out["status"] = "GPS_NOT_AVAILABLE"
        _finding(findings, UNCERTAIN, "location",
                 "Location could not be independently verified. Additional location evidence may be required.")
        return out
    for role, e in exif:
        if claimed.get("latitude") is not None:
            gap = forensics.haversine_meters(claimed["latitude"], claimed["longitude"], e["latitude"], e["longitude"])
            if gap > far:
                _finding(findings, SUSPICIOUS, "location:metadata",
                         f"GPS stored in the {role} photo is {gap:.0f} m from the submitted coordinates.")
    if ticket.latitude is None or ticket.longitude is None:
        _finding(findings, UNCERTAIN, "location", "The complaint has no coordinates to compare with.")
        return out
    distance = forensics.haversine_meters(float(ticket.latitude), float(ticket.longitude), point[0], point[1])
    out["distance_m"] = round(distance, 1)
    accuracy = claimed.get("accuracy_m")
    if accuracy is not None and accuracy > far and point[2] == "submitted coordinates":
        _finding(findings, UNCERTAIN, "location", f"The GPS reading is only accurate to {accuracy:.0f} m.")
        return out
    detail = f"{point[2].capitalize()} are {distance:.0f} m from the complaint (tolerance {far} m). GPS can be edited."
    if distance <= near:
        out["status"] = "LOCATION_MATCH"
        _finding(findings, MATCHED, "location", detail)
    elif distance <= far:
        out["status"] = "APPROXIMATE_MATCH"
        _finding(findings, MATCHED, "location", "Approximate match. " + detail)
    else:
        out["status"] = "LOCATION_MISMATCH"
        _finding(findings, SUSPICIOUS, "location", detail)
    return out


def _check_time(
    findings: list[dict],
    ticket: Ticket,
    completion: date,
    photos: list[dict],
    uploaded: datetime,
    *,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    registered = _utc(ticket.created_at)
    if policy and policy.get("enable_timestamp_verification") is False:
        _finding(findings, UNCERTAIN, "time", "Timestamp verification is disabled by active policy.")
        return {
            "status": "DISABLED_BY_POLICY",
            "photos": [],
            "uploaded_at": uploaded.isoformat(),
            "registered_at": registered.isoformat() if registered else None,
            "claimed_completion": completion.isoformat(),
        }
    rows, problems, missing = [], [], []
    taken: dict[str, datetime] = {}
    for photo in photos:
        exif = photo["print"]["exif"]
        when = _utc(exif["captured_at"])
        is_citizen_base = photo.get("evidence_source") == "CITIZEN_BEFORE"
        rows.append({"role": photo["role"], "captured_at": exif["captured_at"],
                     "assumed_ist": exif["captured_at_assumed_ist"], "software": exif["software"]})
        if exif["edited_hint"]:
            _finding(findings, UNCERTAIN, f"metadata:{photo['role']}",
                     f"The {photo['role']} photo was saved by editing software ({exif['software']}).")
        if when is None:
            missing.append(photo["role"])
            continue
        taken[photo["role"]] = when
        if when > uploaded + timedelta(minutes=10):
            problems.append(f"the {photo['role']} photo is dated in the future")
        if (registered and when < registered - timedelta(minutes=10)
                and photo["role"] in {"before", "after"} and not is_citizen_base):
            problems.append(f"the {photo['role']} photo is dated before the complaint was registered")
        if photo["role"] == "after" and abs((when.date() - completion).days) > 1:
            problems.append("the after photo date does not match the reported repair date")
        if uploaded - when > timedelta(hours=72):
            _finding(findings, UNCERTAIN, f"time:{photo['role']}",
                     f"The {photo['role']} photo was uploaded more than 3 days after its stated capture time.")
    if "before" in taken and "after" in taken and taken["after"] < taken["before"]:
        problems.append("the after photo is dated earlier than the before photo")
    if registered and completion < registered.date():
        problems.append("the reported repair date is earlier than the complaint")
    if completion > (uploaded + timedelta(hours=14)).date():
        problems.append("the reported repair date is in the future")
    for problem in problems:
        _finding(findings, SUSPICIOUS, "time", problem[0].upper() + problem[1:] + ".")
    if missing:
        _finding(findings, UNCERTAIN, "time",
                 f"No capture time in the {', '.join(missing)} photo. This is common and is not evidence of fraud.")
    status = "INCONSISTENT" if problems else ("MISSING" if len(missing) == len(photos) else
                                              "UNABLE_TO_VERIFY" if missing else "CONSISTENT")
    if status == "CONSISTENT":
        _finding(findings, MATCHED, "time", "Capture times agree with the complaint and repair dates.")
    return {"status": status, "photos": rows, "uploaded_at": uploaded.isoformat(),
            "registered_at": registered.isoformat() if registered else None,
            "claimed_completion": completion.isoformat()}


def _check_ai(
    findings: list[dict],
    ticket: Ticket,
    raws: list[tuple[str, bytes]],
    *,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if policy and policy.get("enable_ai_visual_assessment") is False:
        _finding(findings, UNCERTAIN, "ai",
                 "AI visual assessment is disabled by active policy. A reviewer must compare the photos.")
        return {"available": False, "reason": "disabled_by_policy"}
    context = ticket.summary_en or ticket.description_scrubbed or ticket.category
    result = get_llm_client().compare_images(raws, context=context)
    if result is None or result.get("failure"):
        reason = (result or {}).get("failure", "provider_error")
        why = {"not_configured": "no vision provider is configured", "timeout": "the vision provider timed out",
               "invalid_response": "the vision provider returned an unusable answer",
               "unsupported_image": "a photo could not be prepared for the model",
               "provider_error": "the vision provider failed"}.get(reason, "the vision provider failed")
        _finding(findings, UNCERTAIN, "ai", f"AI visual assessment was not available ({why}), so what changed between "
                                           "the photos has not been assessed. A reviewer must compare them.")
        return {"available": False, "reason": reason}
    for key, label in (("before_matches_complaint", "The before photo matches the complaint"),
                       ("same_location", "The before and after photos show the same place"),
                       ("improvement", "The after photo shows an improvement")):
        answer = result.get(key, "unclear")
        category = {"yes": MATCHED, "no": SUSPICIOUS}.get(answer, UNCERTAIN)
        note = ""
        if result.get("confidence") == "low" and category == MATCHED:
            category, note = UNCERTAIN, " The model reported low confidence."
        if key in result.get("disagreements", []):
            category, note = UNCERTAIN, " The vision models disagreed."
        _finding(findings, category, f"ai:{key}", f"AI observation - {label.lower()}: {answer}.{note}")
    return {"available": True, **result}


def _build_metadata_record(
    *,
    evidence_id: str,
    ticket: Ticket,
    work_order_id: str | None,
    evidence_type: str,
    capture_source: str,
    officer_id: str | None,
    department_id: str | None,
    department: str | None,
    printed: dict[str, Any],
    sensor: dict[str, Any] | None,
    uploaded_at: str | None,
    capture_session_id: str | None,
    original_file_preserved: bool,
    fallback_location: dict[str, Any] | None = None,
    fallback_captured_at: str | None = None,
) -> dict[str, Any]:
    exif = printed.get("exif") or {}
    sens = sensor or {}

    s_lat = sens.get("latitude")
    s_lon = sens.get("longitude")
    fb_loc = fallback_location or {}
    if s_lat is not None and s_lon is not None:
        lat, lon = float(s_lat), float(s_lon)
        acc = sens.get("accuracy_m")
        alt = sens.get("altitude_m") if sens.get("altitude_m") is not None else exif.get("altitude_m")
        loc_source = "DEVICE_GPS"
    elif fb_loc.get("latitude") is not None and fb_loc.get("longitude") is not None:
        lat, lon = float(fb_loc["latitude"]), float(fb_loc["longitude"])
        acc = fb_loc.get("accuracy_m")
        alt = exif.get("altitude_m")
        loc_source = "DEVICE_GPS"
    elif exif.get("latitude") is not None and exif.get("longitude") is not None:
        lat, lon = float(exif["latitude"]), float(exif["longitude"])
        acc = None
        alt = exif.get("altitude_m")
        loc_source = "EXIF"
    else:
        lat, lon, acc, alt, loc_source = None, None, None, exif.get("altitude_m"), "UNAVAILABLE"

    dist_m: float | None = None
    if lat is not None and lon is not None and ticket.latitude is not None and ticket.longitude is not None:
        dist_m = round(forensics.haversine_meters(float(ticket.latitude), float(ticket.longitude), lat, lon), 1)

    h_deg = sens.get("heading_deg")
    p_deg = sens.get("pitch_deg")
    r_deg = sens.get("roll_deg")
    has_orient = any(v is not None for v in (h_deg, p_deg, r_deg))

    if sens.get("captured_at"):
        cap_at, cap_src = sens["captured_at"], "DEVICE_CLOCK"
    elif fallback_captured_at:
        cap_at, cap_src = fallback_captured_at, "DEVICE_CLOCK"
    elif exif.get("captured_at"):
        cap_at, cap_src = exif["captured_at"], "EXIF"
    else:
        cap_at, cap_src = None, "UNAVAILABLE"

    size = printed.get("size") or [None, None]
    width = printed.get("width") if printed.get("width") is not None else (size[0] if len(size) > 0 else None)
    height = printed.get("height") if printed.get("height") is not None else (size[1] if len(size) > 1 else None)
    edited_hint = bool(exif.get("edited_hint"))
    meta_avail = exif.get("metadata_availability") or "MISSING"

    return {
        "evidence_id": evidence_id,
        "case_id": ticket.ticket_id,
        "work_order_id": work_order_id,
        "evidence_type": evidence_type,
        "capture_source": capture_source,
        "officer": {
            "officer_id": officer_id,
            "department_id": department_id,
            "department": department,
        },
        "location": {
            "latitude": lat,
            "longitude": lon,
            "accuracy_meters": acc,
            "altitude_meters": alt,
            "source": loc_source,
            "distance_from_complaint_meters": dist_m,
        },
        "camera_orientation": {
            "heading_degrees": h_deg,
            "pitch_degrees": p_deg,
            "roll_degrees": r_deg,
            "heading_reference": "UNSPECIFIED" if h_deg is not None else None,
            "source": "DEVICE_SENSOR" if has_orient else "UNAVAILABLE",
            "calibration_status": "UNAVAILABLE",
        },
        "timestamps": {
            "captured_at": cap_at,
            "uploaded_at": uploaded_at,
            "capture_time_source": cap_src,
            "exif_datetime_original": exif.get("captured_at"),
            "timezone": sens.get("timezone") or exif.get("timezone_offset"),
        },
        "image": {
            "format": printed.get("format"),
            "width": width,
            "height": height,
            "file_size_bytes": printed.get("file_size_bytes"),
            "exif_orientation": exif.get("exif_orientation"),
            "image_orientation_label": exif.get("image_orientation_label"),
            "camera_make": exif.get("camera_make"),
            "camera_model": exif.get("camera_model"),
            "focal_length_mm": exif.get("focal_length_mm"),
            "iso": exif.get("iso"),
            "exposure_time": exif.get("exposure_time"),
            "aperture": exif.get("aperture"),
            "software": exif.get("software"),
            "edited_hint": edited_hint,
        },
        "fingerprints": {
            "sha256": printed.get("sha256"),
            "phash": printed.get("phash"),
            "dhash": printed.get("dhash"),
            "keypoints_count": printed.get("keypoints_count"),
            "feature_descriptor_id": printed.get("feature_descriptor_id"),
            "embedding_id": None,
        },
        "quality": {
            "blur_measurement": printed.get("blur"),
            "brightness_mean": printed.get("brightness"),
            "target_visibility": printed.get("target_visibility"),
            "occlusion": printed.get("occlusion_estimate"),
            "quality_issues": list(printed.get("quality_issues") or []),
        },
        "edited_hint": edited_hint,
        "metadata_availability": meta_avail,
        "provenance": {
            "capture_session_id": capture_session_id,
            "original_file_preserved": bool(original_file_preserved),
            "server_hash_verified": bool(printed.get("sha256")),
            "device_attestation": "UNAVAILABLE",
        },
    }


# --- Submission -----------------------------------------------------------------------------
def submit(
    db: Session,
    ticket: Ticket,
    user: User,
    *,
    files: list[dict[str, Any]],
    description: str,
    completion_date: date,
    latitude: float | None = None,
    longitude: float | None = None,
    accuracy_m: float | None = None,
    device_captured_at: str | None = None,
    remarks: str = "",
    task_id: str | None = None,
    repair_type: str = "PERMANENT",
    capture_session_id: str | None = None,
    idempotency_key: str | None = None,
    before_capture_source: str | None = None,
    after_capture_source: str | None = None,
    before_metadata: dict[str, Any] | None = None,
    after_metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """files: [{role, name, content_type, raw}] with one 'after' and optional 'before'.

    When 'before' is omitted, the citizen's uploaded grievance photo is reused as the
    before baseline (marked CITIZEN_BEFORE / officer_id=None). If neither exists, 422.
    """
    lat_top = _finite_float(latitude, "latitude")
    lon_top = _finite_float(longitude, "longitude")
    acc_top = _finite_float(accuracy_m, "accuracy_m")
    if (lat_top is None) != (lon_top is None):
        raise EvidenceError("Give both latitude and longitude, or neither.", 422)
    if lat_top is not None and not (-90.0 <= lat_top <= 90.0 and -180.0 <= lon_top <= 180.0):
        raise EvidenceError("The coordinates are not valid.", 422)
    if acc_top is not None and acc_top < 0:
        raise EvidenceError("accuracy_m must be non-negative.", 422)

    repair_type = str(repair_type or "PERMANENT").strip().upper()
    if repair_type not in {"TEMPORARY", "PERMANENT"}:
        raise EvidenceError("Repair type must be temporary or permanent.", 422)

    clean_session_id = _clean_text(capture_session_id, 64)
    idem_key = _clean_text(idempotency_key, 128)
    clean_before_src = _clean_capture_source(before_capture_source, "before_capture_source")
    clean_after_src = _clean_capture_source(after_capture_source, "after_capture_source")
    before_sensor = _validate_sensor_bundle("before", before_metadata)
    after_sensor = _validate_sensor_bundle("after", after_metadata)
    if clean_before_src and not before_sensor.get("capture_source"):
        before_sensor["capture_source"] = clean_before_src
    if clean_after_src and not after_sensor.get("capture_source"):
        after_sensor["capture_source"] = clean_after_src

    if idem_key:
        existing = _cases().find_one({"ticket_id": ticket.ticket_id, "idempotency_key": idem_key})
        if existing is not None:
            return existing

    task = _task_for(ticket, user, task_id)
    task_id = task["task_id"] if task else None
    versions = for_ticket(ticket.ticket_id)
    latest = _latest_by_task(versions).get(task_id)
    if (latest and latest["review_status"] == APPROVED and latest.get("repair_type", "PERMANENT") != "TEMPORARY"
            and latest["reopen_count"] >= int(ticket.reopen_count or 0)
            and (task is None or task["status"] != "REJECTED")):
        raise EvidenceError("Approved evidence cannot be changed. New evidence is accepted if the grievance reopens.")

    policy = vp.load_field_verification_policy(db)
    doc_dept_id = task["department_id"] if task else ticket.department_id
    doc_dept = task["department"] if task else ticket.department
    work_order_id = _work_order_id_for(db, ticket, task)

    complaint: list[tuple[Attachment, dict]] = []
    complaint_raws: dict[str, bytes] = {}
    for att in complaint_photos(db, ticket):
        data = _local_bytes(att)
        if data:
            try:
                complaint.append((att, forensics.fingerprint(data)))
                complaint_raws[att.att_id] = data
            except forensics.ImageReadError:
                continue

    roles = [f["role"] for f in files]
    if roles.count("after") != 1 or roles.count("before") > 1:
        raise EvidenceError("One before photo and one after photo are required.", 422)
    before_is_citizen_baseline = roles.count("before") == 0
    if before_is_citizen_baseline and not complaint:
        raise EvidenceError(
            "No citizen before photo exists for this grievance, so a before repair photo is required alongside the after photo.",
            422,
        )

    limit = get_settings().max_upload_bytes
    photos: list[dict[str, Any]] = []
    if before_is_citizen_baseline:
        base_att, base_print = complaint[0]
        photos.append({
            "role": "before",
            "photo_id": f"IMG-{uuid.uuid4().hex[:10].upper()}",
            "print": base_print,
            "evidence_source": "CITIZEN_BEFORE",
            "source_type": "CITIZEN_BEFORE",
            "capture_source": "CITIZEN_UPLOAD",
            "is_citizen_baseline": True,
            "source_att": base_att,
            "raw": complaint_raws[base_att.att_id],
        })

    for item in files:  # validate everything before anything is stored
        if len(item["raw"]) > limit:
            raise EvidenceError(f"Each photo must be under {limit // (1024 * 1024)} MB.", 413)
        try:
            printed = forensics.fingerprint(item["raw"])
        except forensics.ImageReadError as exc:
            raise EvidenceError(f"{item['role']} photo: {exc}", 422) from exc
        role = item["role"]
        ev_source = (
            "OFFICER_BEFORE" if role == "before"
            else ("OFFICER_AFTER" if role == "after" else "OFFICER_ADDITIONAL")
        )
        cap_src = (
            (before_sensor.get("capture_source") or "OFFICER_UPLOAD") if role == "before"
            else ((after_sensor.get("capture_source") or "OFFICER_UPLOAD") if role == "after" else "OFFICER_UPLOAD")
        )
        photos.append({
            "role": role,
            "photo_id": f"IMG-{uuid.uuid4().hex[:10].upper()}",
            "print": printed,
            "item": item,
            "evidence_source": ev_source,
            "source_type": ev_source,
            "capture_source": cap_src,
            "is_citizen_baseline": False,
        })

    evidence_id = f"EVD-{datetime.now(timezone.utc).year}-{uuid.uuid4().hex[:8].upper()}"
    originals = get_settings().uploads_dir / "originals"  # outside what the media route can serve
    originals.mkdir(parents=True, exist_ok=True)
    for photo in photos:
        if photo.get("is_citizen_baseline"):
            base_att = photo.pop("source_att")
            photo.update(
                att_id=base_att.att_id,
                file_uri=base_att.file_uri,
                thumbnail_uri=base_att.thumbnail_uri,
            )
            continue
        item = photo.pop("item")
        try:
            stored = store_media_attachment(
                db, raw_bytes=item["raw"], original_filename=item["name"], content_type=item["content_type"],
                uploaded_by=user.user_id, ticket_id=ticket.ticket_id, commit=False)
        except MediaValidationError as exc:
            raise EvidenceError(f"{photo['role']} photo: {exc}", 422) from exc
        original = f"{photo['photo_id']}_{photo['print']['sha256'][:16]}"
        (originals / original).write_bytes(item["raw"])
        evidence_storage.put(f"original/{original}", item["raw"])
        photo.update(att_id=stored["att_id"], file_uri=stored["file_uri"], thumbnail_uri=stored["thumbnail_uri"])
        photo["raw"] = item["raw"]

    uploaded = datetime.now(timezone.utc)
    if lat_top is not None:
        claimed = {"latitude": lat_top, "longitude": lon_top, "accuracy_m": acc_top}
    elif after_sensor.get("latitude") is not None:
        claimed = {
            "latitude": after_sensor["latitude"],
            "longitude": after_sensor["longitude"],
            "accuracy_m": after_sensor.get("accuracy_m"),
        }
    else:
        claimed = {"latitude": None, "longitude": None, "accuracy_m": acc_top}

    findings: list[dict] = []
    matches = _check_reuse(findings, ticket.ticket_id, photos, policy=policy)
    scene_pair = _check_scene(
        findings,
        photos,
        complaint,
        policy=policy,
        before_is_citizen_baseline=before_is_citizen_baseline,
    )
    _check_quality(findings, photos)
    location = _check_location(findings, ticket, claimed, photos, policy=policy)
    time_result = _check_time(findings, ticket, completion_date, photos, uploaded, policy=policy)
    if before_is_citizen_baseline:
        raws = [
            ("citizen complaint before photo" if p["role"] == "before" else f"officer {p['role']} photo", p["raw"])
            for p in photos if p["role"] in {"before", "after"}
        ]
    else:
        raws = [("citizen complaint photo", complaint_raws.get(a.att_id)) for a, _ in complaint[:1]]
        raws += [(f"officer {p['role']} photo", p["raw"]) for p in photos if p["role"] in {"before", "after"}]
    ai = _check_ai(findings, ticket, [(label, data) for label, data in raws if data], policy=policy)

    # Separate metadata records for citizen photos, before, after, and additional uploads.
    metadata_records: list[dict[str, Any]] = []
    for att, c_print in complaint:
        metadata_records.append(
            _build_metadata_record(
                evidence_id=evidence_id,
                ticket=ticket,
                work_order_id=work_order_id,
                evidence_type="CITIZEN",
                capture_source="CITIZEN_UPLOAD",
                officer_id=None,
                department_id=None,
                department=None,
                printed=c_print,
                sensor=None,
                uploaded_at=att.created_at.isoformat() if getattr(att, "created_at", None) else None,
                capture_session_id=None,
                original_file_preserved=True,
            )
        )
    for photo in photos:
        if photo.get("is_citizen_baseline"):
            continue
        role = photo["role"]
        ev_type = "BEFORE" if role == "before" else ("AFTER" if role == "after" else "ADDITIONAL")
        sens = before_sensor if role == "before" else (after_sensor if role == "after" else None)
        fb_loc = claimed if (role == "after" and claimed.get("latitude") is not None) else None
        fb_cap = _clean_text(device_captured_at, 40) if role == "after" else None
        metadata_records.append(
            _build_metadata_record(
                evidence_id=evidence_id,
                ticket=ticket,
                work_order_id=work_order_id,
                evidence_type=ev_type,
                capture_source=photo["capture_source"],
                officer_id=user.user_id,
                department_id=doc_dept_id,
                department=doc_dept,
                printed=photo["print"],
                sensor=sens,
                uploaded_at=uploaded.isoformat(),
                capture_session_id=clean_session_id,
                original_file_preserved=True,
                fallback_location=fb_loc,
                fallback_captured_at=fb_cap,
            )
        )

    before_rec = next(
        (m for m in metadata_records if m["evidence_type"] == "BEFORE"),
        next((m for m in metadata_records if m["evidence_type"] == "CITIZEN"), {}),
    )
    after_rec = next((m for m in metadata_records if m["evidence_type"] == "AFTER"), {})
    b_ori = before_rec.get("camera_orientation") or {}
    a_ori = after_rec.get("camera_orientation") or {}
    camera_viewpoint = vp.compare_camera_viewpoints(
        {
            "heading_deg": b_ori.get("heading_degrees"),
            "pitch_deg": b_ori.get("pitch_degrees"),
            "roll_deg": b_ori.get("roll_degrees"),
        },
        {
            "heading_deg": a_ori.get("heading_degrees"),
            "pitch_deg": a_ori.get("pitch_degrees"),
            "roll_deg": a_ori.get("roll_degrees"),
        },
        before_loc=before_rec.get("location"),
        after_loc=after_rec.get("location"),
        scene_pair=scene_pair,
        policy=policy,
    )
    department_checklist = vp.repair_checklist_for(ticket.category, ticket.subcategory, doc_dept)
    inliers = scene_pair.get("inliers")
    overlap_ratio = scene_pair.get("overlap_ratio")
    if scene_pair.get("match_type") in {None, forensics.UNKNOWN} or inliers is None:
        stable_assessment = "UNAVAILABLE"
    elif inliers >= 25 and (overlap_ratio is None or overlap_ratio >= 0.3):
        stable_assessment = "CONSISTENT"
    elif inliers >= 12:
        stable_assessment = "PARTIAL"
    else:
        stable_assessment = "LOW_MATCH"
    environmental_matching = {
        "stable_feature_assessment": stable_assessment,
        "inliers": inliers,
        "inlier_ratio": scene_pair.get("inlier_ratio"),
        "overlap_ratio": overlap_ratio,
        "method": scene_pair.get("method"),
        "features_to_compare": department_checklist["stable_landmarks"],
        "non_penalized_changes": department_checklist["non_penalized_changes"],
    }

    categories = {f["category"] for f in findings}
    unreadable = any(p["print"]["quality_issues"] for p in photos if p["role"] in {"before", "after"})
    overall = (SUSPICIOUS if SUSPICIOUS in categories else INSUFFICIENT if unreadable
               else UNCERTAIN if UNCERTAIN in categories else MATCHED)
    action = {
        SUSPICIOUS: "Human reviewer inspection required. Consider requesting a fresh photo showing the surroundings.",
        UNCERTAIN: "Review the photos; request more evidence if the missing points matter.",
        MATCHED: "Checks found no concern. A reviewer still has to approve.",
        INSUFFICIENT: "A before or after photo is too poor to judge. Ask for a clearer one.",
    }[overall]
    doc_photos = [
        {
            "role": p["role"],
            "photo_id": p["photo_id"],
            "att_id": p["att_id"],
            "file_uri": p["file_uri"],
            "thumbnail_uri": p["thumbnail_uri"],
            "evidence_source": p["evidence_source"],
            "capture_source": p["capture_source"],
            "sha256": p["print"]["sha256"],
            "quality_issues": p["print"]["quality_issues"],
            "target_visibility": p["print"].get("target_visibility"),
            "occlusion_estimate": p["print"].get("occlusion_estimate"),
            "width": p["print"].get("width"),
            "height": p["print"].get("height"),
            "format": p["print"].get("format"),
            "file_size_bytes": p["print"].get("file_size_bytes"),
        }
        for p in photos
    ]
    scoring = vp.compute_verification_score(
        ai=ai,
        matches=matches,
        location=location,
        timestamps=time_result,
        viewpoint=camera_viewpoint,
        photos=doc_photos,
        metadata_records=metadata_records,
        scene_pair=scene_pair,
        capture_session_id=clean_session_id,
        policy=policy,
    )
    scoring["auto_close_allowed"] = False
    scoring["human_review_required"] = True

    for photo in photos:
        photo.pop("raw")
    doc = {
        "_id": evidence_id, "evidence_id": evidence_id, "ticket_id": ticket.ticket_id, "version": len(versions) + 1,
        "department_id": doc_dept_id,
        "department": doc_dept, "category": ticket.category,
        "task_id": task_id, "task_title": task["title"] if task else None,
        "work_order_id": work_order_id,
        "officer_id": user.user_id, "officer_name": user.full_name, "created_at": uploaded.isoformat(),
        "description": description, "completion_date": completion_date.isoformat(), "repair_type": repair_type,
        "remarks": remarks,
        "device_captured_at": device_captured_at, "reopen_count": int(ticket.reopen_count or 0),
        "capture_session_id": clean_session_id,
        "idempotency_key": idem_key,
        "before_is_citizen_baseline": before_is_citizen_baseline,
        "photos": doc_photos,
        "complaint_photos": [{"att_id": a.att_id, "file_uri": a.file_uri, "thumbnail_uri": a.thumbnail_uri}
                             for a, _ in complaint],
        "metadata_records": metadata_records,
        "camera_viewpoint": camera_viewpoint,
        "environmental_matching": environmental_matching,
        "department_checklist": department_checklist,
        "scoring": scoring,
        "verification_policy": dict(policy),
        "findings": findings, "matches": matches, "location": location, "timestamps": time_result, "ai": ai,
        "overall": overall, "recommended_action": action, "caveat": CAVEAT, "review_status": PENDING,
        "priority": "HIGH" if overall == SUSPICIOUS or ticket.priority_band in {"HIGH", "CRITICAL"}
                    else "MEDIUM" if overall == UNCERTAIN else "LOW",
        "history": [{"at": uploaded.isoformat(), "action": "SUBMITTED", "by": user.user_id,
                     "role": user.role, "remarks": remarks}],
        "revision": 1,
    }
    try:
        _cases().insert_one(doc)
    except DuplicateKeyError as exc:
        raise EvidenceError("Another submission arrived at the same time. Reload and try again.") from exc
    for photo in photos:
        _images().insert_one({"_id": photo["photo_id"], "evidence_id": evidence_id, "ticket_id": ticket.ticket_id,
                              "att_id": photo["att_id"], "thumbnail_uri": photo["thumbnail_uri"],
                              "sha256": photo["print"]["sha256"], "created_at": uploaded.isoformat(),
                              "source_type": photo["source_type"], "print": photo["print"]})
    for older in versions:
        if older.get("task_id") != task_id:
            continue
        if older["review_status"] != APPROVED and older["review_status"] != SUPERSEDED:
            _update(older, SUPERSEDED, user, f"Replaced by {evidence_id}.", "SUPERSEDED")
    requests.answer_evidence_requests(db, ticket, user, evidence_id)
    requests.record(db, ticket, "EVIDENCE_SUBMITTED", user,
                    f"Field evidence {evidence_id} v{doc['version']} submitted; checks: {overall}.",
                    evidence_id=evidence_id)
    senior = requests.senior_for(db, doc["department_id"])
    requests.notify(db, ticket, senior, key=evidence_id,
                    message=f"Field evidence {evidence_id} for {ticket.ticket_id} is waiting for review ({overall}).")
    db.commit()
    return doc


def _update(doc: dict, status: str, user: User, remarks: str, action: str) -> None:
    before = doc["revision"]
    doc.update(review_status=status, revision=before + 1)
    doc["history"].append({"at": datetime.now(timezone.utc).isoformat(), "action": action, "by": user.user_id,
                           "role": user.role, "remarks": remarks})
    if _cases().replace_one({"_id": doc["_id"], "revision": before}, doc).matched_count != 1:
        raise EvidenceError("This case was changed by someone else. Reload and try again.")


def review(db: Session, ticket: Ticket, evidence_id: str, user: User, action: str, remarks: str) -> dict[str, Any]:
    doc = get(evidence_id)
    if action not in ACTIONS:
        raise EvidenceError("Unknown review action.", 422)
    if user.user_id == doc["officer_id"]:
        raise EvidenceError("You cannot review evidence you submitted.", 403)
    if doc["review_status"] not in _DECIDABLE:
        raise EvidenceError(f"This submission is already {doc['review_status'].replace('_', ' ').lower()}.")
    if doc["review_status"] == ESCALATED and user.role not in SENSITIVE_ROLES:
        raise EvidenceError("This case was escalated; a senior officer must decide.", 403)
    if action != "approve" and len(remarks.strip()) < 5:
        raise EvidenceError("Please give a reason of at least 5 characters.", 422)
    if action == "approve" and doc["overall"] == SUSPICIOUS and len(remarks.strip()) < 5:
        raise EvidenceError("Explain why suspicious evidence is being approved.", 422)
    if action == "escalate" and doc["review_status"] == ESCALATED:
        raise EvidenceError("Already escalated.")
    _update(doc, ACTIONS[action], user, remarks.strip(), action.upper())
    requests.record(db, ticket, f"EVIDENCE_{ACTIONS[action]}", user,
                    f"{evidence_id}: {action.replace('_', ' ')}. {remarks}".strip(), evidence_id=evidence_id)
    officer = db.get(User, doc["officer_id"])
    if action in {"request_more", "reinspect"}:
        kind = requests.MORE_EVIDENCE if action == "request_more" else requests.REINSPECTION
        requests.create(db, ticket, kind=kind, assignee=officer, actor=user, note=remarks, evidence_id=evidence_id)
    elif action == "escalate":
        senior = requests.senior_for(db, ticket.department_id)
        requests.create(db, ticket, kind=requests.ESCALATION, assignee=senior, actor=user, note=remarks,
                        evidence_id=evidence_id)
    else:
        for item in requests.listing(ticket_id=ticket.ticket_id, evidence_id=evidence_id, status={"$in": list(requests.OPEN)}):
            requests.respond(db, ticket, item, user, f"Evidence {ACTIONS[action].lower()}.")
        requests.notify(db, ticket, officer, key=f"{evidence_id}-{action}",
                        message=f"Your evidence {evidence_id} was {ACTIONS[action].lower()}. {remarks}".strip())
    db.commit()
    return doc


def digest(doc: dict[str, Any]) -> str:
    return hashlib.sha256(f"{doc['evidence_id']}:{doc['revision']}".encode()).hexdigest()[:16]
