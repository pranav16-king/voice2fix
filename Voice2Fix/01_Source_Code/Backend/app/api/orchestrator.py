"""Multi-Department Grievance Orchestrator REST API Router.

Exposes 17 RBAC-enforced endpoints for multi-issue analysis, idempotent
orchestrated submission, DAG/work-order inspection, routing approval, lifecycle
transitions, evidence verification, selective reopening, guarded closure,
read-only simulations, and live versioned policy preview/apply.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from app.core.database import get_db
from app.core.mongo_orm import Session, desc
from app.core.rbac import (
    SENSITIVE_ROLES,
    STAFF_ROLES,
    Role,
    get_current_user,
    require_admin,
    require_department_or_staff,
    require_roles,
    require_staff,
)
from app.db.models import CategoryMaster, Department, PolicyConfig, Ticket, WorkOrder
from app.services.multi_issue_extractor import combine_required_fields, extract_multi_issues
from app.services.missing_information import MissingInformationError, pending_fields, submit_answers
from app.services.orchestrator import (
    OrchestrationError,
    _RESTRICTED_PLACEHOLDER,
    add_issue_to_grievance,
    apply_orchestration_policy,
    orchestration_policy_history,
    rollback_orchestration_policy,
    approve_routing,
    assign_work_order,
    close_parent_grievance,
    create_or_get_orchestrated_grievance,
    get_active_orchestration_policy,
    get_orchestration_bundle,
    preview_policy_impact,
    reopen_work_order,
    simulate_orchestration,
    transition_work_order_status,
    upload_work_order_evidence,
    verify_work_order,
)

router = APIRouter(prefix="/api", tags=["multi-dept-orchestrator"])

require_supervisor_or_admin = require_roles(Role.ADMIN, Role.SUPERVISOR)


# ---------------------------------------------------------------------------
# Request Models
# ---------------------------------------------------------------------------


class AnalyzeRequest(BaseModel):
    text: str = Field(min_length=1, max_length=6000)
    source: str = Field(default="mobile", max_length=40)
    existing_fields: dict[str, Any] | None = None
    lang: str = Field(default="en", max_length=12)
    use_llm: bool = True


class SubmitOrchestratedRequest(BaseModel):
    text: str = Field(min_length=1, max_length=6000)
    location: str | None = Field(default=None, max_length=240)
    area: str | None = Field(default=None, max_length=120)
    district: str | None = Field(default=None, max_length=120)
    landmark: str | None = Field(default=None, max_length=160)
    existing_fields: dict[str, Any] | None = None
    source: str = Field(default="mobile", max_length=40)
    lang: str = Field(default="en", max_length=12)
    idempotency_key: str | None = Field(default=None, max_length=160)
    ticket_id: str | None = Field(default=None, max_length=64)
    use_llm: bool = True


class ApproveRoutingRequest(BaseModel):
    note: str = Field(default="", max_length=600)


class AddIssueRequest(BaseModel):
    category: str = Field(min_length=2, max_length=80)
    description: str = Field(min_length=2, max_length=1000)
    source_text: str = Field(default="", max_length=1000)
    task_type: str | None = Field(default=None, max_length=80)
    is_sensitive: bool = False
    depends_on_work_order_ids: list[str] = Field(default_factory=list)
    sla_hours: int | None = Field(default=None, ge=1, le=8760)
    is_mandatory: bool = True


class SimulateRequest(BaseModel):
    completed_work_order_ids: list[str] = Field(default_factory=list)


class CloseGrievanceRequest(BaseModel):
    resolution_text: str = Field(default="", max_length=2000)
    note: str = Field(default="", max_length=1000)
    waive_work_order_ids: list[str] = Field(default_factory=list)
    waive_reason: str | None = Field(default=None, max_length=500)


class AssignWorkOrderRequest(BaseModel):
    assignee_id: str | None = Field(default=None, max_length=80)
    department_id: str | None = Field(default=None, max_length=64)
    note: str = Field(default="", max_length=600)


class UpdateWorkOrderStatusRequest(BaseModel):
    status: str = Field(min_length=2, max_length=48)
    note: str = Field(default="", max_length=1000)
    waive_reason: str | None = Field(default=None, max_length=500)


class UploadEvidenceRequest(BaseModel):
    evidence_type: str = Field(default="IMAGE", max_length=32)
    file_url: str = Field(min_length=4, max_length=1000)
    notes: str = Field(default="", max_length=1000)


class VerifyWorkOrderRequest(BaseModel):
    evidence_id: str | None = Field(default=None, max_length=64)
    decision: str = Field(default="VERIFIED", max_length=24)
    notes: str = Field(default="", max_length=1000)


class ReopenWorkOrderRequest(BaseModel):
    reason: str = Field(min_length=5, max_length=1000)


class PolicyPayloadRequest(BaseModel):
    policy: dict[str, Any]


class PolicyApplyRequest(BaseModel):
    policy: dict[str, Any]
    note: str = Field(default="", max_length=1000)


# ---------------------------------------------------------------------------
# Internal Helpers (RBAC, Error Mapping, UI Bundle Adaptation)
# ---------------------------------------------------------------------------


def _raise_http(exc: OrchestrationError) -> None:
    raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


def _is_sensitive_ticket(ticket: Ticket) -> bool:
    return bool(ticket.sensitive or ticket.restricted or ticket.identity_hiding)


def _get_ticket_or_404(db: Session, ticket_id: str) -> Ticket:
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Grievance '{ticket_id}' not found.")
    return ticket


def _get_wo_and_ticket_or_404(db: Session, work_order_id: str) -> tuple[WorkOrder, Ticket]:
    wo = db.get(WorkOrder, work_order_id)
    if wo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Work order '{work_order_id}' not found.")
    ticket = _get_ticket_or_404(db, wo.ticket_id)
    return wo, ticket


def _enforce_ticket_read_access(db: Session, ticket: Ticket, user: Any) -> None:
    role = str(user.role or "").strip().lower()
    is_owner = ticket.user_id == user.user_id
    if role == Role.CITIZEN.value:
        if not is_owner:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to view this grievance.")
        return
    if _is_sensitive_ticket(ticket) and role not in SENSITIVE_ROLES and not is_owner:
        if role == Role.DEPARTMENT.value:
            # Department officers may view masked status strictly if assigned to a WO or ticket dept
            dept_id = user.department_id
            if not dept_id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Department membership required.")
            if ticket.department_id == dept_id or ticket.lead_department_id == dept_id:
                return
            assigned = (
                db.query(WorkOrder)
                .filter(WorkOrder.ticket_id == ticket.ticket_id, WorkOrder.department_id == dept_id)
                .first()
            )
            if assigned is not None:
                return
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Restricted sensitive case: Sensitive Cell, Supervisor, or Admin access required.",
        )
    if role == Role.DEPARTMENT.value:
        dept_id = user.department_id
        if not dept_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Department membership required.")
        if ticket.department_id == dept_id or ticket.lead_department_id == dept_id:
            return
        assigned = (
            db.query(WorkOrder)
            .filter(WorkOrder.ticket_id == ticket.ticket_id, WorkOrder.department_id == dept_id)
            .first()
        )
        if assigned is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to access a grievance outside your department.",
            )


def _enforce_wo_department_and_sensitivity(wo: WorkOrder, ticket: Ticket, user: Any, *, allow_staff: bool = True) -> None:
    role = str(user.role or "").strip().lower()
    if role == Role.DEPARTMENT.value:
        if not user.department_id or wo.department_id != user.department_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Department officers may only act on their own department's work orders.",
            )
        return
    if _is_sensitive_ticket(ticket) and role not in SENSITIVE_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Restricted sensitive case: Sensitive Cell, Supervisor, or Admin access required.",
        )
    if allow_staff and role in STAFF_ROLES:
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this work order action.")


def _find_ticket_by_idempotency_key(db: Session, user_id: str, idempotency_key: str) -> Ticket | None:
    clean = (idempotency_key or "").strip()
    if not clean:
        return None
    mdb = getattr(db, "mongo_db", None)
    if mdb is not None:
        doc = mdb[Ticket.__collection__].find_one(
            {
                "user_id": user_id,
                "$or": [
                    {"analysis_snapshot_json.submit_idempotency_key": clean},
                    {"analysis_snapshot_json.collected_fields.submit_idempotency_key": clean},
                ],
            },
            {"ticket_id": 1},
        )
        if doc and doc.get("ticket_id"):
            return db.get(Ticket, str(doc["ticket_id"]))
    for row in db.query(Ticket).filter(Ticket.user_id == user_id).order_by(desc(Ticket.created_at)).limit(100).all():
        snap = row.analysis_snapshot_json if isinstance(row.analysis_snapshot_json, dict) else {}
        collected = snap.get("collected_fields") if isinstance(snap.get("collected_fields"), dict) else {}
        if snap.get("submit_idempotency_key") == clean or collected.get("submit_idempotency_key") == clean:
            return row
    return None


def _adapt_work_order(
    wo: dict[str, Any],
    wo_model_map: dict[str, WorkOrder],
    wo_task_type_map: dict[str, str] | None = None,
) -> dict[str, Any]:
    sla = wo.get("sla") if isinstance(wo.get("sla"), dict) else {}
    waiting = wo.get("waiting_for") if isinstance(wo.get("waiting_for"), list) else []
    model = wo_model_map.get(str(wo.get("work_order_id") or ""))
    task_types = wo_task_type_map or {}
    blocked_by = [
        {
            "work_order_id": str(b.get("work_order_id") or ""),
            "department": str(b.get("department") or ""),
            "task_type": str(
                b.get("task_type")
                or task_types.get(str(b.get("work_order_id") or ""))
                or "TASK"
            ),
        }
        for b in waiting
        if isinstance(b, dict)
    ]
    return {
        **wo,
        "issue_code": wo.get("issue_code") or "",
        "sla_hours": sla.get("sla_hours", 0),
        "elapsed_hours": sla.get("elapsed_hours", 0),
        "remaining_hours": sla.get("remaining_hours", 0),
        "pct_elapsed": sla.get("pct_elapsed", 0),
        "due_at": sla.get("due_at"),
        "escalation_level": sla.get("escalation_level"),
        "idempotency_key": getattr(model, "idempotency_key", None) if model is not None else wo.get("idempotency_key"),
        "blocked_by": blocked_by,
    }


def _adapt_bundle(db: Session, ticket: Ticket, raw: dict[str, Any], *, actor_role: str = "") -> dict[str, Any]:
    """Enrich service orchestration bundle so it matches frontend `OrchestrationBundle` verbatim."""
    wo_rows = db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket.ticket_id).all()
    wo_model_map = {w.work_order_id: w for w in wo_rows}
    wo_task_type_map = {
        str(w.get("work_order_id") or ""): str(w.get("task_type") or "")
        for w in (raw.get("work_orders") or [])
        if isinstance(w, dict)
    }
    adapted_wos = [_adapt_work_order(w, wo_model_map, wo_task_type_map) for w in (raw.get("work_orders") or [])]

    lead_dept_id = raw.get("lead_department_id") or ticket.lead_department_id or ticket.department_id
    lead_dept_name: str | None = ticket.department
    if lead_dept_id:
        d = db.get(Department, lead_dept_id)
        if d is not None:
            lead_dept_name = d.department_name

    mandatory_active = [w for w in adapted_wos if w.get("is_mandatory", True) and w.get("status") != "CANCELLED"]
    review_required = any(
        w.get("status") == "PENDING_APPROVAL" or not bool(w.get("routing_approved", True))
        for w in mandatory_active
    )
    closure_blockers = [
        f"{w['work_order_id']} ({w['department']}: {w['status']})"
        for w in mandatory_active
        if w.get("status") != "VERIFIED"
    ]
    can_close = bool(
        ticket.status != "CLOSED"
        and raw.get("orchestration_status") != "CLOSED"
        and not closure_blockers
    )

    policy_block = raw.get("policy") if isinstance(raw.get("policy"), dict) else {}
    breached_count = 0
    at_risk_count = 0
    for w in adapted_wos:
        lvl = str(w.get("escalation_level") or "").upper()
        if lvl == "BREACHED":
            breached_count += 1
        elif lvl in {"L1_75", "L2_90"}:
            at_risk_count += 1

    history = [
        {
            "event_id": str(ev.get("event_id") or ""),
            "type": str(ev.get("event_type") or ""),
            "message": str(ev.get("reasoning") or ""),
            "actor_role": ev.get("actor_role"),
            "actor_id": ev.get("actor_id"),
            "at": str(ev.get("created_at") or ""),
        }
        for ev in (raw.get("timeline") or [])
        if isinstance(ev, dict)
    ]

    snap = ticket.analysis_snapshot_json if isinstance(ticket.analysis_snapshot_json, dict) else {}
    collected = snap.get("collected_fields") if isinstance(snap.get("collected_fields"), dict) else {}
    active_policy = get_active_orchestration_policy(db)
    effective_role = str(actor_role or raw.get("actor_role") or "").strip().lower()
    is_restricted_dept_view = bool(
        (raw.get("sensitive") or raw.get("restricted") or ticket.identity_hiding)
        and effective_role == Role.DEPARTMENT.value
    )
    visible_issues = (
        [
            i for i in (raw.get("issues") or [])
            if isinstance(i, dict) and str(i.get("category") or "") not in {_RESTRICTED_PLACEHOLDER, "[Restricted]", ""}
        ]
        if is_restricted_dept_view
        else [i for i in (raw.get("issues") or []) if isinstance(i, dict)]
    )
    issue_refs = [
        {"category": i.get("category"), "category_id": i.get("category_id")}
        for i in visible_issues
    ]
    combined_missing = (
        {"required_fields": [], "missing_fields": [], "questions": [], "provided_fields": {}}
        if is_restricted_dept_view and not issue_refs
        else combine_required_fields(
            issue_refs,
            active_policy.get("rules") or [],
            existing_fields=collected,
            field_definitions=active_policy.get("field_definitions") or [],
            text=(
                str(ticket.location or "")
                if is_restricted_dept_view
                else f"{ticket.description_scrubbed or ''} {ticket.location or ''}".strip()
            ),
        )
    )
    distinct_depts = {str(w.get("department_id") or "") for w in adapted_wos if w.get("department_id")}

    return {
        **raw,
        "lead_department_id": lead_dept_id,
        "lead_department": lead_dept_name,
        "is_sensitive": bool(raw.get("sensitive") or raw.get("restricted")),
        "review_required": review_required,
        "departments_count": len(distinct_depts),
        "work_orders_count": len(adapted_wos),
        "work_orders": adapted_wos,
        "history": history,
        "sla_summary": {
            "thresholds": list(policy_block.get("escalation_thresholds") or [75, 90, 100]),
            "pause_sla_when_blocked": bool(policy_block.get("pause_sla_when_blocked", False)),
            "breached_count": breached_count,
            "at_risk_count": at_risk_count,
        },
        "missing_information": {
            "required_fields": list(combined_missing.get("required_fields") or []),
            "missing_fields": list(combined_missing.get("missing_fields") or []),
            "questions": list(combined_missing.get("questions") or []),
        },
        "can_close": can_close,
        "closure_blockers": closure_blockers,
    }


def _policy_diff_response(raw: dict[str, Any], *, applied: bool = False) -> dict[str, Any]:
    affected_wo_count = int(raw.get("affected_work_orders") or 0)
    unchanged_wo_count = int(raw.get("unchanged_work_orders") or 0)
    changes = list(raw.get("changes") or [])
    affected_rows: list[dict[str, Any]] = []
    for ch in changes:
        if not isinstance(ch, dict):
            continue
        if "work_order_id" in ch:
            parts: list[str] = []
            if isinstance(ch.get("department"), dict):
                parts.append(f"dept {ch['department'].get('from')} -> {ch['department'].get('to')}")
            if isinstance(ch.get("sla_hours"), dict):
                parts.append(f"SLA {ch['sla_hours'].get('from')}h -> {ch['sla_hours'].get('to')}h")
            if isinstance(ch.get("status"), dict):
                parts.append(f"status {ch['status'].get('from')} -> {ch['status'].get('to')}")
            affected_rows.append({
                "work_order_id": ch.get("work_order_id"),
                "ticket_id": ch.get("ticket_id"),
                "department": (ch.get("department") or {}).get("to") if isinstance(ch.get("department"), dict) else None,
                "task_type": ch.get("category"),
                "change": "; ".join(parts) or "updated",
                **ch,
            })
        elif isinstance(ch.get("dependency_added"), dict):
            dep = ch["dependency_added"]
            affected_rows.append({
                "ticket_id": ch.get("ticket_id"),
                "work_order_id": dep.get("successor_id"),
                "change": f"dependency {dep.get('predecessor_id')} -> {dep.get('successor_id')}",
                **ch,
            })

    summary = (
        f"{affected_wo_count} work order(s) updated, {unchanged_wo_count} unchanged."
        if applied
        else f"{affected_wo_count} work order(s) would be updated, {unchanged_wo_count} unchanged."
    )
    out = {
        **raw,
        "version": raw.get("policy_version") or raw.get("next_version"),
        "affected_work_orders_count": affected_wo_count,
        "unchanged_work_orders_count": unchanged_wo_count,
        "affected_count": affected_wo_count,
        "unchanged_count": unchanged_wo_count,
        "affected_work_orders": affected_rows,
        "summary": summary,
    }
    if applied:
        out["migrated_count"] = affected_wo_count
        out["message"] = f"Policy {out.get('policy_version') or out.get('version')} applied: {summary}"
    return out


# ---------------------------------------------------------------------------
# 1. Analysis & Submission
# ---------------------------------------------------------------------------


@router.post("/grievances/analyze")
def analyze_grievance(
    body: AnalyzeRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Analyze text for multi-department issues and preview policy requirements (read-only)."""
    extraction = extract_multi_issues(
        db,
        text=body.text,
        source=body.source,
        user_id=user.user_id,
        authenticated_role=user.role,
        existing_fields=body.existing_fields,
        use_llm=body.use_llm,
        lang=body.lang,
    )
    policy = get_active_orchestration_policy(db)
    rules = [r for r in (policy.get("rules") or []) if isinstance(r, dict)]
    issues = [i for i in (extraction.get("issues") or []) if isinstance(i, dict)]

    # Enrich copies with resolved department metadata strictly from live CategoryMaster/Department rows
    cat_by_id = {c.category_id: c for c in db.query(CategoryMaster).all()}
    dept_by_id = {d.department_id: d for d in db.query(Department).all()}
    issues_for_policy: list[dict[str, Any]] = []
    departments: list[dict[str, Any]] = []
    seen_depts: set[tuple[str, str]] = set()
    extracted_cats: set[str] = set()

    for iss in issues:
        cid = str(iss.get("category_id") or "")
        cat_code = str(iss.get("category") or "").upper()
        extracted_cats.add(cat_code)
        cat_row = cat_by_id.get(cid)
        matched_rule = next(
            (
                r for r in rules
                if (cid and str(r.get("category_id") or "").upper() == cid.upper())
                or (cat_code and str(r.get("category") or "").upper() == cat_code)
            ),
            None,
        )
        dept_id = str((matched_rule or {}).get("department_id") or (cat_row.responsible_department_id if cat_row else "") or "")
        dept_obj = dept_by_id.get(dept_id)
        dept_name = str(
            (dept_obj.department_name if dept_obj else None)
            or (matched_rule or {}).get("department")
            or (cat_row.responsible_department if cat_row else "")
        )
        issues_for_policy.append({**iss, "department_id": dept_id})
        if (dept_id, cat_code) not in seen_depts:
            seen_depts.add((dept_id, cat_code))
            departments.append({
                "department_id": dept_id,
                "department_name": dept_name,
                "category": cat_code,
                "category_id": cid,
                "task_type": (matched_rule or {}).get("task_type"),
                "sla_hours": (matched_rule or {}).get("sla_hours"),
                "is_sensitive": bool(iss.get("is_sensitive")),
            })

    combined = combine_required_fields(
        issues_for_policy,
        rules,
        existing_fields=body.existing_fields,
        text=body.text,
        field_definitions=policy.get("field_definitions") or [],
    )
    matching_deps = [
        d for d in (policy.get("dependency_rules") or [])
        if isinstance(d, dict)
        and str(d.get("from") or d.get("predecessor") or "").upper() in extracted_cats
        and str(d.get("to") or d.get("successor") or "").upper() in extracted_cats
    ]
    return {
        **extraction,
        "policy_preview": {
            "policy_version": str(policy.get("policy_version") or "V1"),
            "required_fields": combined["required_fields"],
            "missing_fields": combined["missing_fields"],
            "questions": combined["questions"],
            "departments": departments,
            "dependencies": matching_deps,
        },
    }


@router.post("/grievances/submit", status_code=status.HTTP_201_CREATED)
def submit_orchestrated_grievance(
    body: SubmitOrchestratedRequest,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Create or idempotently replay a single- or multi-department orchestrated grievance."""
    idem_key = (body.idempotency_key or "").strip() or None
    if body.ticket_id:
        existing_t = _get_ticket_or_404(db, body.ticket_id)
        _enforce_ticket_read_access(db, existing_t, user)
    elif idem_key:
        replayed = _find_ticket_by_idempotency_key(db, user.user_id, idem_key)
        if replayed is not None:
            response.status_code = status.HTTP_200_OK
            raw = get_orchestration_bundle(db, replayed, actor_role=user.role, actor_dept_id=user.department_id)
            adapted = _adapt_bundle(db, replayed, raw, actor_role=user.role)
            adapted["created"] = False
            adapted["idempotent_replay"] = True
            return adapted

    fields = dict(body.existing_fields or {})
    if idem_key:
        fields["submit_idempotency_key"] = idem_key

    try:
        raw = create_or_get_orchestrated_grievance(
            db,
            user=user,
            text=body.text,
            ticket_id=body.ticket_id,
            location=body.location,
            area=body.area,
            district=body.district,
            landmark=body.landmark,
            existing_fields=fields,
            source=body.source,
            lang=body.lang,
            use_llm=body.use_llm,
        )
    except OrchestrationError as exc:
        _raise_http(exc)

    ticket = db.get(Ticket, raw["ticket_id"])
    if ticket is not None and idem_key:
        snap = dict(ticket.analysis_snapshot_json or {})
        if snap.get("submit_idempotency_key") != idem_key:
            snap["submit_idempotency_key"] = idem_key
            ticket.analysis_snapshot_json = snap
            db.commit()

    is_created = bool(raw.get("created"))
    response.status_code = status.HTTP_201_CREATED if is_created else status.HTTP_200_OK
    adapted = _adapt_bundle(db, ticket, raw, actor_role=user.role) if ticket is not None else raw
    adapted["created"] = is_created
    adapted["idempotent_replay"] = bool(raw.get("idempotent_replay"))
    if "extraction" in raw:
        adapted["extraction"] = raw["extraction"]
    return adapted


# ---------------------------------------------------------------------------
# 2. Orchestration Inspection
# ---------------------------------------------------------------------------


@router.get("/grievances/{ticket_id}/orchestration")
def get_grievance_orchestration(
    ticket_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return full orchestration state for a grievance matching the Command Centre schema."""
    ticket = _get_ticket_or_404(db, ticket_id)
    _enforce_ticket_read_access(db, ticket, user)
    raw = get_orchestration_bundle(db, ticket, actor_role=user.role, actor_dept_id=user.department_id)
    return _adapt_bundle(db, ticket, raw, actor_role=user.role)


@router.get("/grievances/{ticket_id}/work-orders")
def get_grievance_work_orders(
    ticket_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return progress and departmental work orders for a grievance."""
    ticket = _get_ticket_or_404(db, ticket_id)
    _enforce_ticket_read_access(db, ticket, user)
    raw = get_orchestration_bundle(db, ticket, actor_role=user.role, actor_dept_id=user.department_id)
    adapted = _adapt_bundle(db, ticket, raw, actor_role=user.role)
    return {
        "ticket_id": adapted["ticket_id"],
        "orchestration_status": adapted["orchestration_status"],
        "progress_pct": adapted["progress_pct"],
        "work_orders": adapted["work_orders"],
    }


class MissingAnswersRequest(BaseModel):
    answers: dict[str, str | int | float | bool] = Field(max_length=20)


@router.get("/grievances/{ticket_id}/missing-information")
def get_missing_information(
    ticket_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ticket = _get_ticket_or_404(db, ticket_id)
    _enforce_ticket_read_access(db, ticket, user)
    if _is_sensitive_ticket(ticket) and str(user.role or "").strip().lower() == Role.DEPARTMENT.value:
        return {"ticket_id": ticket_id, "fields": []}
    return {"ticket_id": ticket_id, "fields": pending_fields(db, ticket)}


@router.post("/grievances/{ticket_id}/missing-information")
def answer_missing_information(
    ticket_id: str,
    body: MissingAnswersRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Only the citizen who raised the grievance can answer for it."""
    ticket = _get_ticket_or_404(db, ticket_id)
    if ticket.user_id != user.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the person who raised this grievance can answer.")
    try:
        remaining = submit_answers(db, ticket, body.answers, actor=user)
    except MissingInformationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return {"ticket_id": ticket_id, "fields": remaining}


@router.get("/grievances/{ticket_id}/dependencies")
def get_grievance_dependencies(
    ticket_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return DAG dependencies and graph nodes/edges for a grievance."""
    ticket = _get_ticket_or_404(db, ticket_id)
    _enforce_ticket_read_access(db, ticket, user)
    raw = get_orchestration_bundle(db, ticket, actor_role=user.role, actor_dept_id=user.department_id)
    adapted = _adapt_bundle(db, ticket, raw, actor_role=user.role)
    nodes = [
        {
            "id": w["work_order_id"],
            "work_order_id": w["work_order_id"],
            "department_id": w["department_id"],
            "department": w["department"],
            "task_type": w["task_type"],
            "status": w["status"],
            "issue_code": w["issue_code"],
        }
        for w in adapted["work_orders"]
    ]
    edges = [
        {
            "id": d["dependency_id"],
            "dependency_id": d["dependency_id"],
            "source": d["predecessor_id"],
            "target": d["successor_id"],
            "predecessor_id": d["predecessor_id"],
            "successor_id": d["successor_id"],
            "dependency_type": d["dependency_type"],
            "release_condition": d["release_condition"],
            "is_mandatory": d["is_mandatory"],
        }
        for d in adapted["dependencies"]
    ]
    return {
        "ticket_id": adapted["ticket_id"],
        "dependencies": adapted["dependencies"],
        "graph": {"nodes": nodes, "edges": edges},
        "execution_model": adapted["execution_model"],
    }


# ---------------------------------------------------------------------------
# 3. Parent Grievance Orchestration Actions
# ---------------------------------------------------------------------------


@router.post("/grievances/{ticket_id}/approve-routing")
def approve_grievance_routing(
    ticket_id: str,
    body: ApproveRoutingRequest,
    user: User = Depends(require_supervisor_or_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Approve human-gated routing and release work orders into the DAG."""
    ticket = _get_ticket_or_404(db, ticket_id)
    try:
        raw = approve_routing(db, ticket, user, note=body.note)
    except OrchestrationError as exc:
        _raise_http(exc)
    db.refresh(ticket)
    return _adapt_bundle(db, ticket, raw, actor_role=user.role)


@router.post("/grievances/{ticket_id}/issues", status_code=status.HTTP_201_CREATED)
def add_grievance_issue_endpoint(
    ticket_id: str,
    body: AddIssueRequest,
    user: User = Depends(require_supervisor_or_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Add an additional normalized issue and work order to an open grievance."""
    ticket = _get_ticket_or_404(db, ticket_id)
    payload = {
        "category": body.category,
        "description": body.description,
        "source_text": body.source_text or body.description,
        "task_type": body.task_type,
        "is_sensitive": body.is_sensitive,
        "depends_on": list(body.depends_on_work_order_ids or []),
        "sla_hours": body.sla_hours,
        "is_mandatory": body.is_mandatory,
    }
    try:
        raw = add_issue_to_grievance(db, ticket, payload, user)
    except OrchestrationError as exc:
        _raise_http(exc)
    db.refresh(ticket)
    return _adapt_bundle(db, ticket, raw, actor_role=user.role)


@router.post("/grievances/{ticket_id}/simulate")
def simulate_grievance_orchestration(
    ticket_id: str,
    body: SimulateRequest,
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Run a read-only what-if simulation of DAG unlocks and progress."""
    ticket = _get_ticket_or_404(db, ticket_id)
    _enforce_ticket_read_access(db, ticket, user)
    sim = simulate_orchestration(db, ticket, body.completed_work_order_ids)
    role = str(user.role or "").strip().lower()
    mask_siblings = role == Role.DEPARTMENT.value and _is_sensitive_ticket(ticket)
    tasks = []
    for t in sim.get("tasks") or []:
        waiting_details = list(t.get("waiting_for") or [])
        masked = mask_siblings and t.get("department_id") != user.department_id
        tasks.append({
            **t,
            "task_type": "RESTRICTED" if masked else t.get("task_type"),
            "title": (
                f"{t.get('department', '')} — RESTRICTED".strip(" —")
                if masked
                else f"{t.get('department', '')} — {str(t.get('task_type') or '').replace('_', ' ').title()}".strip(" —")
            ),
            "waiting_for": [
                f"{w.get('work_order_id')} ({w.get('department')})" if isinstance(w, dict) else str(w)
                for w in waiting_details
            ],
            "waiting_for_details": waiting_details,
        })
    return {**sim, "tasks": tasks}


@router.post("/grievances/{ticket_id}/close")
def close_grievance_endpoint(
    ticket_id: str,
    body: CloseGrievanceRequest,
    user: User = Depends(require_supervisor_or_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Close parent grievance when all mandatory work orders are VERIFIED or waived."""
    ticket = _get_ticket_or_404(db, ticket_id)
    try:
        raw = close_parent_grievance(
            db,
            ticket,
            actor=user,
            resolution_text=body.resolution_text,
            note=body.note,
            waive_work_order_ids=body.waive_work_order_ids,
            waive_reason=body.waive_reason,
        )
    except OrchestrationError as exc:
        _raise_http(exc)
    db.refresh(ticket)
    return _adapt_bundle(db, ticket, raw, actor_role=user.role)


# ---------------------------------------------------------------------------
# 4. Work Order Lifecycle (hyphenated /api/work-orders/*, distinct from legacy /api/workorders/*)
# ---------------------------------------------------------------------------


@router.patch("/work-orders/{work_order_id}/assign")
def assign_work_order_endpoint(
    work_order_id: str,
    body: AssignWorkOrderRequest,
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Assign a work order to a validated officer or department."""
    wo, ticket = _get_wo_and_ticket_or_404(db, work_order_id)
    if _is_sensitive_ticket(ticket) and user.role not in SENSITIVE_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Restricted sensitive case: Sensitive Cell, Supervisor, or Admin access required.",
        )
    try:
        raw = assign_work_order(
            db,
            wo,
            actor=user,
            assignee_id=body.assignee_id,
            department_id=body.department_id,
            note=body.note,
        )
    except OrchestrationError as exc:
        _raise_http(exc)
    db.refresh(ticket)
    return _adapt_bundle(db, ticket, raw, actor_role=user.role)


@router.patch("/work-orders/{work_order_id}/status")
def update_work_order_status_endpoint(
    work_order_id: str,
    body: UpdateWorkOrderStatusRequest,
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Transition work order status, mapping WAIVED cleanly to CANCELLED with supervisor guard."""
    wo, ticket = _get_wo_and_ticket_or_404(db, work_order_id)
    _enforce_wo_department_and_sensitivity(wo, ticket, user)

    target_status = body.status.strip().upper()
    waive_reason = body.waive_reason
    if target_status == "WAIVED":
        if user.role not in {Role.SUPERVISOR.value, Role.ADMIN.value}:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only supervisors or admins can waive a work order.",
            )
        reason_text = (waive_reason or body.note or "").strip()
        if len(reason_text) < 5:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Waiving a work order requires waive_reason of at least 5 characters.",
            )
        target_status = "CANCELLED"
        waive_reason = reason_text

    try:
        raw = transition_work_order_status(
            db,
            wo,
            status=target_status,
            actor=user,
            note=body.note,
            waive_reason=waive_reason,
        )
    except OrchestrationError as exc:
        _raise_http(exc)
    db.refresh(ticket)
    return _adapt_bundle(db, ticket, raw, actor_role=user.role)


@router.post("/work-orders/{work_order_id}/evidence", status_code=status.HTTP_201_CREATED)
def upload_work_order_evidence_endpoint(
    work_order_id: str,
    body: UploadEvidenceRequest,
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Attach evidence metadata to a work order (strictly own department for dept officers)."""
    wo, ticket = _get_wo_and_ticket_or_404(db, work_order_id)
    _enforce_wo_department_and_sensitivity(wo, ticket, user)
    try:
        res = upload_work_order_evidence(
            db,
            wo,
            evidence_type=body.evidence_type,
            file_url=body.file_url,
            notes=body.notes,
            actor=user,
        )
    except OrchestrationError as exc:
        _raise_http(exc)
    db.refresh(ticket)
    return {
        "evidence": res["evidence"],
        "orchestration": _adapt_bundle(db, ticket, res["orchestration"], actor_role=user.role),
    }


@router.post("/work-orders/{work_order_id}/verify")
def verify_work_order_endpoint(
    work_order_id: str,
    body: VerifyWorkOrderRequest,
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Verify or reject a work order (and optional evidence), unlocking DAG dependents on VERIFIED."""
    wo, ticket = _get_wo_and_ticket_or_404(db, work_order_id)
    _enforce_wo_department_and_sensitivity(wo, ticket, user)
    try:
        raw = verify_work_order(
            db,
            wo,
            actor=user,
            decision=body.decision,
            evidence_id=body.evidence_id,
            notes=body.notes,
        )
    except OrchestrationError as exc:
        _raise_http(exc)
    db.refresh(ticket)
    return _adapt_bundle(db, ticket, raw, actor_role=user.role)


@router.post("/work-orders/{work_order_id}/reopen")
def reopen_work_order_endpoint(
    work_order_id: str,
    body: ReopenWorkOrderRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Selectively reopen a single work order (authorized staff or owning citizen)."""
    wo, ticket = _get_wo_and_ticket_or_404(db, work_order_id)
    role = str(user.role or "").strip().lower()
    is_owner = role == Role.CITIZEN.value and ticket.user_id == user.user_id
    if not is_owner:
        if role not in {Role.ADMIN.value, Role.SUPERVISOR.value, Role.OFFICER.value, Role.SENSITIVE_CELL.value}:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to reopen this work order.",
            )
        if _is_sensitive_ticket(ticket) and role not in SENSITIVE_ROLES:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Restricted sensitive case: Sensitive Cell, Supervisor, or Admin access required.",
            )
    try:
        raw = reopen_work_order(db, wo, actor=user, reason=body.reason)
    except OrchestrationError as exc:
        _raise_http(exc)
    db.refresh(ticket)
    return _adapt_bundle(db, ticket, raw, actor_role=user.role)


# ---------------------------------------------------------------------------
# 5. Orchestration Policy Management
# ---------------------------------------------------------------------------


@router.get("/policies/orchestration")
def get_orchestration_policy_endpoint(
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return the active merged orchestration policy and latest version metadata."""
    del user
    policy = get_active_orchestration_policy(db)
    cfg = db.query(PolicyConfig).order_by(desc(PolicyConfig.version)).first()
    version = str(policy.get("policy_version") or "V1")
    return {
        "policy_version": version,
        "version": version,
        "active": True,
        "updated_at": cfg.created_at.isoformat() if (cfg and cfg.created_at) else None,
        "updated_by": cfg.updated_by if cfg else None,
        "policy": policy,
    }


@router.get("/policies/history")
def orchestration_policy_history_endpoint(
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    del user
    return orchestration_policy_history(db)


class PolicyRollbackRequest(BaseModel):
    note: str = Field(default="", max_length=1000)


@router.post("/policies/rollback")
def rollback_orchestration_policy_endpoint(
    body: PolicyRollbackRequest,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        raw = rollback_orchestration_policy(db, actor=user, note=body.note)
    except OrchestrationError as exc:
        _raise_http(exc)
    return _policy_diff_response(raw, applied=True)


@router.post("/policies/preview")
def preview_orchestration_policy_endpoint(
    body: PolicyPayloadRequest,
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Validate and dry-run impact of a candidate orchestration policy without mutating DB."""
    del user
    raw = preview_policy_impact(db, body.policy)
    return _policy_diff_response(raw, applied=False)


@router.post("/policies/apply")
def apply_orchestration_policy_endpoint(
    body: PolicyApplyRequest,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Persist a new orchestration policy version and migrate only affected open work orders."""
    try:
        raw = apply_orchestration_policy(db, body.policy, actor=user, note=body.note)
    except OrchestrationError as exc:
        _raise_http(exc)
    return _policy_diff_response(raw, applied=True)
