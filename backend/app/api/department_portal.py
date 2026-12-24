"""Department Command Centre API Router (strict server-side department isolation & masking)."""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.operations import _serialize_workorder_item
from app.core.database import get_db
from app.core.rbac import SENSITIVE_ROLES, require_department_or_staff
from app.db.models import (
    Alert,
    ApprovalRequest,
    Attachment,
    BottleneckReport,
    CategoryMaster,
    Department,
    Incident,
    IncidentMember,
    PolicyDecision,
    RiskAssessment,
    Ticket,
    TicketTimeline,
    ToolCall,
    User,
    WorkOrder,
)

router = APIRouter(prefix="/api/department", tags=["department-portal"])

_RESOLVED_TICKET_STATUSES = frozenset({"RESOLVED", "CLOSED", "AUTO_RESOLVED", "COMPLETED"})
_IN_PROGRESS_TICKET_STATUSES = frozenset({"IN_PROGRESS", "ACCEPTED", "ASSIGNED", "FIELD_WORK", "WORK_ORDER_CREATED"})
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _resolve_department_id(user: User, requested_department_id: str | None) -> str:
    """Resolve and strictly authorize the target department_id for the caller."""
    if user.role == "department":
        if not user.department_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Department account is not linked to a department_id.",
            )
        if requested_department_id and requested_department_id != user.department_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot access another department's workspace.",
            )
        return user.department_id

    if requested_department_id:
        return requested_department_id
    if user.department_id:
        return user.department_id
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="department_id query parameter is required for cross-department staff accounts.",
    )


def _is_ticket_resolved(t: Ticket) -> bool:
    return (t.status or "").upper() in _RESOLVED_TICKET_STATUSES or t.resolved_at is not None


def _is_ticket_restricted(t: Ticket) -> bool:
    return bool(t.restricted or t.sensitive or t.identity_hiding)


def _area_label(t: Ticket, caller_role: str) -> str:
    if _is_ticket_restricted(t) and t.identity_hiding and caller_role not in SENSITIVE_ROLES:
        return "Protected Area"
    loc = (t.broad_location_locality or "").strip()
    taluka = (t.broad_location_taluka or "").strip()
    raw_loc = (t.location or "").strip()
    if loc and taluka and loc.lower() != taluka.lower():
        return f"{loc}, {taluka}"
    return loc or raw_loc or taluka or "Unspecified Area"


def _mask_ticket_summary(t: Ticket, caller_role: str) -> str:
    if _is_ticket_restricted(t) and caller_role == "officer":
        return "[RESTRICTED CASE — Sensitive Cell access required]"
    if _is_ticket_restricted(t) and caller_role == "department":
        return f"[Confidential {t.category} Referral — Identity Protected]"
    return (t.summary_en or t.description_scrubbed or "").strip() or "No summary provided"


def _mask_ticket_location(t: Ticket, caller_role: str) -> dict[str, Any]:
    restricted = _is_ticket_restricted(t)
    hide_loc = restricted and (caller_role == "officer" or (caller_role == "department" and bool(t.identity_hiding)))
    if hide_loc:
        return {
            "location": "Restricted" if caller_role == "officer" else "Protected Area",
            "locality": None,
            "taluka": None,
            "location_id": "RESTRICTED" if caller_role == "officer" else "PROTECTED",
            "latitude": None,
            "longitude": None,
        }
    return {
        "location": (t.location or "").strip(),
        "locality": (t.broad_location_locality or "").strip() or None,
        "taluka": (t.broad_location_taluka or "").strip() or None,
        "location_id": (t.location_id or "").strip() or "UNKNOWN",
        "latitude": t.latitude,
        "longitude": t.longitude,
    }


def _csv_safe(value: Any) -> str:
    text = "" if value is None else str(value)
    if text.startswith(_FORMULA_PREFIXES):
        return "'" + text
    return text


def _sla_bucket(t: Ticket, now: datetime) -> str:
    if _is_ticket_resolved(t):
        resolved_dt = _as_utc(t.resolved_at or t.closed_at)
        deadline_dt = _as_utc(t.sla_deadline)
        if resolved_dt and deadline_dt and resolved_dt > deadline_dt:
            return "overdue"
        return "within_sla"
    deadline = _as_utc(t.sla_deadline)
    if not deadline:
        return "within_sla"
    diff_seconds = (deadline - now).total_seconds()
    if diff_seconds < 0:
        return "overdue"
    if diff_seconds <= 86_400:
        return "at_risk"
    return "within_sla"


def _load_dept_tickets(
    db: Session,
    dept_id: str,
    cutoff: datetime | None,
) -> list[Ticket]:
    q = db.query(Ticket).filter(Ticket.department_id == dept_id)
    if cutoff is not None:
        q = q.filter(Ticket.created_at >= cutoff)
    return q.order_by(Ticket.created_at.desc()).all()


def _latest_by_ticket(rows: list[Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for row in rows:
        tid = getattr(row, "ticket_id", None)
        if tid and tid not in out:
            out[tid] = row
    return out


# ---------------------------------------------------------------------------
# 1. GET /api/department/context
# ---------------------------------------------------------------------------


@router.get("/context")
def get_department_context(
    department_id: str | None = Query(default=None),
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return authoritative department profile, categories, officers, permissions, and SLA policy."""
    dept_id = _resolve_department_id(user, department_id)
    dept = db.get(Department, dept_id)
    if dept is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Department '{dept_id}' not found.")

    cat_rows = (
        db.query(CategoryMaster)
        .filter(CategoryMaster.responsible_department_id == dept_id)
        .order_by(CategoryMaster.category.asc(), CategoryMaster.subcategory.asc())
        .all()
    )
    categories = [
        {
            "category_id": c.category_id,
            "category": c.category,
            "subcategory": c.subcategory,
            "default_assignee": c.default_assignee,
            "sla_days": c.sla_days,
            "sensitive": bool(c.sensitive),
            "identity_hiding": bool(c.identity_hiding),
            "default_priority": c.default_priority,
            "auto_resolution_allowed": bool(c.auto_resolution_allowed),
            "policy_note": c.policy_note,
        }
        for c in cat_rows
    ]

    officer_rows = (
        db.query(User)
        .filter(User.department_id == dept_id, User.is_active.is_(True))
        .order_by(User.full_name.asc())
        .all()
    )
    officers = [
        {
            "user_id": o.user_id,
            "full_name": o.full_name,
            "email": o.email,
            "role": o.role,
        }
        for o in officer_rows
    ]

    sla_values = [c.sla_days for c in cat_rows if c.sla_days is not None]
    sla_policy = {
        "min_days": min(sla_values) if sla_values else None,
        "max_days": max(sla_values) if sla_values else None,
        "avg_days": round(sum(sla_values) / len(sla_values), 1) if sla_values else None,
        "at_risk_window_hours": 24,
        "sensitive_categories_count": sum(1 for c in cat_rows if c.sensitive),
        "auto_resolution_allowed_count": sum(1 for c in cat_rows if c.auto_resolution_allowed),
    }

    permissions = {
        "can_manage_workorders": True,
        "can_update_department_email": user.role in {"department", "admin", "supervisor"},
        "can_export_csv": True,
        "can_view_sensitive_identity": user.role in SENSITIVE_ROLES,
        "cross_department_access": user.role != "department",
    }

    return {
        "department": {
            "department_id": dept.department_id,
            "department_name": dept.department_name,
            "service_scope": dept.service_scope,
            "jurisdiction_type": dept.jurisdiction_type,
            "jurisdiction_mapping": dept.jurisdiction_mapping,
            "jurisdictions": list(dept.jurisdictions_json or []),
            "contact_email": dept.contact_email,
            "contact_channel": dept.contact_channel,
            "mock_webhook_id": dept.mock_webhook_id,
            "working_hours": dept.working_hours,
            "is_active": bool(dept.is_active),
        },
        "categories": categories,
        "officers": officers,
        "permissions": permissions,
        "sla_policy": sla_policy,
    }


# ---------------------------------------------------------------------------
# 2. GET /api/department/dashboard?days=7
# ---------------------------------------------------------------------------


@router.get("/dashboard")
def get_department_dashboard(
    days: int = Query(default=7, ge=1, le=365),
    department_id: str | None = Query(default=None),
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return real-time department KPIs, trends, breakdowns, sensitive stats, and 6-agent AI summary."""
    dept_id = _resolve_department_id(user, department_id)
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    prev_cutoff = cutoff - timedelta(days=days)

    tickets = _load_dept_tickets(db, dept_id, cutoff)
    all_time_tickets_count = int(
        db.query(func.count(Ticket.ticket_id)).filter(Ticket.department_id == dept_id).scalar() or 0
    )
    prev_tickets = (
        db.query(Ticket)
        .filter(Ticket.department_id == dept_id, Ticket.created_at >= prev_cutoff, Ticket.created_at < cutoff)
        .all()
    )
    ticket_ids = [t.ticket_id for t in tickets]

    # Work orders scoped to dept
    wo_rows = db.query(WorkOrder).filter(WorkOrder.department_id == dept_id).all()
    wo_ongoing = sum(1 for w in wo_rows if (w.status or "").upper() in {"ACCEPTED", "IN_PROGRESS", "DISPUTED", "REOPENED"})
    wo_pending = sum(1 for w in wo_rows if (w.status or "").upper() in {"CREATED", "OPEN", "PENDING", "ASSIGNED"})
    wo_completed = sum(1 for w in wo_rows if (w.status or "").upper() in {"RESOLVED", "COMPLETED"})

    # Incidents scoped to dept
    inc_rows = db.query(Incident).filter(Incident.department_id == dept_id).all()
    grouped_incidents = [inc for inc in inc_rows if (inc.member_count or 0) > 1]
    grouped_reports_count = sum(int(inc.member_count or 0) for inc in grouped_incidents)
    chronic_incidents_count = sum(1 for inc in inc_rows if inc.is_chronic)

    # KPI computation over selected window
    total_count = len(tickets)
    in_progress_count = 0
    resolved_count = 0
    within_sla = 0
    at_risk_count = 0
    overdue_count = 0
    sensitive_count = 0
    high_priority_count = 0
    disputed_count = 0
    resolution_hours: list[float] = []

    for t in tickets:
        resolved = _is_ticket_resolved(t)
        if resolved:
            resolved_count += 1
            created_dt = _as_utc(t.created_at)
            done_dt = _as_utc(t.resolved_at or t.closed_at)
            if created_dt and done_dt and done_dt >= created_dt:
                resolution_hours.append((done_dt - created_dt).total_seconds() / 3600.0)
        elif (t.status or "").upper() in _IN_PROGRESS_TICKET_STATUSES:
            in_progress_count += 1

        bucket = _sla_bucket(t, now)
        if bucket == "within_sla":
            within_sla += 1
        elif bucket == "at_risk":
            at_risk_count += 1
        else:
            overdue_count += 1

        if _is_ticket_restricted(t):
            sensitive_count += 1
        if (t.priority_band or "").upper() in {"HIGH", "CRITICAL"}:
            high_priority_count += 1
        if t.was_disputed or (t.status or "").upper() in {"DISPUTED", "REOPENED"}:
            disputed_count += 1

    prev_total = len(prev_tickets)
    prev_resolved = sum(1 for t in prev_tickets if _is_ticket_resolved(t))
    avg_resolution_hours = round(sum(resolution_hours) / len(resolution_hours), 1) if resolution_hours else None
    sla_on_time_pct = round((within_sla / total_count) * 100.0, 1) if total_count > 0 else 0.0

    # Daily trend (Received vs Resolved)
    trend_map: dict[str, dict[str, Any]] = {}
    day_count = min(days, 30) if days <= 30 else 30
    step_start = (now - timedelta(days=day_count - 1)).date()
    for i in range(day_count):
        d = step_start + timedelta(days=i)
        iso = d.isoformat()
        trend_map[iso] = {"date": iso, "label": d.strftime("%d %b"), "received": 0, "resolved": 0}
    for t in tickets:
        c_dt = _as_utc(t.created_at)
        if c_dt:
            iso = c_dt.date().isoformat()
            if iso in trend_map:
                trend_map[iso]["received"] += 1
        r_dt = _as_utc(t.resolved_at or t.closed_at)
        if r_dt:
            iso = r_dt.date().isoformat()
            if iso in trend_map:
                trend_map[iso]["resolved"] += 1

    # Category & Subcategory breakdown
    cat_counts: dict[tuple[str, str], int] = defaultdict(int)
    for t in tickets:
        cat_counts[(t.category or "General", t.subcategory or "Other")] += 1
    category_breakdown = [
        {
            "category": cat,
            "subcategory": sub,
            "count": count,
            "pct": round((count / total_count) * 100.0, 1) if total_count else 0.0,
        }
        for (cat, sub), count in sorted(cat_counts.items(), key=lambda item: (-item[1], item[0][0], item[0][1]))
    ]

    # Area breakdown + previous period comparison
    prev_area_counts: dict[str, int] = defaultdict(int)
    for t in prev_tickets:
        prev_area_counts[_area_label(t, user.role)] += 1
    curr_area_counts: dict[str, int] = defaultdict(int)
    curr_area_open: dict[str, int] = defaultdict(int)
    curr_area_overdue: dict[str, int] = defaultdict(int)
    for t in tickets:
        area = _area_label(t, user.role)
        curr_area_counts[area] += 1
        if not _is_ticket_resolved(t):
            curr_area_open[area] += 1
        if _sla_bucket(t, now) == "overdue":
            curr_area_overdue[area] += 1
    area_breakdown = [
        {
            "area": area,
            "count": count,
            "open_count": curr_area_open[area],
            "overdue_count": curr_area_overdue[area],
            "prev_count": prev_area_counts[area],
            "delta": count - prev_area_counts[area],
        }
        for area, count in sorted(curr_area_counts.items(), key=lambda item: (-item[1], item[0]))
    ]

    # Sensitive breakdown
    sensitive_high_priority = sum(
        1 for t in tickets if _is_ticket_restricted(t) and (t.priority_band or "").upper() in {"HIGH", "CRITICAL"}
    )
    sensitive_escalated = sum(
        1 for t in tickets if _is_ticket_restricted(t) and (t.was_disputed or (t.reopen_count or 0) > 0)
    )
    sensitive_identity_hidden = sum(1 for t in tickets if t.identity_hiding)

    # 6-Agent AI summary (live DB records only)
    latest_policies: dict[str, PolicyDecision] = {}
    latest_risks: dict[str, RiskAssessment] = {}
    alerts_open_count = 0
    tool_calls_count = 0
    approvals_pending_count = 0
    if ticket_ids:
        pol_rank = func.row_number().over(
            partition_by=PolicyDecision.ticket_id,
            order_by=(PolicyDecision.created_at.desc(), PolicyDecision.decision_id.desc()),
        )
        pol_sub = (
            db.query(PolicyDecision.decision_id.label("record_id"), pol_rank.label("rn"))
            .filter(PolicyDecision.ticket_id.in_(ticket_ids))
            .subquery()
        )
        pol_rows = (
            db.query(PolicyDecision)
            .join(pol_sub, PolicyDecision.decision_id == pol_sub.c.record_id)
            .filter(pol_sub.c.rn == 1)
            .all()
        )
        latest_policies = {row.ticket_id: row for row in pol_rows}

        rsk_rank = func.row_number().over(
            partition_by=RiskAssessment.ticket_id,
            order_by=(RiskAssessment.created_at.desc(), RiskAssessment.assessment_id.desc()),
        )
        rsk_sub = (
            db.query(RiskAssessment.assessment_id.label("record_id"), rsk_rank.label("rn"))
            .filter(RiskAssessment.ticket_id.in_(ticket_ids))
            .subquery()
        )
        risk_rows = (
            db.query(RiskAssessment)
            .join(rsk_sub, RiskAssessment.assessment_id == rsk_sub.c.record_id)
            .filter(rsk_sub.c.rn == 1)
            .all()
        )
        latest_risks = {row.ticket_id: row for row in risk_rows}
        alerts_open_count = (
            db.query(func.count(Alert.alert_id))
            .filter(Alert.ticket_id.in_(ticket_ids), Alert.state == "OPEN")
            .scalar()
            or 0
        )
        tool_calls_count = (
            db.query(func.count(ToolCall.call_id))
            .filter(ToolCall.ticket_id.in_(ticket_ids))
            .scalar()
            or 0
        )
        approvals_pending_count = (
            db.query(func.count(ApprovalRequest.approval_id))
            .filter(ApprovalRequest.ticket_id.in_(ticket_ids), ApprovalRequest.status == "PENDING")
            .scalar()
            or 0
        )

    decision_counts: dict[str, int] = defaultdict(int)
    rag_precedents_linked = 0
    conf_values: list[float] = []
    for pd in latest_policies.values():
        decision_counts[(pd.decision or "UNKNOWN").upper()] += 1
        if pd.retrieved_cases_json:
            rag_precedents_linked += 1
        if pd.confidence_final is not None:
            conf_values.append(float(pd.confidence_final))

    risk_band_counts: dict[str, int] = defaultdict(int)
    for ra in latest_risks.values():
        risk_band_counts[(ra.band or "UNKNOWN").upper()] += 1

    latest_bottleneck = (
        db.query(BottleneckReport)
        .order_by(BottleneckReport.created_at.desc())
        .first()
    )
    bottleneck_insights: list[dict[str, Any]] = []
    if latest_bottleneck and isinstance(latest_bottleneck.insights_json, list):
        dept_obj = db.get(Department, dept_id)
        dept_name_low = (dept_obj.department_name if dept_obj else "").lower()
        for item in latest_bottleneck.insights_json:
            if not isinstance(item, dict):
                continue
            item_dept = str(item.get("department_id") or item.get("department") or "").lower()
            if not item_dept or item_dept == dept_id.lower() or (dept_name_low and dept_name_low in item_dept):
                bottleneck_insights.append(item)

    return {
        "department_id": dept_id,
        "days": days,
        "all_time_tickets": all_time_tickets_count,
        "kpis": {
            "total": total_count,
            "prev_total": prev_total,
            "in_progress": in_progress_count,
            "resolved": resolved_count,
            "prev_resolved": prev_resolved,
            "within_sla": within_sla,
            "at_risk": at_risk_count,
            "overdue": overdue_count,
            "sla_on_time_pct": sla_on_time_pct,
            "avg_resolution_hours": avg_resolution_hours,
            "grouped_incidents": len(grouped_incidents),
            "grouped_reports": grouped_reports_count,
            "chronic_incidents": chronic_incidents_count,
            "sensitive": sensitive_count,
            "high_priority": high_priority_count,
            "disputed": disputed_count,
            "workorders_pending": wo_pending,
            "workorders_ongoing": wo_ongoing,
            "workorders_completed": wo_completed,
            "workorders_total": len(wo_rows),
        },
        "trend": list(trend_map.values()),
        "category_breakdown": category_breakdown,
        "area_breakdown": area_breakdown,
        "sensitive_summary": {
            "total": sensitive_count,
            "high_priority": sensitive_high_priority,
            "citizen_escalated": sensitive_escalated,
            "identity_protected": sensitive_identity_hidden,
        },
        "ai_insights": {
            "intake_classified": total_count,
            "avg_confidence": round(sum(conf_values) / len(conf_values), 2) if conf_values else None,
            "policy_decisions": dict(decision_counts),
            "rag_precedents_tickets": rag_precedents_linked,
            "dedup_grouped_incidents": len(grouped_incidents),
            "dedup_linked_reports": grouped_reports_count,
            "risk_assessments_count": len(latest_risks),
            "risk_bands": dict(risk_band_counts),
            "open_alerts": int(alerts_open_count),
            "tool_calls_count": int(tool_calls_count),
            "pending_approvals": int(approvals_pending_count),
            "bottleneck_report": (
                {
                    "report_id": latest_bottleneck.report_id,
                    "period": latest_bottleneck.period,
                    "model": latest_bottleneck.model,
                    "created_at": latest_bottleneck.created_at.isoformat() if latest_bottleneck.created_at else None,
                    "insights": bottleneck_insights[:6],
                }
                if latest_bottleneck
                else None
            ),
        },
    }


# ---------------------------------------------------------------------------
# 3. GET /api/department/grievances/{ticket_id}/detail
# ---------------------------------------------------------------------------


@router.get("/grievances/{ticket_id}/detail")
def get_department_grievance_detail(
    ticket_id: str,
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return full case details, timeline, incident cluster, policy, risk, RAG precedents, and attachments."""
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Ticket '{ticket_id}' not found.")

    if user.role == "department" and ticket.department_id != user.department_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot inspect another department's grievance.",
        )

    restricted = _is_ticket_restricted(ticket)
    hide_details = restricted and user.role == "officer"
    hide_loc = restricted and (user.role == "officer" or (user.role == "department" and bool(ticket.identity_hiding)))

    wo = (
        db.query(WorkOrder)
        .filter(WorkOrder.ticket_id == ticket.ticket_id)
        .order_by(WorkOrder.created_at.desc())
        .first()
    )
    workorder_out = _serialize_workorder_item(db, wo, user.role) if wo is not None else None

    loc_info = _mask_ticket_location(ticket, user.role)
    ticket_out = {
        "ticket_id": ticket.ticket_id,
        "incident_id": ticket.incident_id,
        "category_id": ticket.category_id,
        "category": ticket.category,
        "subcategory": ticket.subcategory,
        "department_id": ticket.department_id,
        "department": ticket.department,
        "assignee_id": ticket.assignee_id,
        "status": ticket.status,
        "urgency": ticket.urgency,
        "priority_score": ticket.priority_score,
        "priority_band": ticket.priority_band,
        "priority_factors": {} if hide_details else (ticket.priority_factors_json or {}),
        "summary_en": _mask_ticket_summary(ticket, user.role),
        "description_scrubbed": None if restricted else ticket.description_scrubbed,
        "language": ticket.language,
        **loc_info,
        "citizen_pseudonym": (
            "RESTRICTED"
            if hide_details
            else ("ANON-PROTECTED" if (restricted and ticket.identity_hiding and user.role == "department") else ticket.citizen_pseudonym)
        ),
        "sentiment": {} if hide_details else (ticket.sentiment_json or {}),
        "sensitive": bool(ticket.sensitive),
        "identity_hiding": bool(ticket.identity_hiding),
        "restricted": restricted,
        "sla_days": ticket.sla_days,
        "sla_deadline": ticket.sla_deadline.isoformat() if ticket.sla_deadline else None,
        "was_disputed": bool(ticket.was_disputed),
        "reopen_count": int(ticket.reopen_count or 0),
        "resolution_text": None if hide_details else ticket.resolution_text,
        "resolved_at": ticket.resolved_at.isoformat() if ticket.resolved_at else None,
        "closed_at": ticket.closed_at.isoformat() if ticket.closed_at else None,
        "created_at": ticket.created_at.isoformat() if ticket.created_at else None,
        "updated_at": ticket.updated_at.isoformat() if ticket.updated_at else None,
    }

    tl_rows = (
        db.query(TicketTimeline)
        .filter(TicketTimeline.ticket_id == ticket.ticket_id)
        .order_by(TicketTimeline.created_at.asc())
        .all()
    )
    timeline_out = [
        {
            "event_id": ev.event_id,
            "event_type": ev.event_type,
            "status_from": ev.status_from,
            "status_to": ev.status_to,
            "actor": ev.actor,
            "actor_role": ev.actor_role,
            "model": ev.model,
            "confidence": ev.confidence,
            "reasoning": "[Redacted for restricted case]" if hide_details else ev.reasoning,
            "created_at": ev.created_at.isoformat() if ev.created_at else None,
        }
        for ev in tl_rows
    ]

    incident_cluster = None
    if ticket.incident_id:
        inc = db.get(Incident, ticket.incident_id)
        if inc is not None:
            members = (
                db.query(IncidentMember)
                .filter(IncidentMember.incident_id == inc.incident_id, IncidentMember.is_active.is_(True))
                .order_by(IncidentMember.linked_at.asc())
                .all()
            )
            incident_cluster = {
                "incident_id": inc.incident_id,
                "root_ticket_id": inc.root_ticket_id,
                "status": inc.status,
                "member_count": int(inc.member_count or len(members)),
                "unique_reporters": int(inc.unique_reporters or 0),
                "priority_score": inc.priority_score,
                "priority_band": inc.priority_band,
                "is_chronic": bool(inc.is_chronic),
                "restricted": bool(inc.restricted),
                "location_label": "Protected Area" if (inc.restricted and user.role not in SENSITIVE_ROLES) else inc.location_label,
                "summary_en": "[Confidential Incident Cluster]" if (inc.restricted and user.role == "officer") else inc.summary_en,
                "first_reported_at": inc.first_reported_at.isoformat() if inc.first_reported_at else None,
                "last_reported_at": inc.last_reported_at.isoformat() if inc.last_reported_at else None,
                "members": [
                    {
                        "ticket_id": m.ticket_id,
                        "link_type": m.link_type,
                        "dup_score": round(float(m.dup_score or 0.0), 2),
                        "linked_at": m.linked_at.isoformat() if m.linked_at else None,
                    }
                    for m in members[:20]
                ],
            }

    pd = (
        db.query(PolicyDecision)
        .filter(PolicyDecision.ticket_id == ticket.ticket_id)
        .order_by(PolicyDecision.created_at.desc())
        .first()
    )
    policy_out = None
    rag_precedents: list[dict[str, Any]] = []
    if pd is not None:
        policy_out = {
            "decision_id": pd.decision_id,
            "decision": pd.decision,
            "rule_applied": pd.rule_applied,
            "rule_text": pd.rule_text,
            "confidence_final": pd.confidence_final,
            "flags": pd.flags_json or {},
            "reasoning": "[Redacted for restricted case]" if hide_details else pd.reasoning,
            "model": pd.model,
            "created_at": pd.created_at.isoformat() if pd.created_at else None,
        }
        if not hide_details and isinstance(pd.retrieved_cases_json, list):
            rag_precedents = [
                c for c in pd.retrieved_cases_json[:6] if isinstance(c, dict)
            ]

    ra = (
        db.query(RiskAssessment)
        .filter(RiskAssessment.ticket_id == ticket.ticket_id)
        .order_by(RiskAssessment.created_at.desc())
        .first()
    )
    risk_out = (
        {
            "assessment_id": ra.assessment_id,
            "risk": ra.risk,
            "band": ra.band,
            "p_base": ra.p_base,
            "p_smooth": ra.p_smooth,
            "data_confidence": ra.data_confidence,
            "sample_size_n": ra.sample_size_n,
            "low_data": bool(ra.low_data),
            "basis_text": ra.basis_text,
            "explanation": ra.explanation,
            "model": ra.model,
            "created_at": ra.created_at.isoformat() if ra.created_at else None,
        }
        if ra is not None
        else None
    )

    attachments_out: list[dict[str, Any]] = []
    if not hide_details and not hide_loc:
        att_rows = (
            db.query(Attachment)
            .filter(Attachment.ticket_id == ticket.ticket_id)
            .order_by(Attachment.created_at.asc())
            .limit(12)
            .all()
        )
        attachments_out = [
            {
                "att_id": a.att_id,
                "url": a.file_uri,
                "thumbnail_url": a.thumbnail_uri,
                "filename": a.filename,
                "content_type": a.content_type,
            }
            for a in att_rows
        ]

    return {
        "ticket": ticket_out,
        "workorder": workorder_out,
        "timeline": timeline_out,
        "incident_cluster": incident_cluster,
        "policy_decision": policy_out,
        "risk_assessment": risk_out,
        "rag_precedents": rag_precedents,
        "attachments": attachments_out,
    }


# ---------------------------------------------------------------------------
# 4. GET /api/department/geo?days=30
# ---------------------------------------------------------------------------


@router.get("/geo")
def get_department_geo(
    days: int = Query(default=30, ge=1, le=365),
    department_id: str | None = Query(default=None),
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return GPS markers (only real non-null coords), honest missing-GPS count, area coverage, and incidents."""
    dept_id = _resolve_department_id(user, department_id)
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    tickets = _load_dept_tickets(db, dept_id, cutoff)

    markers: list[dict[str, Any]] = []
    missing_gps_count = 0
    area_stats: dict[tuple[str, str, str], dict[str, Any]] = {}
    taluka_stats: dict[str, dict[str, Any]] = {}
    ticket_loc_by_incident: dict[str, tuple[str | None, str | None]] = {}

    for t in tickets:
        restricted = _is_ticket_restricted(t)
        hide_loc = restricted and (user.role == "officer" or (user.role == "department" and bool(t.identity_hiding)))
        if hide_loc:
            taluka_label = "Protected Area"
            locality_label = "Protected Area"
            location_label = "Protected Area"
            area = "Protected Area"
        else:
            taluka_label = (t.broad_location_taluka or "").strip()
            locality_label = (t.broad_location_locality or "").strip()
            location_label = (t.location or "").strip()
            area = _area_label(t, user.role)

        if t.incident_id and t.incident_id not in ticket_loc_by_incident:
            ticket_loc_by_incident[t.incident_id] = (
                taluka_label or None,
                locality_label or None,
            )

        taluka_key = taluka_label or "Unspecified Taluka"
        t_stat = taluka_stats.setdefault(
            taluka_key,
            {
                "taluka": taluka_key,
                "total": 0,
                "open": 0,
                "at_risk": 0,
                "overdue": 0,
                "with_gps": 0,
                "localities": [],
                "ticket_ids": [],
            },
        )
        t_stat["total"] += 1
        t_stat["ticket_ids"].append(t.ticket_id)
        if locality_label and locality_label not in t_stat["localities"]:
            t_stat["localities"].append(locality_label)

        area_key = (taluka_label, locality_label, location_label)
        stat = area_stats.setdefault(
            area_key,
            {
                "area": area,
                "taluka": taluka_label or None,
                "locality": locality_label or None,
                "location": location_label or None,
                "total": 0,
                "open": 0,
                "at_risk": 0,
                "overdue": 0,
                "with_gps": 0,
                "ticket_ids": [],
            },
        )
        stat["total"] += 1
        stat["ticket_ids"].append(t.ticket_id)
        if not _is_ticket_resolved(t):
            stat["open"] += 1
            t_stat["open"] += 1
        bucket = _sla_bucket(t, now)
        if bucket == "at_risk":
            stat["at_risk"] += 1
            t_stat["at_risk"] += 1
        elif bucket == "overdue":
            stat["overdue"] += 1
            t_stat["overdue"] += 1

        if not hide_loc and t.latitude is not None and t.longitude is not None:
            stat["with_gps"] += 1
            t_stat["with_gps"] += 1
            markers.append(
                {
                    "ticket_id": t.ticket_id,
                    "incident_id": t.incident_id,
                    "category": t.category,
                    "subcategory": t.subcategory,
                    "summary_en": _mask_ticket_summary(t, user.role),
                    "location": location_label or area,
                    "taluka": taluka_label or None,
                    "locality": locality_label or None,
                    "latitude": float(t.latitude),
                    "longitude": float(t.longitude),
                    "priority_band": t.priority_band,
                    "priority_score": t.priority_score,
                    "status": t.status,
                    "sla_bucket": bucket,
                    "restricted": restricted,
                }
            )
        else:
            missing_gps_count += 1

    incidents = (
        db.query(Incident)
        .filter(Incident.department_id == dept_id)
        .order_by(Incident.member_count.desc(), Incident.last_reported_at.desc())
        .limit(50)
        .all()
    )
    grouped_incidents = []
    for inc in incidents:
        inc_hidden = bool(inc.restricted and user.role not in SENSITIVE_ROLES)
        t_pair = ticket_loc_by_incident.get(inc.incident_id, (None, None))
        grouped_incidents.append(
            {
                "incident_id": inc.incident_id,
                "category": inc.category,
                "subcategory": inc.subcategory,
                "location_label": "Protected Area" if inc_hidden else inc.location_label,
                "taluka": "Protected Area" if inc_hidden else t_pair[0],
                "locality": "Protected Area" if inc_hidden else t_pair[1],
                "latitude": None if inc_hidden else inc.centroid_lat,
                "longitude": None if inc_hidden else inc.centroid_lng,
                "member_count": int(inc.member_count or 1),
                "unique_reporters": int(inc.unique_reporters or 1),
                "priority_band": inc.priority_band,
                "status": inc.status,
                "is_chronic": bool(inc.is_chronic),
                "last_reported_at": inc.last_reported_at.isoformat() if inc.last_reported_at else None,
            }
        )

    wo_rows = db.query(WorkOrder).filter(WorkOrder.department_id == dept_id).all()
    work_orders_summary = {
        "total": len(wo_rows),
        "pending_accept": sum(1 for w in wo_rows if (w.status or "").upper() in {"CREATED", "OPEN", "PENDING", "ASSIGNED"}),
        "in_progress": sum(1 for w in wo_rows if (w.status or "").upper() in {"ACCEPTED", "IN_PROGRESS"}),
        "disputed": sum(1 for w in wo_rows if (w.status or "").upper() in {"DISPUTED", "REOPENED"}),
        "resolved": sum(1 for w in wo_rows if (w.status or "").upper() in {"RESOLVED", "COMPLETED"}),
    }

    return {
        "department_id": dept_id,
        "days": days,
        "markers": markers,
        "missing_gps_count": missing_gps_count,
        "taluka_coverage": sorted(taluka_stats.values(), key=lambda x: (-x["total"], x["taluka"])),
        "area_coverage": sorted(area_stats.values(), key=lambda x: (-x["total"], x["taluka"] or "zzz", x["area"])),
        "grouped_incidents": grouped_incidents,
        "work_orders_summary": work_orders_summary,
    }


# ---------------------------------------------------------------------------
# 5. GET /api/department/export.csv?days=30
# ---------------------------------------------------------------------------


@router.get("/export.csv")
def export_department_csv(
    days: int = Query(default=30, ge=1, le=365),
    department_id: str | None = Query(default=None),
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Export department-scoped grievance report as CSV with formula-injection protection and masking."""
    dept_id = _resolve_department_id(user, department_id)
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    tickets = _load_dept_tickets(db, dept_id, cutoff)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "ticket_id",
            "incident_id",
            "category",
            "subcategory",
            "status",
            "priority_band",
            "priority_score",
            "sla_state",
            "sla_days",
            "area",
            "location",
            "summary",
            "sensitive",
            "disputed",
            "created_at",
            "resolved_at",
        ]
    )
    for t in tickets:
        loc_info = _mask_ticket_location(t, user.role)
        writer.writerow(
            [
                _csv_safe(t.ticket_id),
                _csv_safe(t.incident_id or ""),
                _csv_safe(t.category),
                _csv_safe(t.subcategory),
                _csv_safe(t.status),
                _csv_safe(t.priority_band),
                _csv_safe(t.priority_score),
                _csv_safe(_sla_bucket(t, now)),
                _csv_safe(t.sla_days),
                _csv_safe(_area_label(t, user.role)),
                _csv_safe(loc_info["location"]),
                _csv_safe(_mask_ticket_summary(t, user.role)),
                _csv_safe("yes" if _is_ticket_restricted(t) else "no"),
                _csv_safe("yes" if t.was_disputed else "no"),
                _csv_safe(t.created_at.isoformat() if t.created_at else ""),
                _csv_safe(t.resolved_at.isoformat() if t.resolved_at else ""),
            ]
        )

    csv_bytes = buf.getvalue().encode("utf-8-sig")
    filename = f"voice2fix-{dept_id}-{days}d-report.csv"
    return StreamingResponse(
        io.BytesIO(csv_bytes),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---------------------------------------------------------------------------
# 6. GET /api/department/predictions?window=30
# ---------------------------------------------------------------------------


@router.get("/predictions")
def get_department_predictions(
    window: int = Query(default=30, ge=7, le=90),
    department_id: str | None = Query(default=None),
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return strictly department-isolated SLA breach, recurrence, and expected resolution predictions."""
    from app.agents import predictive

    dept_id = _resolve_department_id(user, department_id)
    eff_window = 7 if window <= 7 else (90 if window >= 60 else 30)
    return predictive.build_predictive_summary(
        db,
        department_id=dept_id,
        window_days=eff_window,
        actor_role=user.role,
    )
