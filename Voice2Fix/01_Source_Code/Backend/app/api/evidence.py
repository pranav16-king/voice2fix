"""Extension 04 endpoints: field evidence, review, pending replies and recurring issues."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field

from app.core.audit import log_human_audit
from app.core.config import get_settings
from app.core.database import get_db
from app.core.mongo_orm import Session, desc
from app.core.rbac import SENSITIVE_ROLES, STAFF_ROLES, require_department_or_staff, require_sensitive_access, require_staff
from app.agents.policy import agent as policy_agent
from app.db.models import Attachment, PolicyConfig, Ticket, User, WorkOrder, WorkOrderEvidence
from app.services import field_verification as evidence
from app.services import recurrence
from app.services import response_requests as requests
from app.services import tasks
from app.services import verification_policy

router = APIRouter(prefix="/api", tags=["field-verification"])
_ERRORS = (evidence.EvidenceError, requests.RequestError)


def _http(exc: Exception) -> HTTPException:
    return HTTPException(exc.status_code, exc.message)


def _ticket(db: Session, ticket_id: str, user: User) -> Ticket:
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found.")
    if user.role == "department":
        if not user.department_id or (ticket.department_id != user.department_id
                                      and not tasks.has_department(ticket_id, user.department_id)):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "This grievance belongs to another department.")
    if (ticket.sensitive or ticket.restricted or ticket.identity_hiding) and user.role not in SENSITIVE_ROLES:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Restricted case.")
    return ticket


def _view(doc: dict[str, Any], user: User) -> dict[str, Any]:
    """Departments do not see other grievances' references or thumbnails."""
    out = {k: v for k, v in doc.items() if k not in {"_id", "revision"}}
    out["can_review"] = (user.role in STAFF_ROLES and user.user_id != doc["officer_id"]
                         and doc["review_status"] in {evidence.PENDING, evidence.ESCALATED}
                         and (doc["review_status"] != evidence.ESCALATED or user.role in SENSITIVE_ROLES))
    if user.role not in STAFF_ROLES:
        out["matches"] = [{"role": m["role"], "match_type": m["match_type"], "score": m["score"]} for m in doc["matches"]]
        out["findings"] = [
            {**f, "message": "This photo resembles one in another record. A reviewer will check it."}
            if f["check"].startswith("reuse") and f["category"] != evidence.MATCHED else f
            for f in doc["findings"]]
    return out


def _department_scope(user: User, rows: list[dict]) -> list[dict]:
    if user.role == "department":
        return [r for r in rows if r.get("department_id") == user.department_id]
    return rows


async def _read(upload: UploadFile, role: str) -> dict[str, Any]:
    raw = await upload.read(get_settings().max_upload_bytes + 1)
    return {"role": role, "name": upload.filename or f"{role}.jpg", "content_type": upload.content_type, "raw": raw}


def _scoring_summary(doc: dict[str, Any]) -> dict[str, Any]:
    sc = doc.get("scoring") if isinstance(doc.get("scoring"), dict) else None
    vp_info = doc.get("camera_viewpoint") if isinstance(doc.get("camera_viewpoint"), dict) else None
    return {
        "normalized_score": sc.get("normalized_score") if sc else None,
        "evidence_coverage_pct": sc.get("evidence_coverage_pct") if sc else None,
        "assessment": sc.get("assessment") if sc else None,
        "viewpoint_assessment": vp_info.get("assessment") if vp_info else None,
        "policy_version": sc.get("policy_version") if sc else None,
    }


@router.post("/grievances/{ticket_id}/evidence", status_code=status.HTTP_201_CREATED)
async def submit_evidence(
    ticket_id: str,
    before: UploadFile | None = File(default=None),
    after: UploadFile = File(...),
    additional: list[UploadFile] = File(default=[]),
    description: str = Form(..., min_length=5, max_length=1000),
    completion_date: date = Form(...),
    latitude: float | None = Form(default=None),
    longitude: float | None = Form(default=None),
    accuracy_m: float | None = Form(default=None, ge=0),
    device_captured_at: str | None = Form(default=None, max_length=40),
    repair_type: str = Form(default="PERMANENT", pattern="^(?i:temporary|permanent)$"),
    remarks: str = Form(default="", max_length=500),
    task_id: str | None = Form(default=None, max_length=64),
    capture_session_id: str | None = Form(default=None, max_length=64),
    idempotency_key: str | None = Form(default=None, max_length=128),
    before_capture_source: str | None = Form(default=None, max_length=32),
    after_capture_source: str | None = Form(default=None, max_length=32),
    before_latitude: float | None = Form(default=None),
    before_longitude: float | None = Form(default=None),
    before_accuracy_m: float | None = Form(default=None, ge=0),
    before_altitude_m: float | None = Form(default=None),
    before_heading_deg: float | None = Form(default=None),
    before_pitch_deg: float | None = Form(default=None),
    before_roll_deg: float | None = Form(default=None),
    before_captured_at: str | None = Form(default=None, max_length=40),
    before_timezone: str | None = Form(default=None, max_length=32),
    after_latitude: float | None = Form(default=None),
    after_longitude: float | None = Form(default=None),
    after_accuracy_m: float | None = Form(default=None, ge=0),
    after_altitude_m: float | None = Form(default=None),
    after_heading_deg: float | None = Form(default=None),
    after_pitch_deg: float | None = Form(default=None),
    after_roll_deg: float | None = Form(default=None),
    after_captured_at: str | None = Form(default=None, max_length=40),
    after_timezone: str | None = Form(default=None, max_length=32),
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ticket = _ticket(db, ticket_id, user)
    if ticket.status in {"CLOSED", "CLOSED_AUTO"}:
        raise HTTPException(status.HTTP_409_CONFLICT, "This grievance is closed.")
    if len(additional) > 4:
        raise HTTPException(422, "At most 4 additional photos.")
    files = ([await _read(before, "before")] if before is not None else [])
    files.append(await _read(after, "after"))
    files += [await _read(item, "additional") for item in additional]
    before_metadata = {
        "latitude": before_latitude,
        "longitude": before_longitude,
        "accuracy_m": before_accuracy_m,
        "altitude_m": before_altitude_m,
        "heading_deg": before_heading_deg,
        "pitch_deg": before_pitch_deg,
        "roll_deg": before_roll_deg,
        "captured_at": before_captured_at,
        "timezone": before_timezone,
        "capture_source": before_capture_source,
    }
    after_metadata = {
        "latitude": after_latitude,
        "longitude": after_longitude,
        "accuracy_m": after_accuracy_m,
        "altitude_m": after_altitude_m,
        "heading_deg": after_heading_deg,
        "pitch_deg": after_pitch_deg,
        "roll_deg": after_roll_deg,
        "captured_at": after_captured_at,
        "timezone": after_timezone,
        "capture_source": after_capture_source,
    }
    try:
        doc = evidence.submit(
            db,
            ticket,
            user,
            files=files,
            description=description,
            completion_date=completion_date,
            latitude=latitude,
            longitude=longitude,
            accuracy_m=accuracy_m,
            device_captured_at=device_captured_at,
            remarks=remarks,
            task_id=task_id,
            repair_type=repair_type,
            capture_session_id=capture_session_id,
            idempotency_key=idempotency_key,
            before_capture_source=before_capture_source,
            after_capture_source=after_capture_source,
            before_metadata=before_metadata,
            after_metadata=after_metadata,
        )
    except _ERRORS as exc:
        db.rollback()
        raise _http(exc) from exc
    return _view(doc, user)


@router.get("/grievances/{ticket_id}/evidence")
def ticket_evidence(ticket_id: str, user: User = Depends(require_department_or_staff),
                    db: Session = Depends(get_db)) -> dict[str, Any]:
    ticket = _ticket(db, ticket_id, user)
    return {
        "grievance": {
            "ticket_id": ticket.ticket_id, "description": ticket.description_scrubbed, "category": ticket.category,
            "subcategory": ticket.subcategory, "department": ticket.department, "location": ticket.location,
            "latitude": ticket.latitude, "longitude": ticket.longitude, "status": ticket.status,
        },
        "complaint_photos": [{"att_id": a.att_id, "file_uri": a.file_uri, "thumbnail_uri": a.thumbnail_uri}
                             for a in evidence.complaint_photos(db, ticket)],
        "submissions": [_view(d, user) for d in evidence.for_ticket(ticket_id)],
        "blocked_reason": evidence.blocks_resolution(ticket),
        # Tasks this user may attach evidence to.
        "tasks": [{"task_id": t["task_id"], "title": t["title"], "department": t["department"],
                   "status": t["status"]}
                  for t in (tasks.load(ticket_id) or {}).get("tasks", [])
                  if t["status"] != "CANCELLED"
                  and (user.role != "department" or t["department_id"] == user.department_id)],
    }


@router.get("/evidence")
def evidence_queue(filter: str = "all", user: User = Depends(require_department_or_staff),
                   db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = []
    for doc in _department_scope(user, evidence.all_cases()):
        ticket = db.get(Ticket, doc["ticket_id"])
        if ticket is None or ((ticket.sensitive or ticket.restricted or ticket.identity_hiding) and user.role not in SENSITIVE_ROLES):
            continue
        reuse = any(m["match_type"] in {"EXACT_MATCH", "HIGH_SIMILARITY"} for m in doc["matches"])
        rows.append({k: doc[k] for k in ("evidence_id", "ticket_id", "version", "department", "department_id",
                                         "officer_name", "category", "created_at", "review_status", "overall",
                                         "priority")}
                    | {"task_id": doc.get("task_id"), "repair_type": doc.get("repair_type", "PERMANENT")}
                    | {"duplicate_warning": reuse, "location_status": doc["location"]["status"],
                       "timestamp_status": doc["timestamps"]["status"]}
                    | _scoring_summary(doc))
    views = {
        "all": lambda r: True,
        "pending": lambda r: r["review_status"] in {"PENDING_REVIEW", "ESCALATED"},
        "matched": lambda r: r["overall"] == "MATCHED",
        "suspicious": lambda r: r["overall"] == "SUSPICIOUS",
        "uncertain": lambda r: r["overall"] in {"UNCERTAIN", "INSUFFICIENT"},
        "more": lambda r: r["review_status"] in {"MORE_EVIDENCE_REQUIRED", "REINSPECTION_REQUIRED"},
        "approved": lambda r: r["review_status"] == "APPROVED",
        "rejected": lambda r: r["review_status"] == "REJECTED",
    }
    if filter not in views:
        raise HTTPException(422, "Unknown filter.")
    live = [r for r in rows if r["review_status"] != "SUPERSEDED"]
    return {"counts": {name: sum(1 for r in live if test(r)) for name, test in views.items()},
            "cases": [r for r in live if views[filter](r)]}


def _is_image_ref(content_type: str | None, uri: str | None) -> bool:
    if not uri or not str(uri).strip():
        return False
    ct = str(content_type or "").lower()
    if ct.startswith("image/"):
        return True
    low = str(uri).lower().split("?", 1)[0]
    if low.endswith((".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp")):
        return True
    return "/api/media/" in low or "/media/" in low or "/uploads/" in low


def _append_unique_photo(target: list[dict[str, Any]], seen: set[str], item: dict[str, Any]) -> None:
    url = str(item.get("url") or "").strip()
    if not url or url in seen:
        return
    seen.add(url)
    target.append(item)


@router.get("/evidence/gallery")
def evidence_gallery(
    filter: str = "all",
    q: str = "",
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return every grievance with at least one real before/after image plus status and analyzer data."""
    allowed_filters = {"all", "both", "before_only", "after_only", "analyzed", "pending_review"}
    if filter not in allowed_filters:
        raise HTTPException(422, "Unknown gallery filter.")

    all_tickets = db.query(Ticket).all()
    if user.role == "department":
        all_tickets = [
            t for t in all_tickets
            if user.department_id and (
                t.department_id == user.department_id
                or tasks.has_department(t.ticket_id, user.department_id)
            )
        ]

    # Preload related records once (no N+1 queries).
    wo_by_ticket: dict[str, list[WorkOrder]] = {}
    for wo in db.query(WorkOrder).all():
        wo_by_ticket.setdefault(str(wo.ticket_id), []).append(wo)

    att_by_ticket: dict[str, list[Attachment]] = {}
    att_by_draft: dict[str, list[Attachment]] = {}
    for att in db.query(Attachment).all():
        if att.ticket_id:
            att_by_ticket.setdefault(str(att.ticket_id), []).append(att)
        if att.draft_id:
            att_by_draft.setdefault(str(att.draft_id), []).append(att)

    wo_ev_by_ticket: dict[str, list[WorkOrderEvidence]] = {}
    for ev in db.query(WorkOrderEvidence).all():
        if ev.grievance_id:
            wo_ev_by_ticket.setdefault(str(ev.grievance_id), []).append(ev)

    formal_by_ticket: dict[str, list[dict[str, Any]]] = {}
    for doc in evidence.all_cases():
        if doc.get("review_status") == "SUPERSEDED":
            continue
        formal_by_ticket.setdefault(str(doc["ticket_id"]), []).append(doc)

    items: list[dict[str, Any]] = []
    for ticket in all_tickets:
        if (ticket.sensitive or ticket.restricted or ticket.identity_hiding) and user.role not in SENSITIVE_ROLES:
            continue

        tid = ticket.ticket_id
        before_images: list[dict[str, Any]] = []
        after_images: list[dict[str, Any]] = []
        seen_before: set[str] = set()
        seen_after: set[str] = set()
        vision_notes: list[dict[str, Any]] = []

        # 1. Citizen / ticket / draft attachments
        ticket_atts: list[Attachment] = list(att_by_ticket.get(tid, []))
        if ticket.draft_id:
            known_ids = {a.att_id for a in ticket_atts}
            ticket_atts += [a for a in att_by_draft.get(str(ticket.draft_id), []) if a.att_id not in known_ids]

        wos = wo_by_ticket.get(tid, [])
        wo_after_uris = {str(w.after_photo_url or "").strip() for w in wos if w.after_photo_url}

        for att in ticket_atts:
            if not _is_image_ref(att.content_type, att.file_uri):
                continue
            if att.vision_note_json:
                vision_notes.append({
                    "att_id": att.att_id,
                    "source": "attachment",
                    "note": att.vision_note_json,
                })
            entry = {
                "url": att.file_uri,
                "thumbnail_url": att.thumbnail_uri,
                "att_id": att.att_id,
                "source": "citizen_upload" if att.uploaded_by == ticket.user_id else "officer_upload",
                "created_at": att.created_at.isoformat() if att.created_at else None,
            }
            if str(att.file_uri).strip() in wo_after_uris or (att.work_order_id and att.uploaded_by != ticket.user_id):
                _append_unique_photo(after_images, seen_after, entry)
            else:
                _append_unique_photo(before_images, seen_before, entry)

        # 2. Work-order before/after URLs and analyzer output
        ai_verifications: list[dict[str, Any]] = []
        wo_summaries: list[dict[str, Any]] = []
        for wo in wos:
            if wo.before_photo_url and _is_image_ref(None, wo.before_photo_url):
                _append_unique_photo(before_images, seen_before, {
                    "url": wo.before_photo_url,
                    "source": "work_order_before",
                    "work_order_id": wo.work_order_id,
                    "created_at": wo.created_at.isoformat() if wo.created_at else None,
                })
            if wo.after_photo_url and _is_image_ref(None, wo.after_photo_url):
                _append_unique_photo(after_images, seen_after, {
                    "url": wo.after_photo_url,
                    "source": "work_order_after",
                    "work_order_id": wo.work_order_id,
                    "created_at": (wo.completed_at or wo.updated_at).isoformat() if (wo.completed_at or wo.updated_at) else None,
                })
            if wo.ai_verification_json:
                ai_verifications.append({
                    "work_order_id": wo.work_order_id,
                    "result": wo.ai_verification_json,
                })
            wo_summaries.append({
                "work_order_id": wo.work_order_id,
                "department": wo.department,
                "status": wo.status,
                "notes": wo.notes or "",
                "completed_at": wo.completed_at.isoformat() if wo.completed_at else None,
                "verified_at": wo.verified_at.isoformat() if wo.verified_at else None,
                "has_before": bool(wo.before_photo_url),
                "has_after": bool(wo.after_photo_url),
            })

        # 3. WorkOrderEvidence rows
        for ev in wo_ev_by_ticket.get(tid, []):
            if str(ev.evidence_type or "").upper() == "IMAGE" or _is_image_ref(None, ev.file_url):
                _append_unique_photo(after_images, seen_after, {
                    "url": ev.file_url,
                    "source": "work_order_evidence",
                    "work_order_id": ev.work_order_id,
                    "verification_status": ev.verification_status,
                    "created_at": ev.created_at.isoformat() if ev.created_at else None,
                })

        # 4. Formal Extension 04 field_evidence submissions
        formal_docs = sorted(
            formal_by_ticket.get(tid, []),
            key=lambda d: int(d.get("version") or 0),
        )
        latest_formal = formal_docs[-1] if formal_docs else None
        formal_summary: dict[str, Any] | None = None
        if latest_formal is not None:
            for ph in latest_formal.get("photos") or []:
                role = str(ph.get("role") or "").lower()
                uri = ph.get("file_uri")
                if not uri:
                    continue
                entry = {
                    "url": uri,
                    "att_id": ph.get("att_id"),
                    "source": f"field_evidence_{role or 'photo'}",
                    "created_at": latest_formal.get("created_at"),
                }
                if role == "before":
                    _append_unique_photo(before_images, seen_before, entry)
                elif role == "after":
                    _append_unique_photo(after_images, seen_after, entry)
                else:
                    _append_unique_photo(after_images, seen_after, entry)
            findings = list(latest_formal.get("findings") or [])
            formal_summary = {
                "evidence_id": latest_formal.get("evidence_id"),
                "version": latest_formal.get("version"),
                "review_status": latest_formal.get("review_status"),
                "overall": latest_formal.get("overall"),
                "repair_type": latest_formal.get("repair_type", "PERMANENT"),
                "officer_name": latest_formal.get("officer_name"),
                "created_at": latest_formal.get("created_at"),
                "location_status": (latest_formal.get("location") or {}).get("status"),
                "distance_m": (latest_formal.get("location") or {}).get("distance_m"),
                "timestamp_status": (latest_formal.get("timestamps") or {}).get("status"),
                "ai": latest_formal.get("ai") or {"available": False},
                "matched_count": sum(1 for f in findings if f.get("category") == "MATCHED"),
                "suspicious_count": sum(1 for f in findings if f.get("category") == "SUSPICIOUS"),
                "uncertain_count": sum(1 for f in findings if f.get("category") == "UNCERTAIN"),
                "findings_count": len(findings),
                "duplicate_warning": any(
                    m.get("match_type") in {"EXACT_MATCH", "HIGH_SIMILARITY"}
                    for m in (latest_formal.get("matches") or [])
                ),
                **_scoring_summary(latest_formal),
            }

        # Strict user requirement: ONLY show grievances with at least ONE real image.
        if not before_images and not after_images:
            continue

        has_before = len(before_images) > 0
        has_after = len(after_images) > 0
        has_formal_ai = bool(formal_summary and (formal_summary.get("ai") or {}).get("available"))
        has_analyzer = bool(ai_verifications or vision_notes or has_formal_ai)

        items.append({
            "ticket_id": tid,
            "summary_en": ticket.summary_en or ticket.description_scrubbed or "",
            "category": ticket.category,
            "subcategory": ticket.subcategory,
            "department_id": ticket.department_id,
            "department": ticket.department,
            "location": ticket.location or ticket.broad_location_locality or "",
            "status": ticket.status,
            "priority_band": ticket.priority_band,
            "priority_score": ticket.priority_score,
            "created_at": ticket.created_at.isoformat() if ticket.created_at else None,
            "resolved_at": (ticket.resolved_at or ticket.closed_at).isoformat() if (ticket.resolved_at or ticket.closed_at) else None,
            "before_images": before_images,
            "after_images": after_images,
            "total_images": len(before_images) + len(after_images),
            "has_before": has_before,
            "has_after": has_after,
            "has_pair": has_before and has_after,
            "has_analyzer": has_analyzer,
            "work_orders": wo_summaries,
            "ai_verifications": ai_verifications,
            "vision_notes": vision_notes,
            "formal_evidence": formal_summary,
        })

    items.sort(key=lambda r: r.get("resolved_at") or r.get("created_at") or "", reverse=True)

    search = q.strip().lower()
    if search:
        items = [
            r for r in items
            if search in " ".join([
                r["ticket_id"],
                r["category"] or "",
                r["subcategory"] or "",
                r["department"] or "",
                r["location"] or "",
                r["status"] or "",
            ]).lower()
        ]

    predicates = {
        "all": lambda r: True,
        "both": lambda r: r["has_pair"],
        "before_only": lambda r: r["has_before"] and not r["has_after"],
        "after_only": lambda r: r["has_after"] and not r["has_before"],
        "analyzed": lambda r: r["has_analyzer"],
        "pending_review": lambda r: bool(
            r["formal_evidence"]
            and r["formal_evidence"].get("review_status") in {"PENDING_REVIEW", "ESCALATED"}
        ),
    }

    counts = {name: sum(1 for r in items if pred(r)) for name, pred in predicates.items()}
    return {
        "counts": counts,
        "items": [r for r in items if predicates[filter](r)],
    }


def _load_att_bytes(att: Attachment | None) -> bytes | None:
    if att is None or not att.filename:
        return None
    try:
        from app.core.media import resolve_local_media_path

        path = resolve_local_media_path(att.filename)
        if path.is_file():
            return path.read_bytes()
    except Exception:
        return None
    return None


@router.post("/evidence/gallery/{ticket_id}/analyze")
def analyze_gallery_images(
    ticket_id: str,
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Run real vision AI analysis on a grievance's stored before/after images against the complaint."""
    from app.core.llm import get_llm_client
    from app.services.civic_vision import analyze_civic_photo

    ticket = _ticket(db, ticket_id, user)
    wos = list(db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket.ticket_id).all())
    atts = list(db.query(Attachment).filter(Attachment.ticket_id == ticket.ticket_id).all())
    if ticket.draft_id:
        known = {a.att_id for a in atts}
        atts += [a for a in db.query(Attachment).filter(Attachment.draft_id == ticket.draft_id).all() if a.att_id not in known]

    wo_after_uris = {str(w.after_photo_url or "").strip() for w in wos if w.after_photo_url}
    before_atts = [
        a for a in atts
        if _is_image_ref(a.content_type, a.file_uri)
        and str(a.file_uri).strip() not in wo_after_uris
        and not (a.work_order_id and a.uploaded_by != ticket.user_id)
    ]
    after_atts = [
        a for a in atts
        if _is_image_ref(a.content_type, a.file_uri)
        and (str(a.file_uri).strip() in wo_after_uris or (a.work_order_id and a.uploaded_by != ticket.user_id))
    ]
    if not before_atts and not after_atts:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No stored images found for this grievance.")

    complaint_ctx = (
        f"{ticket.category} / {ticket.subcategory}: {ticket.summary_en or ticket.description_scrubbed}"
    ).strip()
    loc_ctx = {
        k: v for k, v in {
            "taluka": ticket.broad_location_taluka,
            "locality": ticket.broad_location_locality,
        }.items() if v
    }

    before_reports: list[dict[str, Any]] = []
    before_bytes: bytes | None = None
    for idx, b_att in enumerate(before_atts[:3]):
        b_raw = _load_att_bytes(b_att)
        if b_raw is None:
            continue
        if idx == 0 or before_bytes is None:
            before_bytes = b_raw
        report = analyze_civic_photo(
            db,
            b_att,
            draft_context=complaint_ctx,
            location_context=loc_ctx,
            original_image_bytes=b_raw,
        )
        b_att.vision_note_json = report
        before_reports.append(report)
        db.flush()
    before_report: dict[str, Any] | None = before_reports[0] if before_reports else None

    comparison_report: dict[str, Any] | None = None
    after_bytes: bytes | None = None
    after_att = after_atts[0] if after_atts else None
    if after_att is not None:
        after_bytes = _load_att_bytes(after_att)
        if after_bytes is not None:
            llm = get_llm_client("vision")
            if before_bytes is not None:
                cmp_raw = llm.compare_images(
                    [
                        ("Before photo (citizen complaint)", before_bytes),
                        ("After photo (department repair)", after_bytes),
                    ],
                    context=complaint_ctx,
                )
                if isinstance(cmp_raw, dict) and "failure" not in cmp_raw:
                    imp = str(cmp_raw.get("improvement") or "unclear").lower()
                    same_loc = str(cmp_raw.get("same_location") or "unclear").lower()
                    appears = (
                        "yes" if (imp == "yes" and same_loc != "no")
                        else ("no" if (imp == "no" or same_loc == "no") else "unclear")
                    )
                    comparison_report = {
                        **cmp_raw,
                        "mode": "before_after_comparison",
                        "appears_resolved": appears,
                        "complaint_context": complaint_ctx[:300],
                        "verified": False,
                    }
            if comparison_report is None:
                res_raw = llm.analyze_image(
                    after_bytes,
                    content_type=after_att.content_type or "image/jpeg",
                    draft_context=complaint_ctx,
                    mode="resolution",
                )
                comparison_report = {
                    **res_raw,
                    "mode": "after_only_check",
                    "complaint_context": complaint_ctx[:300],
                }
            for wo in wos:
                wo.ai_verification_json = comparison_report
            db.flush()

    db.commit()
    return {
        "ticket_id": ticket.ticket_id,
        "before_analyzed": before_report is not None,
        "before_analyzed_count": len(before_reports),
        "after_analyzed": comparison_report is not None,
        "before_report": before_report,
        "before_reports": before_reports,
        "after_report": comparison_report,
        "vision_offline": bool(
            any(r.get("model") == "pillow-inspection-fallback" for r in before_reports)
            or (comparison_report and comparison_report.get("model") == "pillow-inspection-fallback")
        ),
    }


class FieldVerificationPolicyUpdate(BaseModel):
    require_before_after_photos: bool | None = None
    enable_duplicate_detection: bool | None = None
    enable_crop_detection: bool | None = None
    enable_location_verification: bool | None = None
    enable_timestamp_verification: bool | None = None
    enable_ai_visual_assessment: bool | None = None
    require_human_review_for_doubtful: bool | None = None
    auto_close_by_ai: bool | None = None
    location_match_m: int | None = None
    location_tolerance_m: int | None = None
    plausible_score_threshold: float | None = None
    heading_similar_deg: float | None = None
    pitch_similar_deg: float | None = None
    roll_similar_deg: float | None = None
    phash_max_distance: int | None = None
    copy_correlation_min: float | None = None


@router.get("/evidence/policy")
def get_evidence_policy(
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    pol = verification_policy.load_field_verification_policy(db)
    cfg = db.query(PolicyConfig).order_by(desc(PolicyConfig.version)).first()
    return {
        **pol,
        "updated_at": cfg.created_at.isoformat() if (cfg is not None and cfg.created_at) else None,
        "updated_by": cfg.updated_by if cfg is not None else None,
    }


@router.put("/evidence/policy")
def update_evidence_policy(
    body: FieldVerificationPolicyUpdate,
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if user.role != "admin":
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Only administrators can update the field verification policy.",
        )
    cur = policy_agent.get_active_policy_config(db)
    extra = dict(cur.config_json or {})
    existing_fv = extra.get("field_verification") if isinstance(extra.get("field_verification"), dict) else {}
    incoming = body.model_dump(exclude_unset=True)
    merged = {**existing_fv, **incoming}
    sanitized = verification_policy.sanitize_policy_update(merged)
    if (
        "location_match_m" in sanitized
        and "location_tolerance_m" in sanitized
        and sanitized["location_tolerance_m"] < sanitized["location_match_m"]
    ):
        sanitized["location_tolerance_m"] = sanitized["location_match_m"]
    extra["field_verification"] = sanitized

    new_cfg = PolicyConfig(
        version=cur.version + 1,
        auto_resolve_confidence_min=cur.auto_resolve_confidence_min,
        human_review_confidence_below=cur.human_review_confidence_below,
        rag_min_top_similarity=cur.rag_min_top_similarity,
        rag_min_supporting_cases=cur.rag_min_supporting_cases,
        rag_min_resolution_rate=cur.rag_min_resolution_rate,
        max_urgency_for_auto_resolve=cur.max_urgency_for_auto_resolve,
        auto_resolve_enabled=cur.auto_resolve_enabled,
        reopen_sla_days=cur.reopen_sla_days,
        config_json=extra,
        updated_by=user.user_id,
    )
    db.add(new_cfg)
    db.flush()
    log_human_audit(
        db,
        actor="HUMAN",
        actor_id=user.user_id,
        action="FIELD_VERIFICATION_POLICY_UPDATED",
        reasoning=f"Admin updated field verification policy to V{new_cfg.version}.",
        output_ref=f"policy_config/v{new_cfg.version}",
        commit=True,
    )
    pol = verification_policy.load_field_verification_policy(db)
    return {
        **pol,
        "policy_version": f"V{new_cfg.version}",
        "updated_at": new_cfg.created_at.isoformat() if new_cfg.created_at else None,
        "updated_by": new_cfg.updated_by,
    }


@router.get("/evidence/{evidence_id}/matches")
def evidence_matches(
    evidence_id: str,
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        doc = evidence.get(evidence_id)
    except _ERRORS as exc:
        raise _http(exc) from exc
    _ticket(db, doc["ticket_id"], user)
    if user.role == "department" and doc["department_id"] != user.department_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This evidence belongs to another department.")
    return {"evidence_id": evidence_id, "matches": _view(doc, user)["matches"]}


@router.get("/evidence/{evidence_id}")
def evidence_detail(evidence_id: str, user: User = Depends(require_department_or_staff),
                    db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        doc = evidence.get(evidence_id)
    except _ERRORS as exc:
        raise _http(exc) from exc
    _ticket(db, doc["ticket_id"], user)
    if user.role == "department" and doc["department_id"] != user.department_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This evidence belongs to another department.")
    return _view(doc, user)


class Review(BaseModel):
    action: Literal["approve", "reject", "request_more", "reinspect", "escalate"]
    remarks: str = Field(default="", max_length=500)


@router.post("/evidence/{evidence_id}/review")
def review_evidence(evidence_id: str, body: Review, user: User = Depends(require_staff),
                    db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        ticket = _ticket(db, evidence.get(evidence_id)["ticket_id"], user)
        return _view(evidence.review(db, ticket, evidence_id, user, body.action, body.remarks), user)
    except _ERRORS as exc:
        db.rollback()
        raise _http(exc) from exc


# --- Requests that expect an answer ---------------------------------------------------------
class NewRequest(BaseModel):
    ticket_id: str = Field(max_length=64)
    kind: Literal["FIELD_VERIFICATION", "SENIOR_QUERY"] = "FIELD_VERIFICATION"
    assignee_id: str = Field(max_length=64)
    note: str = Field(min_length=5, max_length=500)


class Reply(BaseModel):
    note: str = Field(min_length=5, max_length=500)


class Advance(BaseModel):
    hours: int = Field(ge=1, le=720)


def _demo_allowed() -> bool:
    settings = get_settings()
    return settings.evidence_demo_enabled and settings.app_env.strip().lower() != "production"


@router.post("/response-requests", status_code=status.HTTP_201_CREATED)
def create_request(body: NewRequest, user: User = Depends(require_staff), db: Session = Depends(get_db)) -> dict[str, Any]:
    ticket = _ticket(db, body.ticket_id, user)
    assignee = db.get(User, body.assignee_id)
    if assignee is None or assignee.role == "citizen" or not assignee.is_active:
        raise HTTPException(422, "Choose an active officer.")
    if assignee.role == "department" and assignee.department_id != ticket.department_id:
        raise HTTPException(422, "That officer belongs to another department.")
    doc = requests.create(db, ticket, kind=body.kind, assignee=assignee, actor=user, note=body.note)
    db.commit()
    return doc


@router.get("/response-requests")
def list_requests(user: User = Depends(require_department_or_staff), db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = requests.listing()
    if user.role == "department":
        rows = [r for r in rows if r["assignee_id"] == user.user_id or r["department_id"] == user.department_id]
    if user.role not in SENSITIVE_ROLES:
        visible = []
        for row in rows:
            ticket = db.get(Ticket, row["ticket_id"])
            if ticket is None:
                continue
            if (ticket.sensitive or ticket.restricted or ticket.identity_hiding) and row.get("assignee_id") != user.user_id:
                continue
            visible.append(row)
        rows = visible
    return {"requests": rows, "demo_clock": _demo_allowed() and user.role in SENSITIVE_ROLES}


def _own_request(db: Session, request_id: str, user: User) -> tuple[Ticket, dict[str, Any]]:
    doc = requests.get(request_id)
    if doc["assignee_id"] != user.user_id and user.role not in SENSITIVE_ROLES:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the officer it was sent to can answer this request.")
    ticket = db.get(Ticket, doc["ticket_id"])
    if ticket is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found.")
    return ticket, doc


@router.post("/response-requests/{request_id}/acknowledge")
def acknowledge_request(request_id: str, user: User = Depends(require_department_or_staff),
                        db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        ticket, doc = _own_request(db, request_id, user)
        doc = requests.acknowledge(db, ticket, doc, user)
    except _ERRORS as exc:
        raise _http(exc) from exc
    db.commit()
    return doc


@router.post("/response-requests/{request_id}/respond")
def respond_request(request_id: str, body: Reply, user: User = Depends(require_department_or_staff),
                    db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        ticket, doc = _own_request(db, request_id, user)
        doc = requests.respond(db, ticket, doc, user, body.note)
    except _ERRORS as exc:
        raise _http(exc) from exc
    db.commit()
    return doc


@router.post("/response-requests/process")
def process_requests(user: User = Depends(require_sensitive_access), db: Session = Depends(get_db)) -> dict[str, int]:
    return requests.process_due(db)


@router.post("/response-requests/demo/advance")
def demo_advance(body: Advance, user: User = Depends(require_sensitive_access),
                 db: Session = Depends(get_db)) -> dict[str, int]:
    """Test clock: run the deadline check as if this many hours had passed."""
    if not _demo_allowed():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "The demo clock is not enabled.")
    return requests.process_due(db, now=requests.now_utc() + timedelta(hours=body.hours))


# --- Recurring issues -----------------------------------------------------------------------
class Adjust(BaseModel):
    action: Literal["link", "unlink", "assess", "reinspect"]
    ticket_id: str | None = Field(default=None, max_length=64)
    cause: str | None = Field(default=None, max_length=32)
    remarks: str = Field(min_length=5, max_length=500)


@router.get("/recurring-issues")
def recurring_issues(filter: str = "all", user: User = Depends(require_department_or_staff),
                     db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = _department_scope(user, recurrence.detect(db))
    views = {
        "all": lambda r: True,
        "high": lambda r: r["high_recurrence"],
        "failures": lambda r: r["repeat_failures"] > 0,
        "unresolved": lambda r: r["status"] == "UNRESOLVED",
        "reopened": lambda r: r["reopened"],
    }
    if filter not in views:
        raise HTTPException(422, "Unknown filter.")
    departments: dict[str, int] = {}
    for row in rows:
        departments[row["department"]] = departments.get(row["department"], 0) + 1
    return {"counts": {name: sum(1 for r in rows if test(r)) for name, test in views.items()},
            "by_department": departments,
            "issues": sorted((r for r in rows if views[filter](r)), key=lambda r: r["last_reported"], reverse=True)}


@router.post("/recurring-issues/{issue_id}")
def adjust_issue(issue_id: str, body: Adjust, user: User = Depends(require_staff),
                 db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return recurrence.adjust(db, issue_id, user, action=body.action, ticket_id=body.ticket_id, cause=body.cause,
                                 remarks=body.remarks)
    except _ERRORS as exc:
        raise _http(exc) from exc
