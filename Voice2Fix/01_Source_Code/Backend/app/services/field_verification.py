"""Extension 04: field evidence, automatic checks and the human decision.

Every submission is a new, preserved version. Checks produce findings in three separate
lists (MATCHED / SUSPICIOUS / UNCERTAIN) with a reason each; there is no combined score.
No check approves anything: only a reviewer who did not submit the evidence can.
"""

from __future__ import annotations

import hashlib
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
from app.db.models import Attachment, Ticket, User
from app.services import evidence_storage, response_requests as requests, tasks

MATCHED, SUSPICIOUS, UNCERTAIN = "MATCHED", "SUSPICIOUS", "UNCERTAIN"
INSUFFICIENT = "INSUFFICIENT"  # an overall result only: the photos cannot be judged
PENDING, APPROVED, REJECTED = "PENDING_REVIEW", "APPROVED", "REJECTED"
MORE, REINSPECT, ESCALATED, SUPERSEDED = (
    "MORE_EVIDENCE_REQUIRED", "REINSPECTION_REQUIRED", "ESCALATED", "SUPERSEDED")
_DECIDABLE = {PENDING, ESCALATED}
ACTIONS = {"approve": APPROVED, "reject": REJECTED, "request_more": MORE, "reinspect": REINSPECT, "escalate": ESCALATED}
CAVEAT = ("Automatic checks cannot prove that a repair happened or that anyone did anything wrong. "
          "A reviewer decides.")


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
    if not versions:
        if requests.has_open_evidence_request(ticket.ticket_id):
            return f"'{ticket.ticket_id}' is waiting for the requested field verification evidence."
        return None
    # One verdict per task (and one for evidence about the grievance as a whole): all must pass.
    for latest in _latest_by_task(versions).values():
        reason = _why_not_approved(ticket, latest)
        if reason:
            return reason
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


# --- Checks ---------------------------------------------------------------------------------
def _compare(a: dict, b: dict) -> dict[str, Any]:
    settings = get_settings()
    return forensics.compare(a, b, phash_max=settings.evidence_phash_max_distance,
                             correlation_min=settings.evidence_copy_correlation)


def _check_reuse(findings: list[dict], ticket_id: str, photos: list[dict]) -> list[dict]:
    matches: list[dict] = []
    stored = [r for r in _images().find({"ticket_id": {"$ne": ticket_id}})]
    for photo in photos:
        best: dict[str, Any] | None = None
        for other in stored:
            result = _compare(photo["print"], other["print"])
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


def _check_scene(findings: list[dict], photos: list[dict], complaint: list[tuple[Attachment, dict]]) -> None:
    before = next(p for p in photos if p["role"] == "before")
    after = next(p for p in photos if p["role"] == "after")
    pair = _compare(before["print"], after["print"])
    if pair["match_type"] == forensics.EXACT:
        _finding(findings, SUSPICIOUS, "scene:before-after", "The before and after photos are the same file.")
    elif pair["match_type"] in {forensics.HIGH, forensics.POSSIBLE}:
        _finding(findings, MATCHED, "scene:before-after",
                 "Before and after photos share fixed visual features, so they appear to show a similar scene.")
    else:
        _finding(findings, UNCERTAIN, "scene:before-after",
                 "Could not confirm that before and after show the same place (different angle, lighting or location).")
    if not complaint:
        _finding(findings, UNCERTAIN, "scene:complaint", "The complaint has no original photograph to compare with.")
        return
    results = [_compare(c, before["print"]) for _, c in complaint]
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


def _check_quality(findings: list[dict], photos: list[dict]) -> None:
    for photo in photos:
        if photo["print"]["quality_issues"]:
            _finding(findings, UNCERTAIN, f"quality:{photo['role']}",
                     f"The {photo['role']} photo is {', '.join(photo['print']['quality_issues'])}.")


def _check_location(findings: list[dict], ticket: Ticket, claimed: dict, photos: list[dict]) -> dict[str, Any]:
    from app.agents.duplicate.agent import _haversine_meters

    settings = get_settings()
    near, far = settings.evidence_location_match_m, settings.evidence_location_approx_m
    out: dict[str, Any] = {"status": "UNABLE_TO_VERIFY", "distance_m": None, "tolerance_m": far,
                           "submitted": claimed, "photo_gps": []}
    exif = [(p["role"], p["print"]["exif"]) for p in photos if p["print"]["exif"]["latitude"] is not None]
    out["photo_gps"] = [{"role": r, "latitude": e["latitude"], "longitude": e["longitude"]} for r, e in exif]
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
            gap = _haversine_meters(claimed["latitude"], claimed["longitude"], e["latitude"], e["longitude"])
            if gap > far:
                _finding(findings, SUSPICIOUS, "location:metadata",
                         f"GPS stored in the {role} photo is {gap:.0f} m from the submitted coordinates.")
    if ticket.latitude is None or ticket.longitude is None:
        _finding(findings, UNCERTAIN, "location", "The complaint has no coordinates to compare with.")
        return out
    distance = _haversine_meters(float(ticket.latitude), float(ticket.longitude), point[0], point[1])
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


def _check_time(findings: list[dict], ticket: Ticket, completion: date, photos: list[dict],
                uploaded: datetime) -> dict[str, Any]:
    registered = _utc(ticket.created_at)
    rows, problems, missing = [], [], []
    taken: dict[str, datetime] = {}
    for photo in photos:
        exif = photo["print"]["exif"]
        when = _utc(exif["captured_at"])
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
        if registered and when < registered - timedelta(minutes=10) and photo["role"] in {"before", "after"}:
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


def _check_ai(findings: list[dict], ticket: Ticket, raws: list[tuple[str, bytes]]) -> dict[str, Any]:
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


# --- Submission -----------------------------------------------------------------------------
def submit(db: Session, ticket: Ticket, user: User, *, files: list[dict[str, Any]], description: str,
           completion_date: date, latitude: float | None = None, longitude: float | None = None,
           accuracy_m: float | None = None, device_captured_at: str | None = None,
           remarks: str = "", task_id: str | None = None, repair_type: str = "PERMANENT") -> dict[str, Any]:
    """files: [{role, name, content_type, raw}] with exactly one 'before' and one 'after'."""
    roles = [f["role"] for f in files]
    if roles.count("before") != 1 or roles.count("after") != 1:
        raise EvidenceError("One before photo and one after photo are required.", 422)
    if (latitude is None) != (longitude is None):
        raise EvidenceError("Give both latitude and longitude, or neither.", 422)
    if latitude is not None and not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise EvidenceError("The coordinates are not valid.", 422)
    repair_type = str(repair_type or "PERMANENT").strip().upper()
    if repair_type not in {"TEMPORARY", "PERMANENT"}:
        raise EvidenceError("Repair type must be temporary or permanent.", 422)
    task = _task_for(ticket, user, task_id)
    task_id = task["task_id"] if task else None
    versions = for_ticket(ticket.ticket_id)
    latest = _latest_by_task(versions).get(task_id)
    if (latest and latest["review_status"] == APPROVED and latest.get("repair_type", "PERMANENT") != "TEMPORARY"
            and latest["reopen_count"] >= int(ticket.reopen_count or 0)
            and (task is None or task["status"] != "REJECTED")):
        raise EvidenceError("Approved evidence cannot be changed. New evidence is accepted if the grievance reopens.")

    limit = get_settings().max_upload_bytes
    photos: list[dict[str, Any]] = []
    for item in files:  # validate everything before anything is stored
        if len(item["raw"]) > limit:
            raise EvidenceError(f"Each photo must be under {limit // (1024 * 1024)} MB.", 413)
        try:
            printed = forensics.fingerprint(item["raw"])
        except forensics.ImageReadError as exc:
            raise EvidenceError(f"{item['role']} photo: {exc}", 422) from exc
        photos.append({"role": item["role"], "photo_id": f"IMG-{uuid.uuid4().hex[:10].upper()}", "print": printed,
                       "item": item})

    evidence_id = f"EVD-{datetime.now(timezone.utc).year}-{uuid.uuid4().hex[:8].upper()}"
    originals = get_settings().uploads_dir / "originals"  # outside what the media route can serve
    originals.mkdir(parents=True, exist_ok=True)
    for photo in photos:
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
    claimed = {"latitude": latitude, "longitude": longitude, "accuracy_m": accuracy_m}
    complaint: list[tuple[Attachment, dict]] = []
    for att in complaint_photos(db, ticket):
        data = _local_bytes(att)
        if data:
            try:
                complaint.append((att, forensics.fingerprint(data)))
            except forensics.ImageReadError:
                continue

    findings: list[dict] = []
    matches = _check_reuse(findings, ticket.ticket_id, photos)
    _check_scene(findings, photos, complaint)
    _check_quality(findings, photos)
    location = _check_location(findings, ticket, claimed, photos)
    time_result = _check_time(findings, ticket, completion_date, photos, uploaded)
    raws = [("citizen complaint photo", _local_bytes(a)) for a, _ in complaint[:1]]
    raws += [(f"officer {p['role']} photo", p["raw"]) for p in photos if p["role"] in {"before", "after"}]
    ai = _check_ai(findings, ticket, [(label, data) for label, data in raws if data])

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
    for photo in photos:
        photo.pop("raw")
    doc = {
        "_id": evidence_id, "evidence_id": evidence_id, "ticket_id": ticket.ticket_id, "version": len(versions) + 1,
        "department_id": task["department_id"] if task else ticket.department_id,
        "department": task["department"] if task else ticket.department, "category": ticket.category,
        "task_id": task_id, "task_title": task["title"] if task else None,
        "officer_id": user.user_id, "officer_name": user.full_name, "created_at": uploaded.isoformat(),
        "description": description, "completion_date": completion_date.isoformat(), "repair_type": repair_type,
        "remarks": remarks,
        "device_captured_at": device_captured_at, "reopen_count": int(ticket.reopen_count or 0),
        "photos": [{k: v for k, v in p.items() if k != "print"} | {
            "sha256": p["print"]["sha256"], "quality_issues": p["print"]["quality_issues"]} for p in photos],
        "complaint_photos": [{"att_id": a.att_id, "file_uri": a.file_uri, "thumbnail_uri": a.thumbnail_uri}
                             for a, _ in complaint],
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
                              "print": photo["print"]})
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
