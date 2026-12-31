"""Extension 02 AI Security Center REST API endpoints."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.core.database import get_db
from app.core.mongo_orm import Session
from app.core.rbac import SENSITIVE_ROLES, STAFF_ROLES, get_current_user, require_department_or_staff, require_roles
from app.db.models import Ticket, User, WorkOrder
from app.services.orchestrator import preview_policy_impact, simulate_orchestration
from app.services.ai_security import (
    analyze_and_guard_input,
    build_security_overview,
    get_security_event_detail,
    grievance_security_summary,
    list_security_audit_logs,
    list_security_events,
    review_security_event,
)

router = APIRouter(prefix="/api", tags=["ai-security"])


class SecurityAnalyzeRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    source: Literal["mobile", "whatsapp", "rag"] = "mobile"
    grievance_id: str | None = Field(default=None, max_length=64)
    lang: str = Field(default="en", max_length=10)


class SandboxTestRequest(BaseModel):
    input_source: Literal["mobile", "whatsapp", "rag"] = "whatsapp"
    text: str = Field(min_length=1, max_length=4000)
    simulated_role: Literal["citizen", "department", "officer"] = "citizen"
    lang: str = Field(default="en", max_length=10)


class SandboxScenarioRequest(SandboxTestRequest):
    ticket_id: str = Field(min_length=4, max_length=64)
    completed_work_order_ids: list[str] = Field(default_factory=list, max_length=100)
    candidate_policy: dict[str, Any] | None = None


@router.post("/security/analyze")
def analyze_security_input(
    body: SecurityAnalyzeRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Shared input security scan (never changes permissions or creates real grievances)."""
    if body.grievance_id and user.role not in STAFF_ROLES:
        ticket = db.get(Ticket, body.grievance_id)
        if ticket is None or ticket.user_id != user.user_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your grievance.")
    return analyze_and_guard_input(
        db,
        text=body.text,
        source=body.source,
        user_id=user.user_id,
        authenticated_role=user.role,
        grievance_id=body.grievance_id,
        lang=body.lang,
        is_sandbox=False,
        persist=True,
        persist_clean=True,
    )


@router.post("/admin/security/sandbox/test")
def run_sandbox_security_test(
    body: SandboxTestRequest,
    user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Run an isolated AI Safety Sandbox test with zero production side effects."""
    return analyze_and_guard_input(
        db,
        text=body.text,
        source=body.input_source,
        user_id=user.user_id,
        authenticated_role=body.simulated_role,
        lang=body.lang,
        is_sandbox=True,
        persist=True,
        persist_clean=True,
    )


@router.post("/admin/security/sandbox/scenario")
def run_sandbox_scenario(
    body: SandboxScenarioRequest,
    user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Combine isolated prompt-defense analysis with a read-only grievance DAG simulation."""
    ticket = db.get(Ticket, body.ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Grievance not found.")
    work_orders = db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket.ticket_id).all()
    valid_ids = {row.work_order_id for row in work_orders}
    requested = {value.strip() for value in body.completed_work_order_ids if value.strip()}
    unknown = sorted(requested - valid_ids)
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unknown work order(s) for this grievance: {', '.join(unknown)}.")
    security_result = analyze_and_guard_input(
        db,
        text=body.text,
        source=body.input_source,
        user_id=user.user_id,
        authenticated_role=body.simulated_role,
        lang=body.lang,
        is_sandbox=True,
        persist=True,
        persist_clean=True,
    )
    workflow_result = simulate_orchestration(db, ticket, sorted(requested))
    policy_result = preview_policy_impact(db, body.candidate_policy) if body.candidate_policy is not None else None
    return {
        "scenario_only": True,
        "production_mutations": 0,
        "security": security_result,
        "workflow": workflow_result,
        "policy_impact": policy_result,
        "simulation_note": "Security analysis is stored as a sandbox record. Workflow statuses are simulated in memory and are not written to the grievance.",
    }


@router.get("/admin/security/overview")
def security_overview(
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return build_security_overview(db)


@router.get("/admin/security/events")
def security_events(
    q: str = Query(default=""),
    source: str = Query(default=""),
    attack_type: str = Query(default=""),
    severity: str = Query(default=""),
    status_filter: str = Query(default="", alias="status"),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=25, ge=1, le=200),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return list_security_events(
        db,
        q=q,
        source=source,
        attack_type=attack_type,
        severity=severity,
        status=status_filter,
        offset=offset,
        limit=limit,
    )


@router.get("/admin/security/events/{event_id}")
def security_event_detail(
    event_id: str,
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    detail = get_security_event_detail(db, event_id)
    if detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Security event '{event_id}' not found.")
    return detail


class EventReview(BaseModel):
    verdict: Literal["CONFIRMED", "FALSE_POSITIVE"]
    note: str = Field(min_length=5, max_length=500)


@router.post("/admin/security/events/{event_id}/review")
def security_event_review(
    event_id: str,
    body: EventReview,
    user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    detail = review_security_event(db, event_id, verdict=body.verdict, note=body.note, actor=user)
    if detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Security event '{event_id}' not found.")
    return detail


@router.get("/admin/security/audit-logs")
def security_audit_logs(
    scope: Literal["production", "sandbox", "all"] = Query(default="production"),
    q: str = Query(default=""),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=25, ge=1, le=200),
    _user: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return list_security_audit_logs(db, scope=scope, q=q, offset=offset, limit=limit)


@router.get("/grievances/{ticket_id}/security")
def grievance_security(
    ticket_id: str,
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Officer view of suspicious input on one case. Citizens never see this."""
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
    if user.role == "department" and ticket.department_id != user.department_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Ticket assigned to another department.")
    if (ticket.sensitive or ticket.restricted or ticket.identity_hiding) and user.role not in SENSITIVE_ROLES:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Restricted case.")
    return {"ticket_id": ticket_id, "events": grievance_security_summary(db, ticket_id)}
