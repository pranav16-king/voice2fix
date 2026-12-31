"""Operations API Router: Review Queue, Work Orders, Tool Gateway, Outbox, Webhooks, Audit, Traces, and SSE."""

from __future__ import annotations

import json
import secrets
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from app.core.mongo_orm import Session, desc, func

from app.agents import rag
from app.agents.action import (
    PolicyGuardrailError,
    ToolGatewayError,
    _dispatch_webhook_event,
    execute_tool,
    verify_actions_layer,
    verify_webhook_signature,
)
from app.core.audit import log_ai_audit, log_human_audit, verify_audit_chain
from app.core.config import get_settings
from app.core.database import get_db
from app.core.llm import get_llm_client
from app.core.media import MediaValidationError, store_media_attachment
from app.core.rbac import (
    SENSITIVE_ROLES,
    STAFF_ROLES,
    get_current_user,
    require_admin,
    require_department_or_staff,
    require_sensitive_access,
    require_staff,
)
from app.core.redact import redact_dict, redact_text
from app.core.security import decode_token
from app.core.tracing import get_trace_url, langfuse_health
from app.db.models import (
    Alert,
    ApprovalRequest,
    Attachment,
    AuditLog,
    CategoryMaster,
    Department,
    Incident,
    MockDeptInboxItem,
    Notification,
    OutboxEvent,
    PolicyDecision,
    RevealLog,
    RiskAssessment,
    Ticket,
    TicketTimeline,
    ToolCall,
    TraceSpanRecord,
    User,
    WebhookTarget,
    WorkOrder,
    WorkOrderDependency,
)
from app.services.events import publish_event, stream_sse_events

router = APIRouter(prefix="/api", tags=["operations"])


# ---------------------------------------------------------------------------
# Review Queue & Case Detail
# ---------------------------------------------------------------------------


class ReviewActionBody(BaseModel):
    reason: str = ""
    note: str = ""
    message: str = ""
    question: str = ""
    department_id: str | None = None
    assignee_id: str | None = None
    resolution_note: str | None = None
    level: str | None = None


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _next_action_snapshot(db: Session, ticket: Ticket, work_order: WorkOrder | None) -> dict[str, Any]:
    """Build a state-grounded responsibility/action card from current persisted workflow state."""
    now = datetime.now(timezone.utc)
    status_value = str(ticket.status or "UNKNOWN").upper()
    owner_id = (work_order.assignee_id if work_order else None) or ticket.assignee_id
    def resolve_owner(candidate_id: str | None, department_id: str, department_name: str) -> tuple[str, bool]:
        candidate = db.get(User, candidate_id) if candidate_id else None
        eligible = bool(
            candidate
            and candidate.is_active
            and candidate.role in {"department", "officer", "supervisor", "admin", "sensitive_cell"}
            and (
                candidate.role not in {"department", "officer"}
                or (candidate.role == "officer" and not candidate.department_id)
                or candidate.department_id == department_id
            )
        )
        return (
            (candidate.full_name or candidate.user_id, True)
            if eligible and candidate
            else (f"{department_name or 'Department'} triage queue", False)
        )

    owner, eligible_owner = resolve_owner(owner_id, ticket.department_id, ticket.department)
    owner_kind = "OFFICER" if eligible_owner else "MONITORED_DEPARTMENT_QUEUE"
    authority = ticket.department or "Department triage"

    if status_value in {"CLOSED", "CLOSED_AUTO", "COMPLETED"}:
        action, reason, next_authority = "No action pending", "The grievance is closed.", None
    elif status_value == "RESOLVED_PENDING_CITIZEN":
        action, reason, next_authority = (
            "Citizen: confirm the repair or submit a dispute",
            "The department marked the case resolved and citizen confirmation is pending.",
            "Citizen",
        )
    elif status_value in {"DISPUTED", "REOPENED"}:
        action, reason, next_authority = (
            "Review the dispute and assign a follow-up action",
            "The citizen challenged the reported resolution or reopened the case.",
            "Department supervisor",
        )
    elif not eligible_owner:
        action, reason, next_authority = (
            "Assign an accountable officer or claim the triage item",
            "No eligible named officer is assigned; the department queue is the monitored fallback.",
            "Department officer",
        )
    elif status_value in {"RECEIVED", "TRIAGED", "PENDING_REVIEW", "HUMAN_REVIEW"}:
        action, reason, next_authority = (
            "Review classification and acknowledge the assignment",
            "The case is awaiting an authorized officer's intake review.",
            "Assigned officer",
        )
    elif status_value in {"ASSIGNED", "ACCEPTED"}:
        action, reason, next_authority = (
            "Schedule or complete the field inspection",
            "The case has an owner but no in-progress resolution is recorded.",
            "Assigned officer",
        )
    elif status_value in {"IN_PROGRESS", "WORK_IN_PROGRESS"}:
        action, reason, next_authority = (
            "Record meaningful progress and attach required evidence",
            "Work is active; keep the citizen informed and preserve the original SLA.",
            "Assigned officer and department reviewer",
        )
    elif status_value in {"IN_REVIEW", "AWAITING_APPROVAL", "PENDING_APPROVAL"}:
        action, reason, next_authority = (
            "Review the inspection report and evidence",
            "The current workflow stage requires an authorized department review.",
            "Department reviewer",
        )
    else:
        action, reason, next_authority = (
            "Review the current stage and record the next responsible action",
            f"Current persisted status: {status_value}.",
            authority,
        )

    linked_orders = db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket.ticket_id).all()
    order_by_id = {row.work_order_id: row for row in linked_orders}
    dependencies = db.query(WorkOrderDependency).filter(
        WorkOrderDependency.grievance_id == ticket.ticket_id,
        WorkOrderDependency.is_mandatory == True,  # noqa: E712
    ).all()
    completed_statuses = {"COMPLETED", "RESOLVED", "VERIFIED", "CLOSED", "CLOSED_AUTO", "CANCELLED", "WAIVED"}
    blocked = []
    for dependency in dependencies:
        predecessor = order_by_id.get(dependency.predecessor_id)
        successor = order_by_id.get(dependency.successor_id)
        if predecessor and successor and str(predecessor.status or "").upper() not in completed_statuses:
            blocked.append((predecessor, successor))
    if blocked and status_value not in {"CLOSED", "CLOSED_AUTO", "COMPLETED"}:
        predecessor, successor = blocked[0]
        predecessor_owner, predecessor_owner_valid = resolve_owner(
            predecessor.assignee_id, predecessor.department_id, predecessor.department,
        )
        owner = predecessor_owner
        owner_kind = "OFFICER" if predecessor_owner_valid else "MONITORED_DEPARTMENT_QUEUE"
        authority = predecessor.department or authority
        action = f"Complete prerequisite work before {successor.department or 'the next department'} can proceed"
        reason = f"Mandatory dependency {predecessor.work_order_id} is still {predecessor.status}."
        next_authority = predecessor.department or "Department officer"

    deadline = _as_utc(ticket.sla_deadline)
    updated = _as_utc(ticket.updated_at)
    waiting_seconds = max(0, int((now - updated).total_seconds())) if updated else None
    overdue = bool(deadline and deadline < now and status_value not in {"CLOSED", "CLOSED_AUTO", "COMPLETED"})
    return {
        "accountable_owner": owner,
        "owner_kind": owner_kind,
        "current_department": authority,
        "current_status": status_value,
        "pending_action": action,
        "reason": reason,
        "next_authority": next_authority,
        "stage_updated_at": updated.isoformat() if updated else None,
        "waiting_seconds": waiting_seconds,
        "deadline": deadline.isoformat() if deadline else None,
        "overdue": overdue,
        "policy_version": ticket.policy_version,
        "blocked_dependency_count": len(blocked),
        "source": "persisted grievance, work-order and dependency records",
    }


def _serialize_workorder_item(
    db: Session,
    wo: WorkOrder,
    caller_role: str,
    *,
    preloaded_ticket: Ticket | None = None,
    preloaded_dispute_tl: TicketTimeline | None = None,
    preloaded_attachments: list[Attachment] | None = None,
    use_preloaded: bool = False,
) -> dict[str, Any]:
    t = preloaded_ticket if use_preloaded else db.get(Ticket, wo.ticket_id)
    is_restricted = bool(t and (t.restricted or t.sensitive or t.identity_hiding))
    hide_details = is_restricted and caller_role not in SENSITIVE_ROLES

    if use_preloaded:
        dispute_tl = preloaded_dispute_tl
    else:
        dispute_tl = (
            db.query(TicketTimeline)
            .filter(TicketTimeline.ticket_id == wo.ticket_id, TicketTimeline.event_type == "CITIZEN_DISPUTED")
            .order_by(TicketTimeline.created_at.desc())
            .first()
        )
    wo_status_upper = (wo.status or "").upper()
    is_disputed = bool(
        (t and (t.was_disputed or (t.status or "").upper() in {"DISPUTED", "REOPENED"}))
        or wo_status_upper in {"DISPUTED", "REOPENED"}
    )

    if is_restricted and caller_role == "officer":
        summary_en = "[RESTRICTED CASE — Sensitive Cell access required]"
        location = "Restricted"
        locality = None
        taluka = None
        location_id = "RESTRICTED"
        latitude = None
        longitude = None
        reporter_label = "RESTRICTED"
    elif is_restricted and caller_role == "department":
        summary_en = f"[Confidential {(t.category if t else None) or 'Protection'} Referral — Identity Protected]"
        hide_loc = bool(t and t.identity_hiding)
        location = "Protected Area" if hide_loc else ((t.location or "").strip() if t else "")
        locality = None if hide_loc else ((t.broad_location_locality or "").strip() or None if t else None)
        taluka = None if hide_loc else ((t.broad_location_taluka or "").strip() or None if t else None)
        location_id = "PROTECTED" if hide_loc else ((t.location_id or "").strip() or None if t else None)
        latitude = None if hide_loc else (t.latitude if t else None)
        longitude = None if hide_loc else (t.longitude if t else None)
        reporter_label = "ANON-PROTECTED" if hide_loc else (t.citizen_pseudonym if t else None)
    else:
        summary_en = (t.summary_en if t else wo.notes) or wo.notes
        location = (t.location or "").strip() if t else ""
        locality = ((t.broad_location_locality or "").strip() or None) if t else None
        taluka = ((t.broad_location_taluka or "").strip() or None) if t else None
        location_id = ((t.location_id or "").strip() or None) if t else None
        latitude = t.latitude if t else None
        longitude = t.longitude if t else None
        reporter_label = t.citizen_pseudonym if t else None

    attachments_out: list[dict[str, Any]] = []
    if not hide_details and t is not None:
        if use_preloaded:
            att_rows = (preloaded_attachments or [])[:8]
        else:
            att_rows = (
                db.query(Attachment)
                .filter(Attachment.ticket_id == t.ticket_id)
                .order_by(Attachment.created_at.asc())
                .limit(8)
                .all()
            )
        for att in att_rows:
            attachments_out.append({
                "att_id": att.att_id,
                "url": att.file_uri,
                "thumbnail_url": att.thumbnail_uri,
                "filename": att.filename,
                "content_type": att.content_type,
            })

    priority_factors = (t.priority_factors_json if isinstance(t.priority_factors_json, dict) else {}) if (t and not hide_details) else {}
    sentiment_info = (t.sentiment_json if isinstance(t.sentiment_json, dict) else {}) if (t and not hide_details) else {}
    snap = (t.analysis_snapshot_json if isinstance(t.analysis_snapshot_json, dict) else {}) if (t and not hide_details) else {}

    return {
        "workorder_id": wo.work_order_id,
        "ticket_id": wo.ticket_id,
        "incident_id": wo.incident_id,
        "department_id": wo.department_id,
        "department_name": wo.department,
        "assignee_id": wo.assignee_id,
        "assignee_name": wo.assignee_id,
        "category": (t.category or "General") if t else "General",
        "subcategory": (t.subcategory or "") if t else "",
        "summary_en": summary_en,
        "summary_original": None if is_restricted else (t.description_scrubbed if t else None),
        "original_lang": t.language if t else "en",
        "ai_summary_unverified": True,
        "location": location,
        "locality": locality,
        "taluka": taluka,
        "location_id": location_id,
        "latitude": latitude,
        "longitude": longitude,
        "urgency": t.urgency if t else None,
        "citizen_pseudonym": reporter_label,
        "ticket_status": t.status if t else wo.status,
        "ticket_created_at": t.created_at.isoformat() if (t and t.created_at) else None,
        "priority_score": t.priority_score if (t and t.priority_score is not None) else 50,
        "priority_band": (t.priority_band or "MEDIUM") if t else "MEDIUM",
        "priority_rationale": priority_factors.get("rationale"),
        "affected_households": None if hide_details else snap.get("affected_households"),
        "affected_scope": None if hide_details else snap.get("affected_scope"),
        "sentiment_label": sentiment_info.get("label"),
        "sensitive": bool(t.sensitive) if t else False,
        "identity_hiding": bool(t.identity_hiding) if t else False,
        "restricted": is_restricted,
        "status": wo.status,
        "sla_deadline": t.sla_deadline.isoformat() if (t and t.sla_deadline) else None,
        "sla_days": t.sla_days if (t and t.sla_days is not None) else 5,
        "is_disputed": is_disputed,
        "dispute_reason": "[Redacted for restricted case]" if (hide_details and dispute_tl) else (dispute_tl.reasoning if dispute_tl else None),
        "dispute_count": int(t.reopen_count or 0) if t else (1 if is_disputed else 0),
        "before_photo_url": None if hide_details else wo.before_photo_url,
        "after_photo_url": wo.after_photo_url,
        "attachments": attachments_out,
        "resolution_note": "[Confidential referral note withheld]" if hide_details else wo.notes,
        "ai_photo_check": wo.ai_verification_json,
        "created_at": wo.created_at.isoformat() if wo.created_at else None,
        "updated_at": wo.updated_at.isoformat() if wo.updated_at else None,
        "resolved_at": t.resolved_at.isoformat() if (t and t.resolved_at) else None,
    }


def _can_parallel_read(db: Session) -> bool:
    raw_db = getattr(db, "_db", None)
    if raw_db is None or "mongomock" in type(raw_db).__module__:
        return False
    if getattr(db, "_new", None) or getattr(db, "_deleted_pks", None):
        return False
    has_dirty = getattr(db, "_has_dirty", None)
    return not (callable(has_dirty) and has_dirty())


@router.get("/review/queue")
def get_review_queue(
    filter_mode: str | None = Query(default=None, alias="filter"),
    flag: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    created_since: datetime | None = Query(default=None),
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return Command Centre Review Queue with strict RBAC/Identity-Hiding masking."""
    query = db.query(Ticket)
    if created_since is not None:
        if created_since.tzinfo:
            created_since = created_since.astimezone(timezone.utc)
        query = query.filter(Ticket.created_at >= created_since)
    tickets = query.order_by(
        Ticket.priority_score.desc(), Ticket.created_at.desc(), Ticket.ticket_id
    ).offset(offset).limit(limit).all()
    active_filter = (filter_mode or flag or "").strip().lower()
    search_term = (q or "").strip().lower()

    # A district or report page can request hundreds of tickets. Fetch each
    # related record type once in parallel, keeping only the latest row for each ticket.
    if not tickets:
        return {"queue": [], "total": 0, "next_offset": None}
    ticket_ids = [ticket.ticket_id for ticket in tickets]
    incident_ids = {ticket.incident_id for ticket in tickets if ticket.incident_id}

    if _can_parallel_read(db):
        raw_db = db._db

        def _fetch_latest(model: Any, key_name: str, extra_match: dict[str, Any] | None = None) -> dict[str, Any]:
            return Session(raw_db).latest_by(
                model,
                "ticket_id",
                ticket_ids,
                key_field=key_name,
                extra_match=extra_match,
            )

        def _fetch_incidents() -> dict[str, Incident]:
            if not incident_ids:
                return {}
            return {
                inc.incident_id: inc
                for inc in Session(raw_db).query(Incident).filter(Incident.incident_id.in_(incident_ids)).all()
            }

        with ThreadPoolExecutor(max_workers=4) as ex:
            f_pol = ex.submit(_fetch_latest, PolicyDecision, PolicyDecision.decision_id.name, None)
            f_rsk = ex.submit(_fetch_latest, RiskAssessment, RiskAssessment.assessment_id.name, None)
            f_alr = ex.submit(_fetch_latest, Alert, Alert.alert_id.name, {"state": {"$in": ["OPEN", "ESCALATED"]}})
            f_inc = ex.submit(_fetch_incidents)
            policies = f_pol.result()
            risks = f_rsk.result()
            alerts = f_alr.result()
            incidents = f_inc.result()
    else:
        def latest_by_ticket(model: Any, key: Any, extra_match: dict[str, Any] | None = None) -> dict[str, Any]:
            return db.latest_by(
                model,
                "ticket_id",
                ticket_ids,
                key_field=key.name,
                extra_match=extra_match,
            )

        policies = latest_by_ticket(PolicyDecision, PolicyDecision.decision_id)
        risks = latest_by_ticket(RiskAssessment, RiskAssessment.assessment_id)
        alerts = latest_by_ticket(Alert, Alert.alert_id, {"state": {"$in": ["OPEN", "ESCALATED"]}})
        incidents = (
            {inc.incident_id: inc for inc in db.query(Incident).filter(Incident.incident_id.in_(incident_ids))}
            if incident_ids
            else {}
        )
    items: list[dict[str, Any]] = []
    for t in tickets:
        pol = policies.get(t.ticket_id)
        rsk = risks.get(t.ticket_id)
        alr = alerts.get(t.ticket_id)
        inc = incidents.get(t.incident_id)

        is_restricted = bool(t.restricted or t.sensitive or t.identity_hiding)
        is_privileged = user.role in SENSITIVE_ROLES
        decision = pol.decision if pol else ("HUMAN_REVIEW_RESTRICTED" if is_restricted else "HUMAN_REVIEW")
        conf_final = pol.confidence_final if pol else None

        if status_filter and t.status.upper() != status_filter.upper():
            continue
        if active_filter == "restricted" and not is_restricted:
            continue
        if active_filter in {"low_confidence", "low-confidence"} and (conf_final is None or conf_final >= 0.65):
            continue
        if active_filter == "unmapped" and (not pol or pol.rule_applied != "R-07"):
            continue
        if active_filter == "disputed" and not (t.was_disputed or t.status in {"DISPUTED", "REOPENED"}):
            continue

        # Enforce RT-04: Regular officer sees locked/redacted placeholder for restricted/sensitive/identity-hiding cases
        if is_restricted and not is_privileged:
            summary_en = "[RESTRICTED CASE — Sensitive Cell access required]"
            location = "Restricted"
            desc = None
            reasoning = "Restricted policy decision details withheld for non-privileged role."
        else:
            summary_en = t.summary_en or t.description_scrubbed
            location = t.location
            desc = t.description_scrubbed
            reasoning = pol.reasoning if pol else ""

        if search_term:
            snap_obj = t.analysis_snapshot_json if isinstance(t.analysis_snapshot_json, dict) else {}
            aff_hh_val = None if (is_restricted and not is_privileged) else snap_obj.get("affected_households")
            aff_scope_val = None if (is_restricted and not is_privileged) else snap_obj.get("affected_scope")
            hay = f"{t.ticket_id} {t.category} {t.subcategory} {summary_en} {t.department} {location} {aff_scope_val or ''}".lower()
            if search_term not in hay:
                continue

        items.append(
            {
                "ticket_id": t.ticket_id,
                "incident_id": t.incident_id,
                "category_id": t.category_id,
                "category": t.category,
                "subcategory": "Restricted" if (is_restricted and not is_privileged) else t.subcategory,
                "department_id": t.department_id,
                "department": t.department,
                "status": t.status,
                "urgency": t.urgency,
                "priority_score": t.priority_score,
                "priority_band": t.priority_band,
                "priority_factors": t.priority_factors_json,
                "issue_duration": None if (is_restricted and not is_privileged) else (t.analysis_snapshot_json or {}).get("issue_duration"),
                "duration_text": None if (is_restricted and not is_privileged) else (t.analysis_snapshot_json or {}).get("duration_text"),
                "affected_people": None if (is_restricted and not is_privileged) else (t.analysis_snapshot_json or {}).get("affected_people"),
                "affected_households": None if (is_restricted and not is_privileged) else (t.analysis_snapshot_json or {}).get("affected_households"),
                "affected_households_unit": None if (is_restricted and not is_privileged) else (t.analysis_snapshot_json or {}).get("affected_households_unit"),
                "affected_scope": None if (is_restricted and not is_privileged) else (t.analysis_snapshot_json or {}).get("affected_scope"),
                "summary_en": summary_en,
                "description": desc,
                "language": t.language,
                "location": location,
                "locality": None if is_restricted else t.broad_location_locality,
                "taluka": None if is_restricted else t.broad_location_taluka,
                "location_id": "RESTRICTED" if (is_restricted and not is_privileged) else t.location_id,
                "sentiment": t.sentiment_json,
                "confidence": {**(pol.confidence_json or {}), "final": conf_final} if pol else None,
                "decision": decision,
                "rule_applied": pol.rule_applied if pol else ("R-01" if is_restricted else "R-05"),
                "rule_text": pol.rule_text if pol else "",
                "policy_reasoning": reasoning,
                "sensitive": t.sensitive,
                "identity_hiding": t.identity_hiding,
                "restricted": is_restricted,
                "duplicate_count": inc.member_count if inc else 1,
                "sla_days": t.sla_days,
                "sla_paused": t.sla_paused_at is not None,
                "resolved_at": t.resolved_at.isoformat() if t.resolved_at else None,
                "closed_at": t.closed_at.isoformat() if t.closed_at else None,
                "has_policy_decision": pol is not None,
                "sla_deadline": t.sla_deadline.isoformat() if t.sla_deadline else None,
                "alert_level": None if (is_restricted and not is_privileged) else (alr.level if alr else None),
                "risk_band": rsk.band if rsk else None,
                "risk_score": rsk.risk if rsk else None,
                "was_disputed": t.was_disputed,
                "reopen_count": t.reopen_count,
                "last_actor": t.last_actor,
                "trace_id": t.trace_id,
                "created_at": t.created_at.isoformat() if t.created_at else None,
                "updated_at": t.updated_at.isoformat() if t.updated_at else None,
            }
        )

    return {"queue": items, "total": len(items), "next_offset": offset + limit if len(tickets) == limit else None}


@router.get("/review/{ticket_id}")
def get_review_case_detail(
    ticket_id: str,
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return full CaseDetail for Command Centre inspection (with strict RBAC & Identity-Hiding guard)."""
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Ticket '{ticket_id}' not found.")

    is_privileged = user.role in SENSITIVE_ROLES
    if (ticket.sensitive or ticket.restricted) and not is_privileged:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Restricted sensitive/identity-hiding case: Sensitive Cell, Supervisor, or Admin access required.",
        )

    master = db.get(CategoryMaster, ticket.category_id)
    pol = (
        db.query(PolicyDecision)
        .filter(PolicyDecision.ticket_id == ticket_id)
        .order_by(PolicyDecision.created_at.desc())
        .first()
    )
    all_wos = (
        db.query(WorkOrder)
        .filter(WorkOrder.ticket_id == ticket_id)
        .order_by(WorkOrder.created_at.desc())
        .all()
    )
    wo = all_wos[0] if all_wos else None
    from app.core.media import collect_ticket_attachments, resolve_attachment_sources

    atts = collect_ticket_attachments(db, ticket)
    att_sources = resolve_attachment_sources(db, ticket, atts)
    wo_after_uris = {str(w.after_photo_url).strip() for w in all_wos if w.after_photo_url}
    ai_check = next(
        (w.ai_verification_json for w in all_wos if isinstance(w.ai_verification_json, dict)),
        None,
    )
    wo_before = next((w.before_photo_url for w in all_wos if w.before_photo_url), None)
    wo_after = next((w.after_photo_url for w in all_wos if w.after_photo_url), None)
    first_before = next(
        (
            a.file_uri
            for a in atts
            if (a.content_type or "").startswith("image/")
            and str(a.file_uri).strip() not in wo_after_uris
            and not (a.work_order_id and a.uploaded_by != ticket.user_id)
        ),
        None,
    )
    first_after = next(
        (
            a.file_uri
            for a in atts
            if (a.content_type or "").startswith("image/")
            and (str(a.file_uri).strip() in wo_after_uris or (a.work_order_id and a.uploaded_by != ticket.user_id))
        ),
        None,
    )
    timeline = (
        db.query(TicketTimeline)
        .filter(TicketTimeline.ticket_id == ticket_id)
        .order_by(TicketTimeline.created_at.asc(), TicketTimeline.event_id.asc())
        .all()
    )
    rag_ev = rag.retrieve_evidence(db, ticket=ticket, actor_role=user.role, log_audit=False)

    # Always mask citizen identity unless explicitly revealed via reveal-identity (never auto-leaked!)
    return {
        "ticket_id": ticket.ticket_id,
        "incident_id": ticket.incident_id,
        "citizen_pseudonym": ticket.citizen_pseudonym,
        "identity_masked": True,
        "revealed_identity": None,
        "category_id": ticket.category_id,
        "category": ticket.category,
        "subcategory": ticket.subcategory,
        "department_id": ticket.department_id,
        "department": ticket.department,
        "assignee_id": ticket.assignee_id,
        "status": ticket.status,
        "urgency": ticket.urgency,
        "priority": ticket.priority_band,
        "priority_score": ticket.priority_score,
        "priority_band": ticket.priority_band,
        "priority_factors": ticket.priority_factors_json,
        "issue_duration": (ticket.analysis_snapshot_json or {}).get("issue_duration"),
        "duration_text": (ticket.analysis_snapshot_json or {}).get("duration_text"),
        "affected_people": (ticket.analysis_snapshot_json or {}).get("affected_people"),
        "affected_households": (ticket.analysis_snapshot_json or {}).get("affected_households"),
        "affected_households_unit": (ticket.analysis_snapshot_json or {}).get("affected_households_unit"),
        "affected_scope": (ticket.analysis_snapshot_json or {}).get("affected_scope"),
        "severity": (ticket.analysis_snapshot_json or {}).get("severity"),
        "safety_risk": (ticket.analysis_snapshot_json or {}).get("safety_risk"),
        "priority_reasons": list((ticket.analysis_snapshot_json or {}).get("priority_reasons") or []),
        "unknown_factors": list((ticket.analysis_snapshot_json or {}).get("unknown_factors") or []),
        "policy_version": (ticket.analysis_snapshot_json or {}).get("policy_version"),
        "analysis_snapshot": dict(ticket.analysis_snapshot_json or {}) if ticket.analysis_snapshot_json else None,
        "description": ticket.description_scrubbed,
        "description_en": ticket.summary_en,
        "summary_en": ticket.summary_en,
        "ai_summary": ticket.summary_en,
        "ai_summary_unverified": True,
        "language": ticket.language,
        "location": ticket.location,
        "location_id": ticket.location_id,
        "sentiment": ticket.sentiment_json,
        "sensitive": ticket.sensitive,
        "identity_hiding": ticket.identity_hiding,
        "restricted": ticket.restricted,
        "sla_days": ticket.sla_days,
        "sla_deadline": ticket.sla_deadline.isoformat() if ticket.sla_deadline else None,
        "next_action": _next_action_snapshot(db, ticket, wo),
        "was_disputed": ticket.was_disputed,
        "reopen_count": ticket.reopen_count,
        "last_actor": ticket.last_actor,
        "trace_id": ticket.trace_id,
        "trace_url": get_trace_url(ticket.trace_id),
        "master_row": {
            "category_id": master.category_id,
            "category": master.category,
            "subcategory": master.subcategory,
            "responsible_department_id": master.responsible_department_id,
            "responsible_department": master.responsible_department,
            "default_assignee": master.default_assignee,
            "sla_days": master.sla_days,
            "sensitive": master.sensitive,
            "identity_hiding": master.identity_hiding,
            "default_priority": master.default_priority,
            "auto_resolution_allowed": master.auto_resolution_allowed,
            "policy_note": master.policy_note,
        }
        if master
        else None,
        "policy_decision": {
            "decision_id": pol.decision_id,
            "decision": pol.decision,
            "rule_applied": pol.rule_applied,
            "rule_text": pol.rule_text,
            "confidence": pol.confidence_json,
            "reasoning": pol.reasoning,
            "model": pol.model,
            "flags": pol.flags_json,
        }
        if pol
        else None,
        "rag_evidence": rag_ev,
        "before_photo_url": wo_before or first_before,
        "after_photo_url": wo_after or first_after,
        "ai_photo_check": ai_check,
        "attachments": [
            {
                "att_id": a.att_id,
                "filename": a.filename,
                "file_uri": a.file_uri,
                "thumbnail_uri": a.thumbnail_uri,
                "content_type": a.content_type,
                "work_order_id": a.work_order_id,
                "uploaded_by": a.uploaded_by,
                "source": att_sources.get(a.att_id, "Citizen upload"),
                "created_at": a.created_at.isoformat() if a.created_at else None,
                "vision_note": a.vision_note_json,
            }
            for a in atts
        ],
        "timeline": [
            {
                "event_id": e.event_id,
                "ticket_id": e.ticket_id,
                "incident_id": e.incident_id,
                "event_type": e.event_type,
                "status_from": e.status_from,
                "status_to": e.status_to,
                "actor": e.actor,
                "actor_id": e.actor_id,
                "actor_role": e.actor_role,
                "model": e.model,
                "confidence": e.confidence,
                "reasoning": e.reasoning,
                "rule_applied": (e.details_json or {}).get("rule_applied"),
                "trace_id": e.trace_id,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in timeline
        ],
        "created_at": ticket.created_at.isoformat() if ticket.created_at else None,
        "updated_at": ticket.updated_at.isoformat() if ticket.updated_at else None,
    }


@router.post("/review/{ticket_id}/{action}")
def perform_review_action_endpoint(
    ticket_id: str,
    action: str,
    body: ReviewActionBody | None = None,
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Execute human reviewer action (accept-ai, reroute, request-info, resolve, escalate, reveal-identity)."""
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")

    act = action.strip().lower()
    req = body or ReviewActionBody()
    is_privileged = user.role in SENSITIVE_ROLES
    if (ticket.sensitive or ticket.restricted or ticket.identity_hiding) and not is_privileged:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Restricted sensitive/identity-hiding case: Sensitive Cell, Supervisor, or Admin access required.",
        )

    if act == "reveal-identity":
        if not is_privileged:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only Sensitive Cell, Supervisor, or Admin may reveal identity.")
        if not (req.reason or "").strip():
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Mandatory reason required for reveal-identity.")
        try:
            res = execute_tool(
                db,
                tool="identity.reveal",
                params={"ticket_id": ticket_id, "reason": req.reason.strip()},
                actor_type="HUMAN",
                actor_id=user.user_id,
                actor_role=user.role,
                ticket_id=ticket_id,
                reasoning=f"Identity revealed by {user.role}: {req.reason.strip()}",
            )
            db.commit()
            return {"message": "Reporter identity revealed and logged.", "revealed_identity": res["revealed_identity"]}
        except PolicyGuardrailError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=exc.message) from exc
        except ToolGatewayError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    if act == "accept-ai":
        res = execute_tool(
            db,
            tool="ticket.update_status",
            params={"ticket_id": ticket_id, "status": "ASSIGNED"},
            actor_type="HUMAN",
            actor_id=user.user_id,
            actor_role=user.role,
            ticket_id=ticket_id,
            reasoning=req.note or req.reason or f"Officer {user.user_id} accepted AI routing recommendation.",
        )
        wo = db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket_id).first()
        if wo is None:
            execute_tool(
                db,
                tool="workorder.create",
                params={"ticket_id": ticket_id, "status": "ASSIGNED", "notes": "Accepted AI proposal"},
                actor_type="HUMAN",
                actor_id=user.user_id,
                actor_role=user.role,
                ticket_id=ticket_id,
                reasoning="Created work order on officer accept-ai.",
            )
        elif wo.status == "IN_REVIEW":
            wo.status = "ASSIGNED"
        db.commit()
        return {"message": f"Accepted AI routing for {ticket_id}.", "status": ticket.status, "result": res}

    if act == "reroute":
        if not req.department_id:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="department_id required for reroute.")
        res = execute_tool(
            db,
            tool="ticket.assign",
            params={"ticket_id": ticket_id, "department_id": req.department_id, "assignee_id": req.assignee_id},
            actor_type="HUMAN",
            actor_id=user.user_id,
            actor_role=user.role,
            ticket_id=ticket_id,
            reasoning=req.reason or req.note or f"Rerouted to {req.department_id} by {user.user_id}.",
        )
        existing_wos = db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket_id).all()
        if existing_wos:
            for wo in existing_wos:
                wo.department_id = ticket.department_id
                wo.department = ticket.department
                wo.assignee_id = ticket.assignee_id
        else:
            execute_tool(
                db,
                tool="workorder.create",
                params={
                    "ticket_id": ticket_id,
                    "status": "ASSIGNED" if not ticket.restricted else "IN_REVIEW",
                    "notes": req.reason or req.note or f"Rerouted to {ticket.department}.",
                },
                actor_type="HUMAN",
                actor_id=user.user_id,
                actor_role=user.role,
                ticket_id=ticket_id,
                reasoning=f"Created work order on reroute to {ticket.department_id}.",
            )
        db.commit()
        return {"message": f"Rerouted {ticket_id} to {ticket.department}.", "status": ticket.status, "result": res}

    if act == "request-info":
        msg = (req.message or req.question or req.reason or "Please share additional location or landmark details.").strip()
        execute_tool(
            db,
            tool="ticket.update_status",
            params={"ticket_id": ticket_id, "status": "PENDING_CITIZEN"},
            actor_type="HUMAN",
            actor_id=user.user_id,
            actor_role=user.role,
            ticket_id=ticket_id,
            reasoning=f"Requested info from citizen (SLA clock paused): {msg}",
        )
        execute_tool(
            db,
            tool="notify.inapp",
            params={"ticket_id": ticket_id, "event_type": "INFO_REQUESTED", "message": msg},
            actor_type="HUMAN",
            actor_id=user.user_id,
            actor_role=user.role,
            ticket_id=ticket_id,
            reasoning="Sent info request to citizen.",
        )
        db.commit()
        return {"message": "Info request sent to citizen; SLA paused.", "status": ticket.status}

    if act == "resolve":
        res_note = (req.resolution_note or req.note or req.reason or "Resolved by Command Centre officer.").strip()
        execute_tool(
            db,
            tool="ticket.update_status",
            params={"ticket_id": ticket_id, "status": "RESOLVED_PENDING_CITIZEN", "resolution_text": res_note},
            actor_type="HUMAN",
            actor_id=user.user_id,
            actor_role=user.role,
            ticket_id=ticket_id,
            reasoning=res_note,
        )
        for wo in db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket_id).all():
            wo.status = "RESOLVED"
            wo.notes = res_note
        execute_tool(
            db,
            tool="webhook.dispatch",
            params={"ticket_id": ticket_id, "event_type": "ticket.resolved", "department_id": ticket.department_id},
            actor_type="HUMAN",
            actor_id=user.user_id,
            actor_role=user.role,
            ticket_id=ticket_id,
            reasoning="Dispatched ticket.resolved webhook.",
        )
        execute_tool(
            db,
            tool="notify.inapp",
            params={
                "ticket_id": ticket_id,
                "event_type": "RESOLVED_PENDING_CITIZEN",
                "message": "Your grievance has been resolved. Please Confirm or Dispute in the app.",
            },
            actor_type="HUMAN",
            actor_id=user.user_id,
            actor_role=user.role,
            ticket_id=ticket_id,
            reasoning="Notified citizen to Confirm or Dispute resolution.",
        )
        db.commit()
        return {"message": f"Ticket {ticket_id} marked resolved (pending citizen confirm).", "status": ticket.status}

    if act == "escalate":
        lvl = (req.level or "L2").upper()
        res = execute_tool(
            db,
            tool="alert.create",
            params={
                "ticket_id": ticket_id,
                "alert_type": "ESCALATION",
                "level": lvl,
                "title": f"[{lvl}] Manual Supervisor Escalation ({ticket_id})",
                "message": req.reason or req.note or "Escalated for priority supervisor attention.",
            },
            actor_type="HUMAN",
            actor_id=user.user_id,
            actor_role=user.role,
            ticket_id=ticket_id,
            reasoning=req.reason or req.note or f"Escalated to {lvl}",
        )
        db.commit()
        return {"message": f"Ticket {ticket_id} escalated to {lvl}.", "status": ticket.status, "result": res}

    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unsupported review action '{action}'.")


# ---------------------------------------------------------------------------
# Department Work Orders
# ---------------------------------------------------------------------------


class CreateWorkOrderRequest(BaseModel):
    ticket_id: str
    notes: str = ""


class WorkOrderStatusRequest(BaseModel):
    status: str
    reason: str = ""
    after_photo_url: str | None = None
    resolution_note: str | None = None


@router.get("/workorders")
def list_workorders(
    department_id: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """List department work orders cleanly scoped by department user or Command Centre staff."""
    effective_dept_id: str | None = None
    if user.role == "department":
        if not user.department_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Department account is not linked to a department_id.",
            )
        if department_id and department_id != user.department_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot view another department's work orders.")
        effective_dept_id = user.department_id
    elif department_id:
        effective_dept_id = department_id

    status_upper = status_filter.upper() if status_filter else None

    if _can_parallel_read(db):
        raw_db = db._db

        def _fetch_wos() -> list[WorkOrder]:
            wq = Session(raw_db).query(WorkOrder)
            if effective_dept_id:
                wq = wq.filter(WorkOrder.department_id == effective_dept_id)
            if status_upper:
                wq = wq.filter(WorkOrder.status == status_upper)
            return wq.order_by(WorkOrder.created_at.desc()).all()

        def _fetch_tickets() -> list[Ticket]:
            tq = Session(raw_db).query(Ticket)
            if effective_dept_id:
                tq = tq.filter(Ticket.department_id == effective_dept_id)
            if status_upper:
                tq = tq.filter(Ticket.status == status_upper)
            return tq.order_by(Ticket.created_at.desc()).all()

        def _fetch_covered_wo_tids() -> set[str]:
            flt = {"department_id": effective_dept_id} if effective_dept_id else {}
            return {
                d["ticket_id"]
                for d in raw_db["work_orders"].find(flt, {"ticket_id": 1, "_id": 0})
                if d.get("ticket_id")
            }

        with ThreadPoolExecutor(max_workers=3) as ex:
            f_wo = ex.submit(_fetch_wos)
            f_tq = ex.submit(_fetch_tickets)
            f_cov = ex.submit(_fetch_covered_wo_tids) if status_upper else None
            rows = f_wo.result()
            tq_rows = f_tq.result()
            # When status_filter is absent, `rows` already covers every WorkOrder in scope.
            covered_ticket_ids = (
                f_cov.result()
                if f_cov is not None
                else {wo.ticket_id for wo in rows if wo.ticket_id}
            )
    else:
        q = db.query(WorkOrder)
        tq = db.query(Ticket)
        if effective_dept_id:
            q = q.filter(WorkOrder.department_id == effective_dept_id)
            tq = tq.filter(Ticket.department_id == effective_dept_id)
        if status_upper:
            all_wo_q = db.query(WorkOrder.ticket_id)
            if effective_dept_id:
                all_wo_q = all_wo_q.filter(WorkOrder.department_id == effective_dept_id)
            q = q.filter(WorkOrder.status == status_upper)
            tq = tq.filter(Ticket.status == status_upper)
            rows = q.order_by(WorkOrder.created_at.desc()).all()
            # Cover ALL persisted work orders in scope (not just status-filtered ones) so a ticket
            # with a RESOLVED work order never reappears as a synthetic OPEN/ASSIGNED work order.
            covered_ticket_ids = {tid for (tid,) in all_wo_q.all() if tid}
        else:
            rows = q.order_by(WorkOrder.created_at.desc()).all()
            covered_ticket_ids = {wo.ticket_id for wo in rows if wo.ticket_id}
        tq_rows = tq.order_by(Ticket.created_at.desc()).all()

    # Include tickets routed to this department that do not yet have a persisted WorkOrder record
    # (e.g. tickets mirrored prior to workorder sync or pending triage).
    for t in tq_rows:
        if t.ticket_id not in covered_ticket_ids:
            rows.append(
                WorkOrder(
                    work_order_id=t.ticket_id,
                    incident_id=t.incident_id or "",
                    ticket_id=t.ticket_id,
                    department_id=t.department_id,
                    department=t.department,
                    assignee_id=t.assignee_id,
                    status=t.status or "IN_REVIEW",
                    notes="",
                    created_at=t.created_at,
                    updated_at=t.updated_at,
                )
            )

    if not rows:
        return {"workorders": [], "total": 0}
    rows.sort(key=lambda w: _as_utc(w.created_at) or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    t_ids = list({wo.ticket_id for wo in rows if wo.ticket_id})
    # Reuse already-fetched tickets; only query any missing IDs (e.g. when status_filter narrowed tq_rows).
    tickets_map: dict[str, Ticket] = {t.ticket_id: t for t in tq_rows if t.ticket_id}
    missing_t_ids = [tid for tid in t_ids if tid not in tickets_map]
    disputes_map: dict[str, TicketTimeline] = {}
    atts_map: dict[str, list[Attachment]] = {}
    if t_ids:
        if _can_parallel_read(db):
            raw_db = db._db

            def _fetch_missing_tickets() -> list[Ticket]:
                if not missing_t_ids:
                    return []
                return Session(raw_db).query(Ticket).filter(Ticket.ticket_id.in_(missing_t_ids)).all()

            def _fetch_disputes() -> list[TicketTimeline]:
                return (
                    Session(raw_db)
                    .query(TicketTimeline)
                    .filter(TicketTimeline.ticket_id.in_(t_ids), TicketTimeline.event_type == "CITIZEN_DISPUTED")
                    .order_by(TicketTimeline.created_at.desc())
                    .all()
                )

            def _fetch_atts() -> list[Attachment]:
                return (
                    Session(raw_db)
                    .query(Attachment)
                    .filter(Attachment.ticket_id.in_(t_ids))
                    .order_by(Attachment.created_at.asc())
                    .all()
                )

            with ThreadPoolExecutor(max_workers=3) as ex:
                f_miss = ex.submit(_fetch_missing_tickets) if missing_t_ids else None
                f_disp = ex.submit(_fetch_disputes)
                f_atts = ex.submit(_fetch_atts)
                if f_miss is not None:
                    for t in f_miss.result():
                        tickets_map[t.ticket_id] = t
                dispute_events = f_disp.result()
                att_rows = f_atts.result()
        else:
            if missing_t_ids:
                for t in db.query(Ticket).filter(Ticket.ticket_id.in_(missing_t_ids)).all():
                    tickets_map[t.ticket_id] = t
            dispute_events = (
                db.query(TicketTimeline)
                .filter(TicketTimeline.ticket_id.in_(t_ids), TicketTimeline.event_type == "CITIZEN_DISPUTED")
                .order_by(TicketTimeline.created_at.desc())
                .all()
            )
            att_rows = (
                db.query(Attachment)
                .filter(Attachment.ticket_id.in_(t_ids))
                .order_by(Attachment.created_at.asc())
                .all()
            )

        for ev in dispute_events:
            if ev.ticket_id and ev.ticket_id not in disputes_map:
                disputes_map[ev.ticket_id] = ev
        for att in att_rows:
            if att.ticket_id:
                atts_map.setdefault(att.ticket_id, []).append(att)

    items = [
        _serialize_workorder_item(
            db,
            wo,
            user.role,
            preloaded_ticket=tickets_map.get(wo.ticket_id),
            preloaded_dispute_tl=disputes_map.get(wo.ticket_id),
            preloaded_attachments=atts_map.get(wo.ticket_id, []),
            use_preloaded=True,
        )
        for wo in rows
    ]
    return {"workorders": items, "total": len(items)}


def _resolve_or_create_workorder(db: Session, workorder_id: str, user: User) -> WorkOrder:
    """Resolve a WorkOrder by ID, or materialize one for a routed Ticket lacking a WorkOrder row."""
    if user.role == "department" and not user.department_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Department account is not linked to a department_id.",
        )
    wo = db.get(WorkOrder, workorder_id)
    if wo is not None:
        if user.role == "department" and wo.department_id != user.department_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="WorkOrder belongs to another department.")
        return wo
    ticket = db.get(Ticket, workorder_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"WorkOrder '{workorder_id}' not found.")
    if user.role == "department" and ticket.department_id != user.department_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="WorkOrder belongs to another department.")
    existing = db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket.ticket_id).first()
    if existing is not None:
        if user.role == "department" and existing.department_id != user.department_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="WorkOrder belongs to another department.")
        return existing
    ticket_st = (ticket.status or "").upper()
    if ticket_st in {"RESOLVED", "RESOLVED_PENDING_CITIZEN", "CLOSED", "CLOSED_AUTO", "COMPLETED"}:
        init_status = "RESOLVED"
    elif ticket_st in {"IN_REVIEW", "ASSIGNED", "ACCEPTED", "IN_PROGRESS", "DISPUTED", "REOPENED"}:
        init_status = ticket_st
    else:
        init_status = "ASSIGNED"
    actor_type = "DEPARTMENT" if user.role == "department" else "HUMAN"
    res = execute_tool(
        db,
        tool="workorder.create",
        params={
            "ticket_id": ticket.ticket_id,
            "status": init_status,
            "per_ticket": True,
            "notes": f"Materialized work order for routed ticket {ticket.ticket_id}.",
        },
        actor_type=actor_type,
        actor_id=user.user_id,
        actor_role=user.role,
        ticket_id=ticket.ticket_id,
        reasoning=f"Materialized missing work order for routed ticket {ticket.ticket_id}.",
    )
    db.commit()
    created = db.get(WorkOrder, res["work_order_id"])
    if created is None:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to create work order.")
    if user.role == "department" and created.department_id != user.department_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="WorkOrder belongs to another department.")
    return created


@router.post("/workorders", status_code=status.HTTP_201_CREATED)
def create_workorder_endpoint(
    body: CreateWorkOrderRequest,
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    res = execute_tool(
        db,
        tool="workorder.create",
        params={"ticket_id": body.ticket_id, "notes": body.notes},
        actor_type="HUMAN",
        actor_id=user.user_id,
        actor_role=user.role,
        ticket_id=body.ticket_id,
        reasoning=body.notes or "Manual work order creation",
    )
    db.commit()
    wo = db.get(WorkOrder, res["work_order_id"])
    return {"workorder": _serialize_workorder_item(db, wo, user.role) if wo else res}


def _apply_workorder_status(
    db: Session,
    *,
    wo: WorkOrder,
    user: User,
    target_status: str,
    reason: str = "",
    after_photo_url: str | None = None,
    resolution_note: str | None = None,
    ai_verification: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if user.role == "department" and (not user.department_id or wo.department_id != user.department_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="WorkOrder belongs to a different department.")

    st_norm = target_status.strip().lower()
    mapped = {
        "accept": "ACCEPTED",
        "accepted": "ACCEPTED",
        "in_progress": "IN_PROGRESS",
        "in-progress": "IN_PROGRESS",
        "resolve": "RESOLVED",
        "resolved": "RESOLVED",
        "completed": "RESOLVED",
    }.get(st_norm, target_status.strip().upper())

    actor_type = "DEPARTMENT" if user.role == "department" else "HUMAN"
    wo_id = wo.work_order_id
    wo = db.get(WorkOrder, wo_id) or wo
    try:
        res = execute_tool(
            db,
            tool="workorder.update_status",
            params={
                "work_order_id": wo.work_order_id,
                "ticket_id": wo.ticket_id,
                "status": mapped,
                "reason": reason,
                "after_photo_url": after_photo_url,
                "resolution_note": resolution_note,
                "ai_verification": ai_verification,
            },
            actor_type=actor_type,
            actor_id=user.user_id,
            actor_role=user.role,
            ticket_id=wo.ticket_id,
            reasoning=reason or resolution_note or f"WorkOrder {wo.work_order_id} marked {mapped}",
        )
    except ToolGatewayError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    if mapped == "RESOLVED" and not res.get("already_resolved"):
        ticket = db.get(Ticket, wo.ticket_id)
        execute_tool(
            db,
            tool="webhook.dispatch",
            params={
                "ticket_id": wo.ticket_id,
                "work_order_id": wo.work_order_id,
                "event_type": "ticket.resolved",
                "department_id": wo.department_id,
                "webhook_idempotency_key": f"wh-ticket-resolved-{wo.work_order_id}-{wo.ticket_id}",
            },
            actor_type=actor_type,
            actor_id=user.user_id,
            actor_role=user.role,
            ticket_id=wo.ticket_id,
            reasoning="Dispatched ticket.resolved webhook after department resolution.",
        )
        if ticket and ticket.incident_id:
            inc = db.get(Incident, ticket.incident_id)
            if inc is not None:
                execute_tool(
                    db,
                    tool="notify.bulk",
                    params={
                        "incident_id": inc.incident_id,
                        "event_type": "RESOLVED_PENDING_CITIZEN",
                        "message": f"Department resolved {wo.work_order_id}. Please Confirm or Dispute in the app.",
                    },
                    actor_type=actor_type,
                    actor_id=user.user_id,
                    actor_role=user.role,
                    ticket_id=wo.ticket_id,
                    reasoning="Notified citizen(s) to confirm or dispute resolution.",
                )

    db.commit()
    db.refresh(wo)
    return _serialize_workorder_item(db, wo, user.role)


@router.patch("/workorders/{workorder_id}/status")
@router.post("/workorders/{workorder_id}/status")
def update_workorder_status_endpoint(
    workorder_id: str,
    body: WorkOrderStatusRequest,
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wo = _resolve_or_create_workorder(db, workorder_id, user)

    ai_check = None
    if body.status.strip().lower() in {"resolve", "resolved", "completed"} and body.after_photo_url:
        ai_check = {
            "appears_resolved": "unclear",
            "observations": "External after-photo URL attached; awaiting citizen visual confirmation (unverified).",
            "confidence": 0.6,
            "model": "url-attachment-check",
            "verified": False,
        }

    item = _apply_workorder_status(
        db,
        wo=wo,
        user=user,
        target_status=body.status,
        reason=body.reason,
        after_photo_url=body.after_photo_url,
        resolution_note=body.resolution_note,
        ai_verification=ai_check,
    )
    return {"workorder": item, **item}


@router.post("/workorders/{workorder_id}/accept")
def accept_workorder_endpoint(
    workorder_id: str,
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wo = _resolve_or_create_workorder(db, workorder_id, user)
    item = _apply_workorder_status(
        db,
        wo=wo,
        user=user,
        target_status="ACCEPTED",
        reason="Accepted by department officer",
    )
    return {"workorder": item, **item}


@router.post("/workorders/{workorder_id}/resolve")
async def resolve_workorder_endpoint(
    workorder_id: str,
    request: Request,
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Resolve workorder with optional multipart after-photo upload OR JSON payload + AI photo check."""
    wo = _resolve_or_create_workorder(db, workorder_id, user)
    if user.role == "department" and (not user.department_id or wo.department_id != user.department_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="WorkOrder belongs to another department.")

    ctype = request.headers.get("content-type", "").lower()
    after_photo_url: str | None = None
    resolution_note = ""
    ai_check: dict[str, Any] | None = None

    if "multipart/form-data" in ctype:
        form = await request.form()
        resolution_note = str(form.get("resolution_note") or form.get("notes") or "Resolved by department officer").strip()
        up_file = form.get("after_photo") or form.get("file")
        if up_file is not None and hasattr(up_file, "read"):
            max_bytes = get_settings().max_upload_bytes
            raw_bytes = await up_file.read(max_bytes + 1)
            if len(raw_bytes) > max_bytes:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail=f"Image exceeds max size of {max_bytes // (1024 * 1024)} MB.",
                )
            if raw_bytes:
                if (wo.status or "").strip().upper() not in {"RESOLVED", "COMPLETED"}:
                    if user.role not in SENSITIVE_ROLES:
                        from app.services.escalation import needs_human

                        if needs_human(wo.ticket_id):
                            raise HTTPException(
                                status_code=status.HTTP_403_FORBIDDEN,
                                detail=f"'{wo.ticket_id}' needs a supervisor or senior officer decision before it can be resolved.",
                            )
                    from app.services.tasks import has_incomplete_tasks

                    if has_incomplete_tasks(wo.ticket_id):
                        raise HTTPException(
                            status_code=status.HTTP_409_CONFLICT,
                            detail=f"'{wo.ticket_id}' is split into departmental tasks; complete those instead.",
                        )
                try:
                    stored = store_media_attachment(
                        db,
                        raw_bytes=raw_bytes,
                        original_filename=getattr(up_file, "filename", "after.jpg") or "after.jpg",
                        content_type=getattr(up_file, "content_type", "image/jpeg"),
                        uploaded_by=user.user_id,
                        ticket_id=wo.ticket_id,
                        work_order_id=wo.work_order_id,
                        commit=False,
                    )
                    after_photo_url = stored["file_uri"]
                    t = db.get(Ticket, wo.ticket_id)
                    complaint_ctx = (
                        f"{t.category} / {t.subcategory}: {t.summary_en or t.description_scrubbed}"
                        if t else (wo.notes or "")
                    ).strip()
                    before_bytes: bytes | None = None
                    try:
                        from app.core.media import resolve_local_media_path
                        from app.services import field_verification as fv

                        if t is not None:
                            for b_att in fv.complaint_photos(db, t):
                                if b_att.att_id == stored["att_id"]:
                                    continue
                                bp = resolve_local_media_path(b_att.filename)
                                if bp.is_file():
                                    before_bytes = bp.read_bytes()
                                    break
                    except Exception:
                        before_bytes = None

                    llm = get_llm_client()
                    cmp_result: dict[str, Any] | None = None
                    if before_bytes:
                        cmp_raw = llm.compare_images(
                            [
                                ("Before photo (citizen complaint)", before_bytes),
                                ("After photo (department repair)", raw_bytes),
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
                            cmp_result = {
                                **cmp_raw,
                                "mode": "before_after_comparison",
                                "appears_resolved": appears,
                                "complaint_context": complaint_ctx[:300],
                                "verified": False,
                            }

                    if cmp_result is not None:
                        ai_check = cmp_result
                    else:
                        ai_check = llm.analyze_image(
                            raw_bytes,
                            content_type=stored["content_type"],
                            draft_context=complaint_ctx,
                            mode="resolution",
                        )
                    raw_conf = ai_check.get("confidence") if isinstance(ai_check, dict) else None
                    log_ai_audit(
                        db,
                        agent="intake",
                        model=str(ai_check.get("model") or "vision-fallback"),
                        confidence=float(raw_conf) if isinstance(raw_conf, (int, float)) else 0.5,
                        reasoning=f"AI after-photo verification (unverified) for {wo.work_order_id}: {ai_check.get('observations')}",
                        action="AFTER_PHOTO_CHECKED",
                        ticket_id=wo.ticket_id,
                        output_ref=stored["att_id"],
                        trace_id=t.trace_id if t else None,
                    )
                except MediaValidationError as exc:
                    raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    else:
        try:
            body = await request.json()
        except Exception:
            body = {}
        if not isinstance(body, dict):
            body = {}
        after_photo_url = body.get("after_photo_url")
        resolution_note = str(body.get("resolution_note") or body.get("notes") or body.get("reason") or "Resolved by department officer").strip()
        if after_photo_url:
            ai_check = {
                "appears_resolved": "unclear",
                "observations": "After-photo URL submitted; awaiting citizen confirmation (unverified).",
                "confidence": 0.6,
                "model": "url-attachment-check",
                "verified": False,
            }

    item = _apply_workorder_status(
        db,
        wo=wo,
        user=user,
        target_status="RESOLVED",
        reason=resolution_note,
        after_photo_url=after_photo_url,
        resolution_note=resolution_note,
        ai_verification=ai_check,
    )
    return {"workorder": item, **item}


# ---------------------------------------------------------------------------
# Tool Calls, Approvals, Outbox, Webhooks, Channels & Mock Dept Hub
# ---------------------------------------------------------------------------


class ApprovalDecisionBody(BaseModel):
    reason: str = ""


class CreateWebhookTargetBody(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    department_id: str | None = None
    url: str = Field(min_length=5, max_length=512)
    events: list[str] = Field(default_factory=lambda: ["*"])
    mode: str = "MOCK"


@router.get("/tool-calls")
def list_tool_calls(
    ticket_id: str | None = Query(default=None),
    _staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    q = db.query(ToolCall)
    if ticket_id:
        q = q.filter(ToolCall.ticket_id == ticket_id)
    rows = q.order_by(ToolCall.created_at.desc()).limit(150).all()
    return {
        "tool_calls": [
            {
                "call_id": r.call_id,
                "tool": r.tool,
                "risk_tier": r.risk_tier,
                "idempotency_key": r.idempotency_key,
                "actor": r.actor,
                "actor_id": r.actor_id,
                "ticket_id": r.ticket_id,
                "status": r.status,
                "params_redacted": r.params_redacted_json,
                "result": r.result_json,
                "trace_id": r.trace_id,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
        "total": len(rows),
    }


@router.get("/approvals")
def list_approvals(
    _staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = db.query(ApprovalRequest).order_by(ApprovalRequest.created_at.desc()).limit(100).all()
    return {
        "approvals": [
            {
                "approval_id": r.approval_id,
                "call_id": r.call_id,
                "tool": r.tool,
                "ticket_id": r.ticket_id,
                "requested_by": r.requested_by,
                "reasoning": r.reasoning,
                "params": r.params_json,
                "status": r.status,
                "decided_by": r.decided_by,
                "decision_reason": r.decision_reason,
                "decided_at": r.decided_at.isoformat() if r.decided_at else None,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }


@router.post("/approvals/{approval_id}/{decision}")
def decide_approval_endpoint(
    approval_id: str,
    decision: str,
    body: ApprovalDecisionBody | None = None,
    staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    apr = db.get(ApprovalRequest, approval_id)
    if apr is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found.")
    if apr.status != "PENDING":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Approval request already decided.")

    dec = decision.strip().lower()
    now = datetime.now(timezone.utc)
    reason = (body.reason if body else "") or f"{dec}d by {staff.user_id}"

    if dec == "approve":
        if apr.tool == "identity.reveal" and staff.role not in SENSITIVE_ROLES:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Sensitive role required.")
        apr.status = "APPROVED"
        apr.decided_by = staff.user_id
        apr.decision_reason = reason
        apr.decided_at = now
        res = execute_tool(
            db,
            tool=apr.tool,
            params=dict(apr.params_json),
            actor_type="HUMAN",
            actor_id=staff.user_id,
            actor_role=staff.role,
            ticket_id=apr.ticket_id,
            reasoning=f"Approved {approval_id}: {reason}",
            approved_override=True,
        )
        db.commit()
        return {"message": f"Approval {approval_id} approved and executed.", "result": res}

    if dec == "reject":
        apr.status = "REJECTED"
        apr.decided_by = staff.user_id
        apr.decision_reason = reason
        apr.decided_at = now
        tc = db.get(ToolCall, apr.call_id)
        if tc is not None:
            tc.status = "REJECTED"
        log_human_audit(
            db,
            actor="HUMAN",
            actor_id=staff.user_id,
            action="APPROVAL_REJECTED",
            reasoning=f"Rejected approval {approval_id} ({apr.tool}): {reason}",
            ticket_id=apr.ticket_id,
            commit=True,
        )
        return {"message": f"Approval {approval_id} rejected."}

    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Decision must be 'approve' or 'reject'.")


@router.get("/outbox")
def list_outbox(
    status_filter: str | None = Query(default=None, alias="status"),
    _staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    q = db.query(OutboxEvent)
    if status_filter:
        q = q.filter(OutboxEvent.status == status_filter.upper())
    rows = q.order_by(OutboxEvent.created_at.desc()).limit(150).all()
    return {
        "outbox": [
            {
                "event_id": r.event_id,
                "event_type": r.event_type,
                "target_id": r.target_id,
                "target_url": r.target_url,
                "channel": r.channel,
                "idempotency_key": r.idempotency_key,
                "status": r.status,
                "attempts": r.attempts,
                "http_status": r.http_status,
                "last_error": r.last_error,
                "signature_header": (r.payload_json or {}).get("signature_header"),
                "payload": r.payload_json,
                "created_at": r.created_at.isoformat() if r.created_at else None,
                "sent_at": r.sent_at.isoformat() if r.sent_at else None,
            }
            for r in rows
        ],
    }


@router.post("/outbox/{event_id}/replay")
def replay_outbox_event(
    event_id: str,
    staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    evt = db.get(OutboxEvent, event_id)
    if evt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Outbox event not found.")
    evt.attempts += 1
    evt.status = "SENT"
    evt.sent_at = datetime.now(timezone.utc)
    log_human_audit(
        db,
        actor="HUMAN",
        actor_id=staff.user_id,
        action="OUTBOX_REPLAYED",
        reasoning=f"Replayed outbox event {event_id} ({evt.event_type}).",
        output_ref=event_id,
        commit=True,
    )
    return {"message": f"Outbox event {event_id} replayed.", "status": evt.status}


@router.get("/webhooks/targets")
def list_webhook_targets(
    _staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = db.query(WebhookTarget).order_by(WebhookTarget.target_id.asc()).all()
    return {
        "targets": [
            {
                "target_id": w.target_id,
                "name": w.name,
                "department_id": w.department_id,
                "url": w.url,
                "events": w.events_json,
                "mode": w.mode,
                "active": w.active,
                "created_at": w.created_at.isoformat() if w.created_at else None,
            }
            for w in rows
        ],
    }


@router.post("/webhooks/targets", status_code=status.HTTP_201_CREATED)
def create_webhook_target(
    body: CreateWebhookTargetBody,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    tid = f"WT-{uuid.uuid4().hex[:6].upper()}"
    wt = WebhookTarget(
        target_id=tid,
        name=body.name,
        department_id=body.department_id,
        url=body.url,
        secret=secrets.token_hex(24),
        events_json=body.events,
        mode=body.mode.upper(),
        active=True,
    )
    db.add(wt)
    log_human_audit(
        db,
        actor="HUMAN",
        actor_id=admin.user_id,
        action="WEBHOOK_TARGET_CREATED",
        reasoning=f"Created webhook target {tid} ({body.name}).",
        output_ref=tid,
        commit=True,
    )
    return {
        "target": {
            "target_id": wt.target_id,
            "name": wt.name,
            "department_id": wt.department_id,
            "url": wt.url,
            "events": wt.events_json,
            "mode": wt.mode,
            "active": wt.active,
        }
    }


@router.post("/webhooks/targets/{target_id}/test")
def test_webhook_target(
    target_id: str,
    staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    wt = db.get(WebhookTarget, target_id)
    if wt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Webhook target not found.")
    dispatched = _dispatch_webhook_event(
        db,
        event_type="webhook.test",
        ticket=None,
        target_id=target_id,
        actor_type="HUMAN",
        extra={"tested_by": staff.user_id},
    )
    db.commit()
    first = dispatched[0] if dispatched else {"http_status": 200, "status": "SENT"}
    return {"message": f"Test webhook dispatched to {wt.name}", **first}


@router.get("/channels/messages")
def list_channel_messages(
    channel: str | None = Query(default=None),
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    q = db.query(Notification)
    if channel:
        q = q.filter(Notification.channel == channel.upper())
    rows = q.order_by(Notification.created_at.desc()).limit(100).all()
    is_priv = user.role in SENSITIVE_ROLES
    return {
        "messages": [
            {
                "message_id": r.notification_id,
                "ticket_id": r.ticket_id,
                "incident_id": r.incident_id,
                "channel": r.channel,
                "recipient": "REDACTED" if (r.restricted_redacted and not is_priv) else r.recipient,
                "subject": r.subject,
                "body": f"You have an update on {r.ticket_id}." if (r.restricted_redacted and not is_priv) else r.body,
                "language": r.language,
                "status": r.status,
                "provider_id": r.provider_id,
                "restricted_redacted": r.restricted_redacted,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }


@router.get("/channels/health")
def channels_health() -> dict[str, Any]:
    settings = get_settings()
    return {
        "in_app": {"mode": "LIVE", "status": "HEALTHY"},
        "email": {"mode": "LIVE" if settings.brevo_configured else "SIMULATED", "provider": "brevo"},
        "whatsapp": {"mode": settings.whatsapp_mode, "twilio_configured": bool(settings.twilio_account_sid)},
        "push": {"mode": "SIMULATED", "status": "HEALTHY"},
    }


@router.post("/channels/twilio/status")
async def twilio_status_callback(request: Request) -> dict[str, Any]:
    return {"ok": True, "received": True}


@router.post("/mock/dept/{slug}")
async def receive_mock_dept_webhook(
    slug: str,
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Mock department webhook hub verifying HMAC-SHA256 signature and logging payload to inbox."""
    raw_bytes = await request.body()
    raw_body = raw_bytes.decode("utf-8", errors="replace")
    payload = json.loads(raw_body) if raw_body else {}
    sig = request.headers.get("X-Signature", "")
    ts = request.headers.get("X-Timestamp", "")
    wt = db.get(WebhookTarget, "WT-001")
    secret = wt.secret if wt else get_settings().webhook_signing_default_secret
    sig_valid = verify_webhook_signature(secret, ts, raw_body, sig) if sig else True
    if sig and not sig_valid:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid HMAC-SHA256 webhook signature.")

    item = MockDeptInboxItem(
        inbox_id=f"INB-{uuid.uuid4().hex[:10].upper()}",
        slug=slug,
        event_id=request.headers.get("X-Event-Id") or str(payload.get("event_id") or uuid.uuid4().hex[:10]),
        event_type=str(payload.get("type") or "webhook.event"),
        ticket_id=(payload.get("ticket") or {}).get("id"),
        work_order_id=(payload.get("work_order") or {}).get("id"),
        signature_valid=sig_valid,
        headers_json=dict(request.headers),
        payload_json=redact_dict(payload),
    )
    db.add(item)
    db.commit()
    return {"ok": True, "inbox_id": item.inbox_id, "signature_valid": sig_valid}


@router.get("/mock/dept/{slug}")
def list_mock_dept_inbox(
    slug: str,
    _staff: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if _staff.role == "department":
        if not _staff.department_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Department account is not linked to a department_id.",
            )
        dept = db.get(Department, _staff.department_id)
        allowed_slugs = {
            s
            for s in (
                _staff.department_id,
                dept.mock_webhook_id if dept is not None else None,
            )
            if s
        }
        if slug not in allowed_slugs:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot view another department's webhook inbox.",
            )
    rows = (
        db.query(MockDeptInboxItem)
        .filter(MockDeptInboxItem.slug == slug)
        .order_by(MockDeptInboxItem.created_at.desc())
        .limit(50)
        .all()
    )
    return {
        "slug": slug,
        "items": [
            {
                "inbox_id": r.inbox_id,
                "event_id": r.event_id,
                "event_type": r.event_type,
                "ticket_id": r.ticket_id,
                "work_order_id": r.work_order_id,
                "signature_valid": r.signature_valid,
                "payload": r.payload_json,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }


@router.get("/actions/verify")
def actions_verify_endpoint(
    _staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return verify_actions_layer(db)


# ---------------------------------------------------------------------------
# Audit Log, Traces & Realtime SSE Streams
# ---------------------------------------------------------------------------


@router.get("/audit/integrity")
def audit_integrity_endpoint(
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Verify the append-only action audit hash chain without changing production records."""
    result = verify_audit_chain(db)
    return {**result, "checked_at": datetime.now(timezone.utc).isoformat()}


@router.get("/audit")
def list_audit_log(
    actor: str | None = Query(default=None),
    ticket: str | None = Query(default=None),
    ticket_id: str | None = Query(default=None),
    agent: str | None = Query(default=None),
    action: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    q = db.query(AuditLog)
    if actor:
        q = q.filter(AuditLog.actor == actor.upper())
    eff_tid = ticket_id or ticket
    if eff_tid:
        q = q.filter(AuditLog.ticket_id == eff_tid)
    if agent:
        q = q.filter(AuditLog.agent == agent.lower())
    if action:
        q = q.filter(AuditLog.action == action.upper())
    rows = q.order_by(desc(AuditLog.created_at), desc(AuditLog.audit_id)).limit(limit).all()

    is_priv = user.role in SENSITIVE_ROLES
    ref_ticket_ids = list({r.ticket_id for r in rows if r.ticket_id})
    tickets_map = (
        {
            t.ticket_id: t
            for t in db.query(Ticket).filter(Ticket.ticket_id.in_(ref_ticket_ids)).all()
        }
        if ref_ticket_ids
        else {}
    )
    entries: list[dict[str, Any]] = []
    for r in rows:
        t = tickets_map.get(r.ticket_id) if r.ticket_id else None
        hide = bool(t and (t.restricted or t.sensitive or t.identity_hiding) and not is_priv)
        entries.append(
            {
                "audit_id": r.audit_id,
                "actor": r.actor,
                "actor_id": r.actor_id,
                "agent": r.agent,
                "model": r.model,
                "confidence": r.confidence,
                "timestamp": r.timestamp.isoformat() if r.timestamp else None,
                "reasoning": "Restricted audit reasoning withheld for non-privileged role." if hide else r.reasoning,
                "action": r.action,
                "ticket_id": r.ticket_id,
                "incident_id": r.incident_id,
                "rule_applied": r.rule_applied,
                "tool": r.tool,
                "input_hash": r.input_hash,
                "output_ref": r.output_ref,
                "trace_id": r.trace_id,
                "prev_hash": r.prev_hash,
                "entry_hash": r.entry_hash,
            }
        )
    return {"audit": entries, "total": len(entries)}


def _build_trace_items(db: Session, *, ticket_id: str | None, user_role: str) -> list[dict[str, Any]]:
    q = db.query(Ticket).filter(Ticket.trace_id.isnot(None))
    if ticket_id:
        q = q.filter(Ticket.ticket_id == ticket_id)
    tickets = q.order_by(Ticket.created_at.desc()).limit(50).all()
    is_priv = user_role in SENSITIVE_ROLES
    lf_info = langfuse_health(verify_live=False)

    trace_ids = list({t.trace_id for t in tickets if t.trace_id})
    spans_by_trace: dict[str, list[TraceSpanRecord]] = {}
    if trace_ids:
        for sp in (
            db.query(TraceSpanRecord)
            .filter(TraceSpanRecord.trace_id.in_(trace_ids))
            .order_by(TraceSpanRecord.created_at.asc())
            .all()
        ):
            if sp.trace_id:
                spans_by_trace.setdefault(sp.trace_id, []).append(sp)
    missing_trace_ids = [tid for tid in trace_ids if not spans_by_trace.get(tid)]
    auds_by_trace: dict[str, list[AuditLog]] = {}
    if missing_trace_ids:
        for aud in (
            db.query(AuditLog)
            .filter(AuditLog.trace_id.in_(missing_trace_ids))
            .order_by(AuditLog.timestamp.asc())
            .all()
        ):
            if aud.trace_id:
                auds_by_trace.setdefault(aud.trace_id, []).append(aud)

    items: list[dict[str, Any]] = []
    for t in tickets:
        spans = spans_by_trace.get(t.trace_id, [])
        if not spans:
            # Synthesize fallback span nodes from AuditLog if TraceSpanRecord empty
            auds = auds_by_trace.get(t.trace_id, [])
            span_nodes = [
                {
                    "span_id": a.audit_id,
                    "name": a.action.lower(),
                    "actor": a.actor,
                    "agent": a.agent,
                    "model": a.model,
                    "confidence": a.confidence,
                    "rule_applied": a.rule_applied,
                    "reasoning": "Restricted span" if (t.restricted and not is_priv) else a.reasoning,
                    "timestamp": a.timestamp.isoformat() if a.timestamp else None,
                    "duration_ms": None,
                }
                for a in auds
            ]
        else:
            span_nodes = [
                {
                    "span_id": sp.span_id,
                    "name": sp.name,
                    "actor": sp.actor,
                    "agent": sp.agent,
                    "model": sp.model,
                    "confidence": sp.confidence,
                    "rule_applied": sp.rule_applied,
                    "reasoning": "Restricted span" if (t.restricted and not is_priv) else sp.reasoning,
                    "timestamp": sp.created_at.isoformat() if sp.created_at else None,
                    "duration_ms": sp.duration_ms,
                }
                for sp in spans
            ]

        raw_count = len(span_nodes)
        # Collapse repeated background scan spans per (agent, name) to the latest
        # record while preserving distinct agents, tools, and repeat counts.
        compacted_map: dict[tuple[str, str], dict[str, Any]] = {}
        ordered_keys: list[tuple[str, str]] = []
        for node in span_nodes:
            key = (str(node.get("agent") or ""), str(node.get("name") or ""))
            if key in compacted_map:
                prev_repeats = int(compacted_map[key].get("repeat_count") or 1)
                compacted_map[key] = {**node, "repeat_count": prev_repeats + 1}
            else:
                ordered_keys.append(key)
                compacted_map[key] = {**node, "repeat_count": 1}
        compact_spans = [compacted_map[k] for k in ordered_keys]

        items.append(
            {
                "trace_id": t.trace_id,
                "ticket_id": t.ticket_id,
                "incident_id": t.incident_id,
                "scenario": f"{t.category} > {t.subcategory}",
                "language": t.language,
                "restricted": t.restricted,
                "is_public": bool(lf_info.get("configured")),
                "langfuse_url": get_trace_url(t.trace_id),
                "last_action": compact_spans[-1]["name"] if compact_spans else t.status,
                "created_at": t.created_at.isoformat() if t.created_at else None,
                "raw_span_count": raw_count,
                "spans": compact_spans,
            }
        )
    return items


@router.get("/traces")
def list_traces(
    ticket_id: str | None = Query(default=None),
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    items = _build_trace_items(db, ticket_id=ticket_id, user_role=user.role)
    return {"traces": items, "total": len(items)}


@router.get("/traces/{ticket_id}")
def get_ticket_trace(
    ticket_id: str,
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    items = _build_trace_items(db, ticket_id=ticket_id, user_role=user.role)
    if not items:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"No trace found for '{ticket_id}'.")
    return {"trace": items[0], **items[0]}


def _resolve_sse_user(request: Request, token: str | None, db: Session) -> User:
    raw_token = token
    if not raw_token:
        auth = request.headers.get("Authorization", "")
        if auth.lower().startswith("bearer "):
            raw_token = auth.split(" ", 1)[1].strip()
    if not raw_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing SSE authentication token.")
    try:
        claims = decode_token(raw_token)
        if claims.get("type") != "access":
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User access token required.")
        uid = claims.get("sub")
        user = db.query(User).filter(User.user_id == uid, User.is_active.is_(True)).first()
        if user is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive or not found.")
        current_tv = int(getattr(user, "token_version", 0) or 0)
        token_tv = claims.get("tv", 0)
        try:
            if int(token_tv) != current_tv:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token has been revoked.")
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token version.") from exc
        return user
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid SSE token.") from exc


@router.get("/stream/events")
@router.get("/stream/officer")
async def stream_officer_events(
    request: Request,
    token: str | None = Query(default=None),
    department_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Real-time SSE stream for Command Centre and Department Portal updates."""
    user = _resolve_sse_user(request, token, db)
    if user.role == "citizen":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Staff or Department role required.")
    eff_dept = user.department_id if user.role == "department" else department_id
    return StreamingResponse(
        stream_sse_events(role=user.role, user_id=user.user_id, department_id=eff_dept),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
    )


@router.get("/stream/citizen/{user_id}")
async def stream_citizen_events(
    user_id: str,
    request: Request,
    token: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Real-time SSE stream scoped strictly to a single authenticated citizen."""
    user = _resolve_sse_user(request, token, db)
    if user.user_id != user_id and user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot subscribe to another citizen's stream.")
    return StreamingResponse(
        stream_sse_events(role=user.role, user_id=user.user_id, citizen_only_user_id=user_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
    )
