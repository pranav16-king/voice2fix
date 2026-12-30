"""Intelligence API Router: Agent 3 (RAG), Agent 4 (Duplicate/Incidents), Agent 2 (Policy), Agent 5 (Predictive)."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from app.core.mongo_orm import Session

from app.agents import duplicate, policy, predictive, rag
from app.services.policy_snapshot_preview import SnapshotError, preview_case, validate_snapshot
from app.agents.action import execute_tool
from app.core.audit import log_human_audit
from app.core.database import get_db
from app.core.rbac import SENSITIVE_ROLES, get_current_user, require_admin, require_staff
from app.core.redact import redact_text
from app.db.models import (
    Alert,
    Attachment,
    BottleneckReport,
    DedupSuggestion,
    Incident,
    IncidentMember,
    NotificationLedger,
    PolicyConfig,
    PolicyDecision,
    RiskAssessment,
    Ticket,
    User,
)
from seed.run import run_seed

router = APIRouter(prefix="/api", tags=["intelligence"])


# ---------------------------------------------------------------------------
# Agent 3: RAG Case Memory
# ---------------------------------------------------------------------------


class RagRetrieveRequest(BaseModel):
    ticket_id: str | None = None
    query_text: str | None = None
    category_id: str | None = None
    category: str | None = None
    subcategory: str | None = None
    location: str | None = None
    top_k: int = Field(default=5, ge=1, le=20)


class RagSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=20)


@router.post("/rag/retrieve")
def rag_retrieve_endpoint(
    body: RagRetrieveRequest,
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Retrieve top-k historical precedents and synthesis note (unverified evidence only)."""
    ticket = db.get(Ticket, body.ticket_id) if body.ticket_id else None
    if body.ticket_id and ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
    pack = rag.retrieve_evidence(
        db,
        ticket=ticket,
        query_text=body.query_text,
        category_id=body.category_id,
        category=body.category,
        subcategory=body.subcategory,
        location=body.location,
        top_k=body.top_k,
        actor_role=user.role,
    )
    db.commit()
    return pack


@router.post("/rag/index/seed")
def rag_index_seed_endpoint(
    _admin: User = Depends(require_admin),
) -> dict[str, Any]:
    """Re-seed Grievance History into MongoDB Atlas and Qdrant grievances_v1."""
    return run_seed(reset=False, skip_vectors=False)


@router.post("/rag/index/ticket/{ticket_id}")
def rag_index_ticket_endpoint(
    ticket_id: str,
    _staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
    res = rag.index_ticket(db, ticket)
    db.commit()
    return res


@router.post("/rag/index/image/{att_id}")
def rag_index_image_endpoint(
    att_id: str,
    _staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    att = db.get(Attachment, att_id)
    if att is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attachment not found.")
    res = rag.index_attachment(db, att)
    db.commit()
    return res


@router.post("/rag/search")
def rag_search_playground(
    body: RagSearchRequest,
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    pack = rag.retrieve_evidence(
        db,
        query_text=body.query,
        top_k=body.top_k,
        actor_role=user.role,
        log_audit=False,
    )
    return pack


@router.post("/rag/verify")
@router.get("/rag/verify/latest")
def rag_verify_endpoint(
    _staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Run and return V1-V13 Qdrant index health verification report."""
    rep = rag.verify_index(db)
    db.commit()
    return rep


@router.get("/rag/health")
def rag_health_endpoint(db: Session = Depends(get_db)) -> dict[str, Any]:
    from app.services.vector import get_vector_store

    return get_vector_store().status()


# ---------------------------------------------------------------------------
# Agent 4: Duplicate Detection & Master Incidents
# ---------------------------------------------------------------------------


class SplitIncidentRequest(BaseModel):
    ticket_id: str
    reason: str = Field(default="Split by Command Centre officer", min_length=2, max_length=400)


class MergeIncidentRequest(BaseModel):
    source_incident_id: str
    target_incident_id: str
    reason: str = Field(default="Merged duplicate incidents", min_length=2, max_length=400)


class NotifyAllRequest(BaseModel):
    message: str = Field(min_length=2, max_length=600)
    channel: str | None = None


class SuggestionDecisionRequest(BaseModel):
    reason: str = Field(default="", max_length=400)


def _serialize_incident(
    db: Session,
    inc: Incident,
    caller_role: str,
    *,
    preloaded_members: list[IncidentMember] | None = None,
    preloaded_tickets: dict[str, Ticket] | None = None,
) -> dict[str, Any]:
    if preloaded_members is not None:
        members = preloaded_members
    else:
        members = (
            db.query(IncidentMember)
            .filter(IncidentMember.incident_id == inc.incident_id, IncidentMember.is_active.is_(True))
            .order_by(IncidentMember.linked_at.asc())
            .all()
        )
    if preloaded_tickets is not None:
        tickets_map = preloaded_tickets
    else:
        tids = [m.ticket_id for m in members]
        tickets_map = {t.ticket_id: t for t in db.query(Ticket).filter(Ticket.ticket_id.in_(tids)).all()} if tids else {}

    is_restricted = bool(inc.restricted)
    hide_details = is_restricted and caller_role not in SENSITIVE_ROLES

    member_items: list[dict[str, Any]] = []
    for m in members:
        t = tickets_map.get(m.ticket_id)
        member_items.append(
            {
                "ticket_id": m.ticket_id,
                "citizen_pseudonym": "ANON-RESTRICTED" if hide_details else m.reporter_ref,
                "language": t.language if t else "en",
                "link_type": m.link_type,
                "dup_score": m.dup_score,
                "status": t.status if t else "OPEN",
                "summary_en": "[Restricted case]" if hide_details else (t.summary_en if t else ""),
                "created_at": t.created_at.isoformat() if (t and t.created_at) else None,
            }
        )

    return {
        "incident_id": inc.incident_id,
        "root_ticket_id": inc.root_ticket_id,
        "category_id": inc.category_id,
        "category": inc.category,
        "subcategory": "Restricted" if hide_details else inc.subcategory,
        "department_id": inc.department_id,
        "department": inc.department,
        "location_id": "RESTRICTED" if hide_details else inc.location_id,
        "location_label": "Restricted" if hide_details else inc.location_label,
        "centroid_lat": None if hide_details else inc.centroid_lat,
        "centroid_lng": None if hide_details else inc.centroid_lng,
        "member_count": len(members) if members else inc.member_count,
        "unique_reporters": len({m.reporter_ref for m in members}) if members else inc.unique_reporters,
        "status": inc.status,
        "restricted": is_restricted,
        "work_order_id": inc.work_order_id,
        "priority_score": inc.priority_score,
        "priority_band": inc.priority_band,
        "priority_factors": {**(inc.priority_factors_json or {}), "excludes_group_count": True},
        "summary_en": "[Restricted incident — Sensitive Cell access required]" if hide_details else inc.summary_en,
        "is_chronic": inc.is_chronic,
        "first_reported_at": inc.first_reported_at.isoformat() if inc.first_reported_at else None,
        "last_reported_at": inc.last_reported_at.isoformat() if inc.last_reported_at else None,
        "members": member_items,
    }


@router.post("/dedup/evaluate/{ticket_id}")
def dedup_evaluate_endpoint(
    ticket_id: str,
    _staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
    res = duplicate.evaluate_duplicates(db, ticket)
    db.commit()
    return res


@router.get("/dedup/suggestions")
def list_dedup_suggestions(
    status_filter: str = Query(default="PENDING", alias="status"),
    _staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = (
        db.query(DedupSuggestion)
        .filter(DedupSuggestion.status == status_filter.upper())
        .order_by(DedupSuggestion.created_at.desc())
        .all()
    )
    return {
        "suggestions": [
            {
                "suggestion_id": s.suggestion_id,
                "ticket_id": s.ticket_id,
                "candidate_ticket_id": s.candidate_ticket_id,
                "candidate_incident_id": s.candidate_incident_id,
                "dup_score": s.dup_score,
                "factors": s.factors_json,
                "llm_check": s.llm_check_json,
                "status": s.status,
                "citizen_feedback": s.citizen_feedback,
                "citizen_feedback_at": s.citizen_feedback_at.isoformat() if s.citizen_feedback_at else None,
                "created_at": s.created_at.isoformat() if s.created_at else None,
            }
            for s in rows
        ],
        "total": len(rows),
    }


@router.post("/dedup/suggestions/{suggestion_id}/confirm")
def confirm_dedup_suggestion(
    suggestion_id: str,
    body: SuggestionDecisionRequest | None = None,
    staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    sugg = db.get(DedupSuggestion, suggestion_id)
    if sugg is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Suggestion not found.")
    ticket = db.get(Ticket, sugg.ticket_id)
    target_inc = db.get(Incident, sugg.candidate_incident_id)
    if ticket is None or target_inc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket or target incident missing.")
    if sugg.citizen_feedback == "SEPARATE_ISSUE" and not ((body.reason if body else "").strip()):
        raise HTTPException(status_code=409, detail="The citizen marked this as a separate issue. Add an officer reason to override.")
    if ticket.restricted or target_inc.restricted:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot link restricted tickets into routine incidents.")

    for old_m in db.query(IncidentMember).filter(IncidentMember.ticket_id == ticket.ticket_id, IncidentMember.is_active.is_(True)).all():
        old_m.is_active = False
        old_m.unlinked_at = datetime.now(timezone.utc)

    db.add(
        IncidentMember(
            incident_id=target_inc.incident_id,
            ticket_id=ticket.ticket_id,
            link_type="HUMAN_LINKED",
            dup_score=sugg.dup_score,
            factors_json=sugg.factors_json,
            linked_by=staff.user_id,
            reporter_ref=ticket.citizen_pseudonym,
            is_active=True,
        )
    )
    ticket.incident_id = target_inc.incident_id
    db.flush()
    duplicate.recompute_incident_counts(db, target_inc)

    sugg.status = "CONFIRMED"
    sugg.decided_by = staff.user_id
    sugg.decision_reason = (body.reason if body else "") or "Confirmed by officer"
    sugg.decided_at = datetime.now(timezone.utc)

    log_human_audit(
        db,
        actor="HUMAN",
        actor_id=staff.user_id,
        action="DUPLICATE_CONFIRMED",
        reasoning=f"Confirmed suggestion {suggestion_id}: linked {ticket.ticket_id} to {target_inc.incident_id}.",
        ticket_id=ticket.ticket_id,
        incident_id=target_inc.incident_id,
        commit=True,
    )
    return {"ok": True, "incident_id": target_inc.incident_id}


@router.post("/dedup/suggestions/{suggestion_id}/reject")
def reject_dedup_suggestion(
    suggestion_id: str,
    body: SuggestionDecisionRequest | None = None,
    staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    sugg = db.get(DedupSuggestion, suggestion_id)
    if sugg is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Suggestion not found.")
    sugg.status = "REJECTED"
    sugg.decided_by = staff.user_id
    sugg.decision_reason = (body.reason if body else "") or "Rejected by officer"
    sugg.decided_at = datetime.now(timezone.utc)
    log_human_audit(
        db,
        actor="HUMAN",
        actor_id=staff.user_id,
        action="DUPLICATE_REJECTED",
        reasoning=f"Rejected duplicate suggestion {suggestion_id}.",
        ticket_id=sugg.ticket_id,
        commit=True,
    )
    return {"ok": True, "status": "REJECTED"}


@router.get("/dedup/verify")
def dedup_verify_endpoint(
    _staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return duplicate.verify_zero_silent_drops(db)


@router.get("/incidents")
def list_incidents(
    category: str | None = Query(default=None),
    department_id: str | None = Query(default=None),
    chronic: bool | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    q = db.query(Incident).filter(Incident.status != "MERGED_ALIAS")
    if category:
        q = q.filter(Incident.category == category)
    if department_id:
        q = q.filter(Incident.department_id == department_id)
    if chronic is not None:
        q = q.filter(Incident.is_chronic.is_(chronic))
    total = q.count()
    rows = (
        q.order_by(Incident.member_count.desc(), Incident.priority_score.desc(), Incident.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    inc_ids = [inc.incident_id for inc in rows]
    members_by_inc: dict[str, list[IncidentMember]] = {}
    all_tids: set[str] = set()
    if inc_ids:
        for m in (
            db.query(IncidentMember)
            .filter(IncidentMember.incident_id.in_(inc_ids), IncidentMember.is_active.is_(True))
            .order_by(IncidentMember.linked_at.asc())
            .all()
        ):
            members_by_inc.setdefault(m.incident_id, []).append(m)
            if m.ticket_id:
                all_tids.add(m.ticket_id)
    tickets_map = (
        {t.ticket_id: t for t in db.query(Ticket).filter(Ticket.ticket_id.in_(all_tids)).all()}
        if all_tids
        else {}
    )
    return {
        "incidents": [
            _serialize_incident(
                db,
                inc,
                user.role,
                preloaded_members=members_by_inc.get(inc.incident_id, []),
                preloaded_tickets=tickets_map,
            )
            for inc in rows
        ],
        "total": total,
    }


@router.get("/incidents/{incident_id}")
def get_incident(
    incident_id: str,
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    inc = db.get(Incident, incident_id)
    if inc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found.")
    if inc.restricted and user.role == "officer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Restricted incident requires Sensitive Cell access.")
    return {"incident": _serialize_incident(db, inc, user.role)}


@router.post("/incidents/{incident_id}/split")
def split_incident_endpoint(
    incident_id: str,
    body: SplitIncidentRequest,
    staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        res = execute_tool(
            db,
            tool="incident.split",
            params={"incident_id": incident_id, "ticket_id": body.ticket_id, "reason": body.reason},
            actor_type="HUMAN",
            actor_id=staff.user_id,
            actor_role=staff.role,
            ticket_id=body.ticket_id,
            reasoning=body.reason,
        )
        db.commit()
        return res
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/incidents/merge")
def merge_incidents_endpoint(
    body: MergeIncidentRequest,
    staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        res = duplicate.merge_incidents(
            db,
            source_incident_id=body.source_incident_id,
            target_incident_id=body.target_incident_id,
            reason=body.reason,
            actor_id=staff.user_id,
        )
        db.commit()
        return res
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/incidents/{incident_id}/notify")
@router.post("/incidents/{incident_id}/notify-all")
def notify_all_incident_members_endpoint(
    incident_id: str,
    body: NotifyAllRequest,
    staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    inc = db.get(Incident, incident_id)
    if inc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found.")
    res = execute_tool(
        db,
        tool="notify.bulk",
        params={"incident_id": incident_id, "message": body.message, "event_type": "INCIDENT_BROADCAST"},
        actor_type="HUMAN",
        actor_id=staff.user_id,
        actor_role=staff.role,
        reasoning=f"Broadcast to all members of {incident_id}: {body.message}",
    )
    db.commit()
    return {"message": f"Notified {res.get('notified_count', 0)} linked citizens.", **res}


@router.get("/incidents/{incident_id}/ledger")
def get_incident_ledger(
    incident_id: str,
    _staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = (
        db.query(NotificationLedger)
        .filter(NotificationLedger.incident_id == incident_id)
        .order_by(NotificationLedger.created_at.desc())
        .all()
    )
    return {
        "incident_id": incident_id,
        "ledger": [
            {
                "ledger_id": r.ledger_id,
                "ticket_id": r.ticket_id,
                "event": r.event,
                "channel": r.channel,
                "recipient": r.recipient,
                "status": r.status,
                "attempts": r.attempts,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }


# ---------------------------------------------------------------------------
# Agent 2: Policy Gatekeeper & Config
# ---------------------------------------------------------------------------


class PolicyEvaluateRequest(BaseModel):
    config_override: dict[str, Any] | None = None


class PolicySimulateRequest(BaseModel):
    complaint_text: str = Field(min_length=3, max_length=1500)
    category_id: str | None = None
    category: str | None = None
    subcategory: str | None = None
    urgency: str | None = None
    is_possibly_sensitive: bool = False
    config_override: dict[str, Any] | None = None


class PolicyConfigUpdateRequest(BaseModel):
    auto_resolve_confidence_min: float | None = Field(default=None, ge=0.0, le=1.0)
    human_review_confidence_below: float | None = Field(default=None, ge=0.0, le=1.0)
    rag_min_top_similarity: float | None = Field(default=None, ge=0.0, le=1.0)
    rag_min_supporting_cases: int | None = Field(default=None, ge=1, le=20)
    rag_min_resolution_rate: float | None = Field(default=None, ge=0.0, le=1.0)
    max_urgency_for_auto_resolve: str | None = None
    auto_resolve_enabled: bool | None = None
    reopen_sla_days: int | None = Field(default=None, ge=1, le=30)
    dup_auto_link_threshold: float | None = Field(default=None, ge=0.5, le=0.99)
    dup_suggest_threshold: float | None = Field(default=None, ge=0.4, le=0.95)


def _serialize_policy_config(cfg: PolicyConfig) -> dict[str, Any]:
    extra = dict(cfg.config_json or {})
    return {
        "version": cfg.version,
        "auto_resolve_confidence_min": cfg.auto_resolve_confidence_min,
        "human_review_confidence_below": cfg.human_review_confidence_below,
        "rag_min_top_similarity": cfg.rag_min_top_similarity,
        "rag_min_supporting_cases": cfg.rag_min_supporting_cases,
        "rag_min_resolution_rate": cfg.rag_min_resolution_rate,
        "max_urgency_for_auto_resolve": cfg.max_urgency_for_auto_resolve,
        "auto_resolve_enabled": cfg.auto_resolve_enabled,
        "reopen_sla_days": cfg.reopen_sla_days,
        "dup_auto_link_threshold": float(extra.get("dup_auto_link_threshold", 0.85)),
        "dup_suggest_threshold": float(extra.get("dup_suggest_threshold", 0.65)),
        "updated_by": cfg.updated_by,
        "updated_at": cfg.created_at.isoformat() if cfg.created_at else None,
    }


@router.post("/policy/evaluate/{ticket_id}")
def evaluate_policy_endpoint(
    ticket_id: str,
    body: PolicyEvaluateRequest | None = None,
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
    # Preserve the ticket's real recorded intake confidence instead of defaulting to 0.0.
    intake_conf = 0.0
    latest_pol = (
        db.query(PolicyDecision)
        .filter(PolicyDecision.ticket_id == ticket_id)
        .order_by(PolicyDecision.created_at.desc())
        .first()
    )
    if latest_pol and isinstance(latest_pol.confidence_json, dict):
        raw_intake = latest_pol.confidence_json.get("intake")
        if isinstance(raw_intake, (int, float)) and raw_intake > 0:
            intake_conf = float(raw_intake)
    if intake_conf <= 0 and isinstance(ticket.analysis_snapshot_json, dict):
        snap = ticket.analysis_snapshot_json
        snap_conf = snap.get("confidence") if isinstance(snap.get("confidence"), dict) else {}
        raw_intake = snap_conf.get("intake") or snap.get("intake_confidence")
        if isinstance(raw_intake, (int, float)) and raw_intake > 0:
            intake_conf = float(raw_intake)
    rag_ev = rag.retrieve_evidence(db, ticket=ticket, actor_role=user.role, log_audit=False)
    override = body.config_override if body else None
    res = policy.evaluate_policy(
        db,
        ticket,
        rag_ev,
        intake_confidence=intake_conf,
        config_override=override,
        persist=(override is None),
    )
    db.commit()
    return res


@router.post("/policy/simulate")
def simulate_policy_endpoint(
    body: PolicySimulateRequest,
    _staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return policy.simulate_policy(
        db,
        complaint_text=body.complaint_text,
        category_id=body.category_id,
        category=body.category,
        subcategory=body.subcategory,
        urgency=body.urgency,
        is_possibly_sensitive=body.is_possibly_sensitive,
        config_override=body.config_override,
    )


@router.get("/policy/decisions/{ticket_id}")
def get_policy_decisions(
    ticket_id: str,
    _staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = (
        db.query(PolicyDecision)
        .filter(PolicyDecision.ticket_id == ticket_id)
        .order_by(PolicyDecision.created_at.desc())
        .all()
    )
    return {
        "ticket_id": ticket_id,
        "decisions": [
            {
                "decision_id": r.decision_id,
                "decision": r.decision,
                "rule_applied": r.rule_applied,
                "rule_text": r.rule_text,
                "flags": r.flags_json,
                "confidence": r.confidence_json,
                "confidence_final": r.confidence_final,
                "priority": r.priority_json,
                "reasoning": r.reasoning,
                "model": r.model,
                "trace_id": r.trace_id,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }


@router.get("/policy/config")
def get_policy_config_endpoint(
    _staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    cfg = policy.get_active_policy_config(db)
    return {"config": _serialize_policy_config(cfg)}


@router.put("/policy/config")
def update_policy_config_endpoint(
    body: PolicyConfigUpdateRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    cur = policy.get_active_policy_config(db)
    extra = dict(cur.config_json or {})
    if body.dup_auto_link_threshold is not None:
        extra["dup_auto_link_threshold"] = body.dup_auto_link_threshold
    if body.dup_suggest_threshold is not None:
        extra["dup_suggest_threshold"] = body.dup_suggest_threshold

    new_cfg = PolicyConfig(
        version=cur.version + 1,
        auto_resolve_confidence_min=body.auto_resolve_confidence_min
        if body.auto_resolve_confidence_min is not None
        else cur.auto_resolve_confidence_min,
        human_review_confidence_below=body.human_review_confidence_below
        if body.human_review_confidence_below is not None
        else cur.human_review_confidence_below,
        rag_min_top_similarity=body.rag_min_top_similarity
        if body.rag_min_top_similarity is not None
        else cur.rag_min_top_similarity,
        rag_min_supporting_cases=body.rag_min_supporting_cases
        if body.rag_min_supporting_cases is not None
        else cur.rag_min_supporting_cases,
        rag_min_resolution_rate=body.rag_min_resolution_rate
        if body.rag_min_resolution_rate is not None
        else cur.rag_min_resolution_rate,
        max_urgency_for_auto_resolve=(
            body.max_urgency_for_auto_resolve.upper()
            if body.max_urgency_for_auto_resolve
            else cur.max_urgency_for_auto_resolve
        ),
        auto_resolve_enabled=(
            body.auto_resolve_enabled if body.auto_resolve_enabled is not None else cur.auto_resolve_enabled
        ),
        reopen_sla_days=body.reopen_sla_days if body.reopen_sla_days is not None else cur.reopen_sla_days,
        config_json=extra,
        updated_by=admin.user_id,
    )
    db.add(new_cfg)
    db.flush()
    log_human_audit(
        db,
        actor="HUMAN",
        actor_id=admin.user_id,
        action="POLICY_CONFIG_UPDATED",
        reasoning=f"Admin updated PolicyConfig to v{new_cfg.version} (auto_resolve_enabled={new_cfg.auto_resolve_enabled}).",
        output_ref=f"policy_config/v{new_cfg.version}",
        commit=True,
    )
    return {"config": _serialize_policy_config(new_cfg)}


# ---------------------------------------------------------------------------
# Agent 5: Predictive Intelligence, Alerts & Bottlenecks
# ---------------------------------------------------------------------------


class AlertActionRequest(BaseModel):
    reason: str = Field(default="", max_length=400)
    snooze_hours: int = Field(default=4, ge=1, le=72)


class DelayNoticeRequest(BaseModel):
    message: str | None = None


@router.post("/predict/scan")
def run_predictive_scan_endpoint(
    _staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    res = predictive.run_predictive_scan(db)
    db.commit()
    return {"message": f"Scanned {res['scanned_count']} open tickets", **res}


@router.post("/predict/assess/{ticket_id}")
def assess_single_ticket_endpoint(
    ticket_id: str,
    _staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
    res = predictive.assess_ticket_risk(db, ticket)
    db.commit()
    return res


@router.get("/predict/risk")
def get_predictive_risk_board(
    band: str | None = Query(default=None),
    dept: str | None = Query(default=None),
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    baselines = predictive.compute_duration_baselines(db)["baselines"]
    open_tickets = (
        db.query(Ticket)
        .filter(Ticket.status.notin_(("CLOSED", "CLOSED_AUTO", "RESOLVED")))
        .order_by(Ticket.sla_deadline.asc())
        .all()
    )
    if dept:
        open_tickets = [t for t in open_tickets if t.department_id == dept]

    risks: list[dict[str, Any]] = []
    for t in open_tickets:
        latest = (
            db.query(RiskAssessment)
            .filter(RiskAssessment.ticket_id == t.ticket_id)
            .order_by(RiskAssessment.created_at.desc())
            .first()
        )
        if latest is None:
            continue
        if band and latest.band != band.upper():
            continue
        hide = bool((t.restricted or t.sensitive or t.identity_hiding) and user.role not in SENSITIVE_ROLES)
        risks.append(
            {
                "assessment_id": latest.assessment_id,
                "ticket_id": t.ticket_id,
                "incident_id": t.incident_id,
                "category": t.category,
                "department": t.department,
                "location": "Restricted" if hide else t.location,
                "risk": latest.risk,
                "band": latest.band,
                "p_base": latest.p_base,
                "p_smooth": latest.p_smooth,
                "multipliers": latest.multipliers_json,
                "data_confidence": latest.data_confidence,
                "sample_size_n": latest.sample_size_n,
                "low_data": latest.low_data,
                "basis_text": "Restricted risk summary" if hide else latest.basis_text,
                "explanation": "Restricted case details gated" if hide else latest.explanation,
                "model": latest.model,
                "sla_deadline": t.sla_deadline.isoformat() if t.sla_deadline else None,
                "created_at": latest.created_at.isoformat() if latest.created_at else None,
            }
        )

    risks.sort(key=lambda x: x["risk"], reverse=True)
    return {"risks": risks, "baselines": baselines}


@router.get("/predict/risk/{ticket_id}/why")
def get_predictive_why(
    ticket_id: str,
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
    if ticket.sensitive and user.role == "officer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Restricted case.")
    latest = (
        db.query(RiskAssessment)
        .filter(RiskAssessment.ticket_id == ticket_id)
        .order_by(RiskAssessment.created_at.desc())
        .first()
    )
    if latest is None:
        return predictive.assess_ticket_risk(db, ticket, persist=False, create_alerts=False)
    return {
        "assessment_id": latest.assessment_id,
        "ticket_id": latest.ticket_id,
        "risk": latest.risk,
        "band": latest.band,
        "p_base": latest.p_base,
        "p_smooth": latest.p_smooth,
        "multipliers": latest.multipliers_json,
        "data_confidence": latest.data_confidence,
        "sample_size_n": latest.sample_size_n,
        "low_data": latest.low_data,
        "basis_text": latest.basis_text,
        "explanation": latest.explanation,
        "model": latest.model,
    }


@router.get("/predict/backtest")
def get_predictive_backtest(
    _staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return predictive.run_backtest(db)


@router.get("/predict/summary")
def get_predictive_summary(
    window: int = Query(default=30, ge=7, le=90),
    department_id: str | None = Query(default=None),
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return unified 3-output Predictive Intelligence summary (SLA, Recurrence, Resolution)."""
    return predictive.build_predictive_summary(
        db,
        department_id=department_id,
        window_days=window,
        actor_role=user.role,
    )


@router.get("/predict/recurrence")
def get_predictive_recurrence(
    window: int = Query(default=30, ge=7, le=90),
    department_id: str | None = Query(default=None),
    _staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    profiles = predictive.get_historical_profiles(db)
    return predictive.predict_recurrence_cohorts(
        db,
        profiles=profiles,
        window_days=window,
        department_id=department_id,
    )


@router.get("/predict/resolution")
def get_predictive_resolution(
    department_id: str | None = Query(default=None),
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    summary = predictive.build_predictive_summary(
        db,
        department_id=department_id,
        window_days=30,
        actor_role=user.role,
    )
    return {
        "department_id": department_id,
        "calculated_at": summary["calculated_at"],
        "data_provenance": summary["data_provenance"],
        "subcategory_profiles": summary["subcategory_profiles"],
        "ticket_estimates": [
            {
                "ticket_id": tf["ticket_id"],
                "category": tf["category"],
                "subcategory": tf["subcategory"],
                "status": tf["status"],
                "expected_resolution": tf["expected_resolution"],
            }
            for tf in summary["ticket_forecasts"]
        ],
    }


@router.post("/predict/explain/{ticket_id}")
def explain_ticket_prediction_endpoint(
    ticket_id: str,
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Generate grounded LLM explanation strictly over deterministic statistical outputs + Qdrant evidence."""
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
    if (ticket.restricted or ticket.sensitive or ticket.identity_hiding) and user.role not in SENSITIVE_ROLES:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Restricted case.")
    res = predictive.assess_ticket_risk(
        db,
        ticket,
        persist=False,
        create_alerts=False,
        include_ai_explanation=True,
        actor_role=user.role,
    )
    return res


@router.get("/predict/pipeline/status")
def get_prediction_pipeline_status(
    _staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Inspect historical archive + newly added live grievances feeding Agent 05 & Qdrant."""
    return predictive.get_pipeline_status(db)


@router.post("/predict/pipeline/run")
def run_prediction_pipeline_endpoint(
    _staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Reconcile new live/archive grievances into Qdrant, refresh stats profiles, and scan open tickets."""
    res = predictive.run_full_prediction_pipeline(db, trigger="api_manual", refresh_qdrant=True)
    db.commit()
    return {"message": f"Pipeline synced {res['total_observations_included']} observations", **res}


@router.get("/alerts")
def list_alerts(
    state: str | None = Query(default=None),
    level: str | None = Query(default=None),
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    q = db.query(Alert)
    if state:
        q = q.filter(Alert.state == state.upper())
    if level:
        q = q.filter(Alert.level == level.upper())
    rows = q.order_by(Alert.created_at.desc()).limit(100).all()

    alert_tids = {a.ticket_id for a in rows if a.ticket_id}
    alert_tickets = (
        {t.ticket_id: t for t in db.query(Ticket).filter(Ticket.ticket_id.in_(alert_tids)).all()}
        if alert_tids
        else {}
    )
    out: list[dict[str, Any]] = []
    for a in rows:
        t = alert_tickets.get(a.ticket_id) if a.ticket_id else None
        is_restricted = bool(t and (t.restricted or t.sensitive or t.identity_hiding))
        if is_restricted and user.role not in SENSITIVE_ROLES:
            # Rule P-05: Restricted alerts visible only to Sensitive Cell / Supervisor / Admin
            continue
        out.append(
            {
                "alert_id": a.alert_id,
                "ticket_id": a.ticket_id,
                "incident_id": a.incident_id,
                "alert_type": a.alert_type,
                "level": a.level,
                "state": a.state,
                "title": a.title,
                "message": a.message,
                "acknowledged_by": a.acknowledged_by,
                "acknowledged_at": a.acknowledged_at.isoformat() if a.acknowledged_at else None,
                "snoozed_until": a.snoozed_until.isoformat() if a.snoozed_until else None,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
        )
    return {"alerts": out, "total": len(out)}


@router.post("/alerts/{alert_id}/{action}")
def act_on_alert_endpoint(
    alert_id: str,
    action: str,
    body: AlertActionRequest | None = None,
    staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found.")
    act = action.strip().lower()
    req = body or AlertActionRequest()
    now = datetime.now(timezone.utc)

    if act == "ack":
        alert.state = "ACKNOWLEDGED"
        alert.acknowledged_by = staff.user_id
        alert.acknowledged_at = now
    elif act == "snooze":
        alert.state = "SNOOZED"
        alert.snoozed_until = now + timedelta(hours=req.snooze_hours)
    elif act == "dismiss":
        if not req.reason.strip():
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Reason required to dismiss an alert.")
        alert.state = "DISMISSED"
    elif act == "escalate":
        alert.state = "ESCALATED"
        order = {"L0": "L1", "L1": "L2", "L2": "L3", "L3": "BREACH"}
        alert.level = order.get(alert.level, "L3")
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unsupported alert action '{action}'.")

    log_human_audit(
        db,
        actor="HUMAN",
        actor_id=staff.user_id,
        action=f"ALERT_{act.upper()}",
        reasoning=f"Officer {staff.user_id} executed {act} on alert {alert_id}: {req.reason or 'confirmed'}",
        ticket_id=alert.ticket_id,
        incident_id=alert.incident_id,
        output_ref=alert_id,
        commit=True,
    )
    return {"ok": True, "alert_id": alert_id, "state": alert.state, "level": alert.level, "message": f"Alert {act} succeeded."}


@router.post("/predict/delay-notice/{ticket_id}")
def send_delay_notice_endpoint(
    ticket_id: str,
    body: DelayNoticeRequest | None = None,
    staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
    msg = (
        (body.message if body and body.message else None)
        or "Your complaint is taking longer than expected. A supervisor has been alerted to expedite review."
    )
    if ticket.incident_id:
        res = execute_tool(
            db,
            tool="notify.bulk",
            params={"incident_id": ticket.incident_id, "event_type": "DELAY_NOTICE", "message": msg},
            actor_type="HUMAN",
            actor_id=staff.user_id,
            actor_role=staff.role,
            ticket_id=ticket.ticket_id,
            reasoning="Supervisor dispatched citizen delay notice.",
        )
    else:
        res = execute_tool(
            db,
            tool="notify.inapp",
            params={"ticket_id": ticket.ticket_id, "event_type": "DELAY_NOTICE", "message": msg},
            actor_type="HUMAN",
            actor_id=staff.user_id,
            actor_role=staff.role,
            ticket_id=ticket.ticket_id,
            reasoning="Supervisor dispatched citizen delay notice.",
        )
    db.commit()
    return {"ok": True, "result": res}


@router.get("/insights/bottlenecks")
def get_bottleneck_insights_endpoint(
    _staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    latest = db.query(BottleneckReport).order_by(BottleneckReport.created_at.desc()).first()
    if latest is not None:
        return {"report_id": latest.report_id, "insights": latest.insights_json}
    insights = predictive.generate_bottleneck_insights(db, persist=True)
    db.commit()
    return {"insights": insights}


@router.post("/insights/bottlenecks/generate")
def generate_bottleneck_insights_endpoint(
    _staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    insights = predictive.generate_bottleneck_insights(db, persist=True)
    db.commit()
    return {"insights": insights}


@router.get("/recurrence/flags")
def get_recurrence_flags_endpoint(
    _staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    flags = predictive.detect_recurrence_hotspots(db)
    db.commit()
    return {"flags": flags, "total": len(flags)}


# ---------------------------------------------------------------------------
# Extension 06: Recurring Hotspots, Root-Cause Hypotheses & Preventive Review
# ---------------------------------------------------------------------------


class HotspotCompareRequest(BaseModel):
    burst_hotspot_id: str | None = Field(default=None, max_length=120)
    recurring_hotspot_id: str | None = Field(default=None, max_length=120)
    lookback_days: int = Field(default=365, ge=30, le=730)


class InspectionReviewRequest(BaseModel):
    decision: str = Field(min_length=3, max_length=20)
    note: str = Field(default="", max_length=500)
    lookback_days: int = Field(default=365, ge=30, le=730)


@router.get("/hotspots/recurring")
def get_recurring_hotspots_endpoint(
    lookback_days: int = Query(default=365, ge=30, le=730),
    department_id: str | None = Query(default=None),
    min_incidents: int = Query(default=2, ge=2, le=20),
    include_single_bursts: bool = Query(default=True),
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return Extension 06 recurring hotspots, root-cause hypotheses, and single-incident bursts."""
    return predictive.analyze_recurring_hotspots(
        db,
        lookback_days=lookback_days,
        department_id=department_id,
        min_incidents=min_incidents,
        include_single_bursts=include_single_bursts,
        actor_role=user.role,
    )


@router.post("/hotspots/compare")
def compare_hotspots_endpoint(
    body: HotspotCompareRequest | None = None,
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Compare a single-incident report burst against a recurring multi-incident hotspot."""
    req = body or HotspotCompareRequest()
    return predictive.compare_burst_vs_recurring(
        db,
        burst_hotspot_id=req.burst_hotspot_id,
        recurring_hotspot_id=req.recurring_hotspot_id,
        lookback_days=req.lookback_days,
        actor_role=user.role,
    )


@router.post("/hotspots/inspections/{hotspot_id}/review")
def review_hotspot_inspection_endpoint(
    hotspot_id: str,
    body: InspectionReviewRequest,
    staff: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Officer reviews (PROPOSE / APPROVE / DISMISS) a proposed preventive inspection."""
    try:
        row = predictive.review_hotspot_inspection(
            db,
            hotspot_id=hotspot_id,
            decision=body.decision,
            reviewer_id=staff.user_id,
            reviewer_role=staff.role,
            note=body.note,
            lookback_days=body.lookback_days,
        )
        db.commit()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    from app.agents.predictive.hotspots import _serialize_inspection

    return {"inspection": _serialize_inspection(row)}


class PolicySnapshotPreviewRequest(BaseModel):
    version: str = Field(min_length=1, max_length=40)
    files: dict[str, str]
    category_id: str = Field(min_length=1)
    taluka: str = Field(min_length=1)
    submitted_on: date
    answers: dict[str, Any] = Field(default_factory=dict)


@router.post("/policy/snapshot/preview")
def preview_policy_snapshot(
    body: PolicySnapshotPreviewRequest,
    _staff: User = Depends(require_staff),
) -> dict[str, Any]:
    """Validate and simulate a candidate snapshot without changing live policy or cases."""
    try:
        snapshot = validate_snapshot(body.files)
        result = preview_case(snapshot, version=body.version, category_id=body.category_id,
                              taluka=body.taluka, submitted_on=body.submitted_on, answers=body.answers)
    except SnapshotError as exc:
        raise HTTPException(status_code=422, detail=exc.issue) from exc
    except (ValueError, OverflowError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"preview": result, "counts": {key: len(rows) for key, rows in snapshot.items()}}

