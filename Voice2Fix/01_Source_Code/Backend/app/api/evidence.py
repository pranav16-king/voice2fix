"""Extension 04 endpoints: field evidence, review, pending replies and recurring issues."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.database import get_db
from app.core.mongo_orm import Session
from app.core.rbac import SENSITIVE_ROLES, STAFF_ROLES, require_department_or_staff, require_sensitive_access, require_staff
from app.db.models import Ticket, User
from app.services import field_verification as evidence
from app.services import recurrence
from app.services import response_requests as requests
from app.services import tasks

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


@router.post("/grievances/{ticket_id}/evidence", status_code=status.HTTP_201_CREATED)
async def submit_evidence(
    ticket_id: str,
    before: UploadFile = File(...),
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
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ticket = _ticket(db, ticket_id, user)
    if ticket.status in {"CLOSED", "CLOSED_AUTO"}:
        raise HTTPException(status.HTTP_409_CONFLICT, "This grievance is closed.")
    if len(additional) > 4:
        raise HTTPException(422, "At most 4 additional photos.")
    files = [await _read(before, "before"), await _read(after, "after")]
    files += [await _read(item, "additional") for item in additional]
    try:
        doc = evidence.submit(db, ticket, user, files=files, description=description, completion_date=completion_date,
                              latitude=latitude, longitude=longitude, accuracy_m=accuracy_m,
                              device_captured_at=device_captured_at, remarks=remarks, task_id=task_id,
                              repair_type=repair_type)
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
                       "timestamp_status": doc["timestamps"]["status"]})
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
