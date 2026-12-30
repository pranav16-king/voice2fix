"""Extension 05 (Silent Citizens and Poor Connectivity) REST API router."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator

from app.core.database import get_db
from app.core.mongo_orm import Session
from app.core.rbac import (
    DEPARTMENT_AND_STAFF_ROLES,
    STAFF_ROLES,
    get_current_user,
    require_roles,
)
from app.db.models import User
from app.services.reliability import (
    IdempotencyConflictError,
    build_connectivity_overview,
    cancel_followup,
    create_escalation_for_followup,
    delete_saved_draft,
    idempotent_submit_draft,
    list_connectivity_audit,
    list_department_followups,
    list_escalations,
    list_followups,
    list_saved_drafts,
    list_saved_drafts_admin,
    list_submission_records,
    mark_followup_answered,
    resolve_escalation,
    retry_outbox_message,
    send_followup_reminder,
)

router = APIRouter(prefix="/api", tags=["connectivity"])


class SubmissionSyncRequest(BaseModel):
    draft_id: str = Field(min_length=1, max_length=64)
    idempotency_key: str = Field(min_length=1, max_length=128)
    source: Literal["mobile", "whatsapp"] = "mobile"
    expected_version: int | None = Field(default=None, ge=1)
    submit_anyway: bool = True
    payload_overrides: dict[str, Any] | None = None


class FollowupAnswerRequest(BaseModel):
    followup_id: str | None = Field(default=None, max_length=64)
    question_id: str | None = Field(default=None, max_length=128)
    draft_id: str | None = Field(default=None, max_length=64)
    ticket_id: str | None = Field(default=None, max_length=64)
    response_text: str = Field(min_length=1, max_length=2000)
    source: Literal["mobile", "whatsapp"] = "mobile"


class FollowupEscalateRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=1000)
    notes: str | None = Field(default=None, max_length=2000)


class FollowupCancelRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=1000)

    @field_validator("reason")
    @classmethod
    def _reject_blank_reason(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Cancellation reason must not be blank.")
        return cleaned


class EscalationResolveRequest(BaseModel):
    status: Literal["IN_PROGRESS", "RESOLVED"] = "RESOLVED"
    notes: str = Field(default="", max_length=2000)
    outcome: str = Field(default="", max_length=2000)
    assigned_officer_id: str | None = Field(default=None, max_length=64)


def _raise_http(exc: Exception) -> None:
    if isinstance(exc, IdempotencyConflictError):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    if isinstance(exc, PermissionError):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    if isinstance(exc, LookupError):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    if isinstance(exc, RuntimeError):
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    if isinstance(exc, ValueError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    raise exc


@router.post("/reliability/submissions/sync")
def sync_submission(
    body: SubmissionSyncRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Idempotent offline-safe draft submission and retry sync."""
    try:
        return idempotent_submit_draft(
            db,
            user=user,
            draft_id=body.draft_id,
            idempotency_key=body.idempotency_key,
            source=body.source,
            expected_version=body.expected_version,
            submit_anyway=body.submit_anyway,
            payload_overrides=body.payload_overrides,
        )
    except Exception as exc:
        _raise_http(exc)


@router.get("/reliability/drafts/saved")
def get_saved_drafts(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return the authenticated citizen's unfinished saved drafts."""
    try:
        return list_saved_drafts(db, user=user)
    except Exception as exc:
        _raise_http(exc)


@router.delete("/reliability/drafts/{draft_id}")
def remove_saved_draft(
    draft_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Cancel/delete the caller's own unfinished draft (submitted drafts cannot be deleted)."""
    try:
        return delete_saved_draft(db, user=user, draft_id=draft_id)
    except Exception as exc:
        _raise_http(exc)


@router.post("/reliability/followups/answer")
def answer_followup(
    body: FollowupAnswerRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Record a citizen's response to a pending follow-up question."""
    try:
        return mark_followup_answered(
            db,
            user=user,
            response_text=body.response_text,
            followup_id=body.followup_id,
            question_id=body.question_id,
            draft_id=body.draft_id,
            ticket_id=body.ticket_id,
            source=body.source,
        )
    except Exception as exc:
        _raise_http(exc)


@router.get("/admin/connectivity/overview")
def admin_connectivity_overview(
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Real DB counts and recent status for Extension 05 connectivity reliability."""
    try:
        return build_connectivity_overview(db)
    except Exception as exc:
        _raise_http(exc)


@router.get("/admin/connectivity/drafts")
def admin_saved_drafts(
    q: str = Query(default=""),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return list_saved_drafts_admin(db, q=q, offset=offset, limit=limit)
    except Exception as exc:
        _raise_http(exc)


@router.get("/admin/connectivity/submissions")
def admin_submissions(
    status_filter: str = Query(default="", alias="status"),
    source: str = Query(default=""),
    q: str = Query(default=""),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
) -> dict[str, Any]:
    try:
        return list_submission_records(
            status=status_filter,
            source=source,
            q=q,
            offset=offset,
            limit=limit,
        )
    except Exception as exc:
        _raise_http(exc)


@router.get("/admin/connectivity/followups")
def admin_followups(
    status_filter: str = Query(default="", alias="status"),
    question_type: str = Query(default=""),
    source: str = Query(default=""),
    urgency: str = Query(default=""),
    q: str = Query(default=""),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
) -> dict[str, Any]:
    try:
        return list_followups(
            status=status_filter,
            question_type=question_type,
            source=source,
            urgency=urgency,
            q=q,
            offset=offset,
            limit=limit,
        )
    except Exception as exc:
        _raise_http(exc)


@router.post("/admin/connectivity/followups/{followup_id}/remind")
def admin_remind_followup(
    followup_id: str,
    user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return send_followup_reminder(db, followup_id=followup_id, actor_id=user.user_id)
    except Exception as exc:
        _raise_http(exc)


@router.post("/admin/connectivity/followups/{followup_id}/escalate")
def admin_escalate_followup(
    followup_id: str,
    body: FollowupEscalateRequest | None = None,
    user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return create_escalation_for_followup(
            db,
            followup_id=followup_id,
            actor_id=user.user_id,
            reason=body.reason if body else None,
            notes=body.notes if body else None,
        )
    except Exception as exc:
        _raise_http(exc)


@router.post("/admin/connectivity/followups/{followup_id}/cancel")
def admin_cancel_followup(
    followup_id: str,
    body: FollowupCancelRequest,
    user: User = Depends(require_roles(*STAFF_ROLES)),
) -> dict[str, Any]:
    try:
        return cancel_followup(followup_id=followup_id, actor_id=user.user_id, reason=body.reason)
    except Exception as exc:
        _raise_http(exc)


@router.get("/admin/connectivity/escalations")
def admin_escalations(
    department_id: str = Query(default=""),
    status_filter: str = Query(default="", alias="status"),
    q: str = Query(default=""),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    user: User = Depends(require_roles(*DEPARTMENT_AND_STAFF_ROLES)),
) -> dict[str, Any]:
    try:
        return list_escalations(
            user=user,
            department_id=department_id,
            status=status_filter,
            q=q,
            offset=offset,
            limit=limit,
        )
    except Exception as exc:
        _raise_http(exc)


@router.post("/admin/connectivity/escalations/{escalation_id}/resolve")
def admin_resolve_escalation(
    escalation_id: str,
    body: EscalationResolveRequest,
    user: User = Depends(require_roles(*DEPARTMENT_AND_STAFF_ROLES)),
) -> dict[str, Any]:
    try:
        return resolve_escalation(
            user=user,
            escalation_id=escalation_id,
            status_value=body.status,
            notes=body.notes,
            outcome=body.outcome,
            assigned_officer_id=body.assigned_officer_id,
        )
    except Exception as exc:
        _raise_http(exc)


@router.get("/admin/connectivity/audit")
def admin_connectivity_audit(
    event_type: str = Query(default=""),
    source: str = Query(default=""),
    q: str = Query(default=""),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
) -> dict[str, Any]:
    try:
        return list_connectivity_audit(
            event_type=event_type,
            source=source,
            q=q,
            offset=offset,
            limit=limit,
        )
    except Exception as exc:
        _raise_http(exc)


@router.post("/admin/connectivity/outbox/{outbox_id}/retry")
def admin_retry_outbox(
    outbox_id: str,
    user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return retry_outbox_message(db, outbox_id=outbox_id, actor_id=user.user_id)
    except Exception as exc:
        _raise_http(exc)


@router.get("/dept/followups")
def dept_followups(
    department_id: str | None = Query(default=None),
    status_filter: str = Query(default="", alias="status"),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    user: User = Depends(require_roles(*DEPARTMENT_AND_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return list_department_followups(
            db,
            user=user,
            department_id=department_id,
            status=status_filter,
            offset=offset,
            limit=limit,
        )
    except Exception as exc:
        _raise_http(exc)
