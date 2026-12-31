"""Grievances & Citizen Portal API Router: dashboard, ticket tracking, attachments, resolution confirm & dispute."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, Field
from app.core.mongo_orm import Session

from app.agents.action import (
    PolicyGuardrailError,
    ToolGatewayError,
    execute_tool,
    handle_citizen_confirm_resolution,
    handle_citizen_dispute,
)
from app.agents.rag import index_attachment
from app.core.audit import log_ai_audit, log_human_audit
from app.core.ai_guard import scan
from app.core.database import get_db
from app.services.ai_security import analyze_and_guard_input
from app.core.llm import get_llm_client
from app.core.media import MediaValidationError, store_media_attachment
from app.services.civic_vision import analyze_civic_photo
from app.core.rbac import (
    SENSITIVE_ROLES,
    STAFF_ROLES,
    ActorPrincipal,
    get_current_actor,
    get_current_user,
    require_department_or_staff,
)
from app.core.redact import redact_text
from app.db.models import (
    Attachment, CategoryMaster, DedupSuggestion, Draft, Incident, Notification, Ticket, TicketTimeline,
    User, VisionFeedback, WorkOrder,
)
from app.services.escalation import EscalationError

router = APIRouter(prefix="/api", tags=["grievances"])


class DisputeRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=600)


class ConfirmResolutionRequest(BaseModel):
    note: str = Field(default="Citizen confirmed satisfactory resolution.", max_length=400)


class StatusUpdateRequest(BaseModel):
    status: str = Field(min_length=2, max_length=48)
    reason: str = Field(default="", max_length=500)
    resolution_text: str | None = None


class AssignTicketRequest(BaseModel):
    department_id: str = Field(min_length=2, max_length=32)
    assignee_id: str | None = None
    reason: str = Field(default="Assigned via API", max_length=400)


class UnlinkRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=400)


class IncidentFeedbackRequest(BaseModel):
    suggestion_id: str = Field(min_length=4, max_length=64)
    decision: Literal["SAME_INCIDENT", "SEPARATE_ISSUE", "UNSURE"]


class VisionReviewRequest(BaseModel):
    decision: Literal["CONFIRM", "CORRECT"]
    category_id: str | None = Field(default=None, max_length=64)
    severity: Literal["P1", "P2", "P3", "P4"] | None = None
    note: str = Field(min_length=5, max_length=600)


def _serialize_attachment_summary(att: Attachment) -> dict[str, Any]:
    return {
        "att_id": att.att_id,
        "filename": att.filename,
        "file_uri": att.file_uri,
        "thumbnail_uri": att.thumbnail_uri,
        "kind": "after" if att.work_order_id and "after" in (att.filename or "").lower() else "before",
        "ai_note": att.vision_note_json,
        "created_at": att.created_at.isoformat() if att.created_at else None,
    }


def _serialize_ticket_for_caller(
    ticket: Ticket,
    caller_role: str,
    caller_user_id: str,
    db: Session | None = None,
    *,
    preloaded_attachments: list[Attachment] | None = None,
) -> dict[str, Any]:
    is_owner = ticket.user_id == caller_user_id
    is_restricted = bool(ticket.restricted or ticket.sensitive or ticket.identity_hiding)
    is_privileged = caller_role in SENSITIVE_ROLES or is_owner

    if is_restricted and not is_privileged:
        return {
            "grievance_id": ticket.ticket_id,
            "ticket_id": ticket.ticket_id,
            "incident_id": ticket.incident_id,
            "citizen_pseudonym": "ANON-RESTRICTED",
            "category_id": ticket.category_id,
            "category": ticket.category,
            "subcategory": ticket.subcategory if caller_role == "department" else "Restricted",
            "department_id": ticket.department_id,
            "department": ticket.department,
            "status": ticket.status,
            "urgency": ticket.urgency,
            "priority": ticket.priority_band,
            "priority_score": ticket.priority_score,
            "priority_band": ticket.priority_band,
            "summary_en": "[RESTRICTED CASE — Sensitive Cell access required]",
            "ai_summary": "[RESTRICTED CASE — Sensitive Cell access required]",
            "complaint_text": "[REDACTED]",
            "description": "[REDACTED]",
            "language": ticket.language,
            "location": "Restricted",
            "broad_location_taluka": "Restricted",
            "broad_location_locality": "Restricted",
            "attachments": [],
            "sensitive": ticket.sensitive,
            "identity_hiding": ticket.identity_hiding,
            "restricted": True,
            "sla_days": ticket.sla_days,
            "sla_deadline": ticket.sla_deadline.isoformat() if ticket.sla_deadline else None,
            "was_disputed": ticket.was_disputed,
            "reopen_count": ticket.reopen_count,
            "last_actor": ticket.last_actor,
            "created_at": ticket.created_at.isoformat() if ticket.created_at else None,
            "updated_at": ticket.updated_at.isoformat() if ticket.updated_at else None,
        }

    desc_val = ticket.description if is_owner else ticket.description_scrubbed
    serialized_atts: list[dict[str, Any]] = []
    if preloaded_attachments is not None:
        serialized_atts = [_serialize_attachment_summary(a) for a in preloaded_attachments]
    elif db is not None:
        atts = (
            db.query(Attachment)
            .filter(Attachment.ticket_id == ticket.ticket_id)
            .order_by(Attachment.created_at.asc())
            .all()
        )
        serialized_atts = [_serialize_attachment_summary(a) for a in atts]

    return {
        "grievance_id": ticket.ticket_id,
        "ticket_id": ticket.ticket_id,
        "draft_id": ticket.draft_id,
        "incident_id": ticket.incident_id,
        "citizen_pseudonym": ticket.citizen_pseudonym if not ticket.identity_hiding else f"ANON-{ticket.ticket_id[-4:]}",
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
        "policy_version": getattr(ticket, "policy_version", None) or (ticket.analysis_snapshot_json or {}).get("policy_version"),
        "grievance_type": getattr(ticket, "grievance_type", None) or "SINGLE",
        "orchestration_status": getattr(ticket, "orchestration_status", None) or "SINGLE",
        "lead_department_id": getattr(ticket, "lead_department_id", None) or ticket.department_id,
        "complaint_text": desc_val,
        "description": desc_val,
        "description_en": ticket.summary_en,
        "summary_en": ticket.summary_en,
        "ai_summary": ticket.summary_en,
        "analysis_snapshot": dict(ticket.analysis_snapshot_json or {}) if ticket.analysis_snapshot_json else None,
        "language": ticket.language,
        "location": ticket.location,
        "broad_location_taluka": ticket.broad_location_taluka or "",
        "broad_location_locality": ticket.broad_location_locality or "",
        "location_id": ticket.location_id,
        **({"latitude": ticket.latitude, "longitude": ticket.longitude} if is_owner else {}),
        "attachments": serialized_atts,
        "sentiment": ticket.sentiment_json,
        "sensitive": ticket.sensitive,
        "identity_hiding": ticket.identity_hiding,
        "restricted": ticket.restricted,
        "sla_days": ticket.sla_days,
        "sla_deadline": ticket.sla_deadline.isoformat() if ticket.sla_deadline else None,
        "was_disputed": ticket.was_disputed,
        "reopen_count": ticket.reopen_count,
        "resolution_text": ticket.resolution_text,
        "last_actor": ticket.last_actor,
        "trace_id": ticket.trace_id,
        "created_at": ticket.created_at.isoformat() if ticket.created_at else None,
        "updated_at": ticket.updated_at.isoformat() if ticket.updated_at else None,
    }


@router.get("/citizen/dashboard")
def citizen_dashboard(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return authenticated citizen's own tickets, drafts, and notifications."""
    tickets = (
        db.query(Ticket)
        .filter(Ticket.user_id == user.user_id)
        .order_by(Ticket.created_at.desc())
        .all()
    )
    drafts = (
        db.query(Draft)
        .filter(Draft.user_id == user.user_id, Draft.status != "SUBMITTED")
        .order_by(Draft.updated_at.desc())
        .limit(20)
        .all()
    )
    notifs = (
        db.query(Notification)
        .filter(Notification.user_id == user.user_id, Notification.channel.in_(("IN_APP", "PUSH")))
        .order_by(Notification.created_at.desc())
        .limit(30)
        .all()
    )
    t_ids = [t.ticket_id for t in tickets]
    atts_by_tid: dict[str, list[Attachment]] = {}
    if t_ids:
        for att in (
            db.query(Attachment)
            .filter(Attachment.ticket_id.in_(t_ids))
            .order_by(Attachment.created_at.asc())
            .all()
        ):
            if att.ticket_id:
                atts_by_tid.setdefault(att.ticket_id, []).append(att)

    return {
        "citizen_pseudonym": user.pseudonym,
        "counts": {
            "total_tickets": len(tickets),
            "open_tickets": sum(1 for t in tickets if t.status not in {"CLOSED", "CLOSED_AUTO"}),
            "pending_confirmation": sum(1 for t in tickets if t.status == "RESOLVED_PENDING_CITIZEN"),
            "active_drafts": sum(1 for d in drafts if d.status != "CANCELLED"),
        },
        "tickets": [
            _serialize_ticket_for_caller(
                t, user.role, user.user_id, preloaded_attachments=atts_by_tid.get(t.ticket_id, [])
            )
            for t in tickets
        ],
        "drafts": [
            {
                "draft_id": d.draft_id,
                "status": d.status,
                "version": d.version,
                "category": d.category,
                "subcategory": d.subcategory,
                "location": d.location,
                "urgency": d.urgency,
                "updated_at": d.updated_at.isoformat() if d.updated_at else None,
            }
            for d in drafts
        ],
        "notifications": [
            {
                "notification_id": n.notification_id,
                "ticket_id": n.ticket_id,
                "channel": n.channel,
                "subject": n.subject,
                "body": n.body,
                "status": n.status,
                "created_at": n.created_at.isoformat() if n.created_at else None,
            }
            for n in notifs
        ],
    }


@router.get("/grievances")
def list_grievances(
    status_filter: str | None = Query(default=None, alias="status"),
    dept: str | None = Query(default=None),
    category: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """List grievances scoped cleanly by caller RBAC role."""
    q = db.query(Ticket)
    if user.role == "citizen":
        q = q.filter(Ticket.user_id == user.user_id)
    elif user.role == "department" and user.department_id:
        q = q.filter(Ticket.department_id == user.department_id)
    if dept and user.role in STAFF_ROLES:
        q = q.filter(Ticket.department_id == dept)
    if status_filter:
        q = q.filter(Ticket.status == status_filter.upper())
    if category:
        q = q.filter(Ticket.category == category)

    rows = q.order_by(Ticket.priority_score.desc(), Ticket.created_at.desc()).limit(200).all()
    t_ids = [t.ticket_id for t in rows]
    atts_by_tid: dict[str, list[Attachment]] = {}
    if t_ids:
        for att in (
            db.query(Attachment)
            .filter(Attachment.ticket_id.in_(t_ids))
            .order_by(Attachment.created_at.asc())
            .all()
        ):
            if att.ticket_id:
                atts_by_tid.setdefault(att.ticket_id, []).append(att)
    return {
        "grievances": [
            _serialize_ticket_for_caller(
                t, user.role, user.user_id, preloaded_attachments=atts_by_tid.get(t.ticket_id, [])
            )
            for t in rows
        ],
        "total": len(rows),
    }


@router.get("/grievances/{ticket_id}")
def get_grievance(
    ticket_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return a single ticket scoped by ownership & RBAC sensitivity guard."""
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Ticket '{ticket_id}' not found.")
    if user.role == "citizen" and ticket.user_id != user.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to view this ticket.")
    if user.role == "department" and user.department_id and ticket.department_id != user.department_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Ticket assigned to another department.")
    if ticket.sensitive and user.role == "officer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Restricted sensitive case: Sensitive Cell, Supervisor, or Admin access required.",
        )

    payload = _serialize_ticket_for_caller(ticket, user.role, user.user_id)
    is_restricted = bool(ticket.restricted or ticket.sensitive or ticket.identity_hiding)
    is_privileged = user.role in SENSITIVE_ROLES or ticket.user_id == user.user_id

    if not is_restricted or is_privileged:
        from app.core.media import collect_ticket_attachments, resolve_attachment_sources

        atts = collect_ticket_attachments(db, ticket)
        att_sources = resolve_attachment_sources(db, ticket, atts)
        wo = (
            db.query(WorkOrder)
            .filter(WorkOrder.ticket_id == ticket.ticket_id)
            .order_by(WorkOrder.created_at.desc())
            .first()
        )
        if wo is None and ticket.incident_id:
            wo = (
                db.query(WorkOrder)
                .filter(WorkOrder.incident_id == ticket.incident_id)
                .order_by(WorkOrder.created_at.desc())
                .first()
            )
        payload["attachments"] = [
            {
                "att_id": a.att_id,
                "file_uri": a.file_uri,
                "thumbnail_uri": a.thumbnail_uri,
                "filename": a.filename,
                "content_type": a.content_type,
                "source": att_sources.get(a.att_id, "Citizen upload"),
                "kind": "after" if a.work_order_id and (not wo or a.work_order_id == wo.work_order_id) else "before",
                "vision_note_json": a.vision_note_json,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in atts
        ]
        if wo is not None:
            payload["work_order"] = {
                "work_order_id": wo.work_order_id,
                "status": wo.status,
                "before_photo_url": wo.before_photo_url,
                "after_photo_url": wo.after_photo_url,
                "ai_verification_json": wo.ai_verification_json,
                "notes": wo.notes,
            }
            payload["before_photo_url"] = wo.before_photo_url or (atts[0].file_uri if atts else None)
            payload["after_photo_url"] = wo.after_photo_url
            payload["ai_verification"] = wo.ai_verification_json
        elif atts:
            payload["before_photo_url"] = atts[0].file_uri

    return {"ticket": payload}


@router.get("/grievances/{ticket_id}/timeline")
def get_grievance_timeline(
    ticket_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return ordered TicketTimeline events for a ticket."""
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Ticket '{ticket_id}' not found.")
    if user.role == "citizen" and ticket.user_id != user.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized.")
    if user.role == "department" and ticket.department_id != user.department_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Ticket assigned to another department.")
    if ticket.sensitive and user.role == "officer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Restricted case timeline.")

    events = (
        db.query(TicketTimeline)
        .filter(TicketTimeline.ticket_id == ticket_id)
        .order_by(TicketTimeline.created_at.asc(), TicketTimeline.event_id.asc())
        .all()
    )
    return {
        "ticket_id": ticket_id,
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
                "reasoning": redact_text(e.reasoning)[0] if (ticket.restricted and user.role not in SENSITIVE_ROLES and ticket.user_id != user.user_id) else e.reasoning,
                "rule_applied": (e.details_json or {}).get("rule_applied"),
                "trace_id": e.trace_id,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in events
        ],
    }


@router.get("/grievances/{ticket_id}/incident-candidates")
def incident_candidates(
    ticket_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Show safe aggregate details about pending matches to the ticket owner."""
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    if user.role != "citizen" or ticket.user_id != user.user_id:
        raise HTTPException(status_code=403, detail="Only the ticket owner can review incident matches.")
    if ticket.sensitive or ticket.restricted or ticket.identity_hiding:
        return {"ticket_id": ticket_id, "suggestions": []}
    rows = (db.query(DedupSuggestion).filter(
        DedupSuggestion.ticket_id == ticket_id, DedupSuggestion.status == "PENDING"
    ).order_by(DedupSuggestion.created_at.desc()).all())
    suggestions = []
    for row in rows:
        incident = db.get(Incident, row.candidate_incident_id)
        if incident is None or incident.restricted or incident.incident_id == ticket.incident_id:
            continue
        suggestions.append({
            "suggestion_id": row.suggestion_id, "incident_id": incident.incident_id,
            "category": incident.category, "location": incident.location_label or "Nearby area",
            "report_count": incident.member_count, "match_score": round(float(row.dup_score or 0), 2),
            "citizen_feedback": row.citizen_feedback,
        })
    return {"ticket_id": ticket_id, "suggestions": suggestions}


@router.post("/grievances/{ticket_id}/incident-feedback")
def submit_incident_feedback(
    ticket_id: str, body: IncidentFeedbackRequest, user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Record the citizen's opinion; linking remains an officer decision."""
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    if user.role != "citizen" or ticket.user_id != user.user_id:
        raise HTTPException(status_code=403, detail="Only the ticket owner can answer this question.")
    if ticket.sensitive or ticket.restricted or ticket.identity_hiding:
        raise HTTPException(status_code=403, detail="Restricted grievances cannot be grouped.")
    suggestion = db.get(DedupSuggestion, body.suggestion_id)
    if suggestion is None or suggestion.ticket_id != ticket_id:
        raise HTTPException(status_code=404, detail="Incident match not found.")
    if suggestion.status != "PENDING":
        raise HTTPException(status_code=409, detail="This incident match has already been reviewed.")
    incident = db.get(Incident, suggestion.candidate_incident_id)
    if incident is None or incident.restricted:
        raise HTTPException(status_code=404, detail="Incident match not available.")
    now = datetime.now(timezone.utc)
    suggestion.citizen_feedback = body.decision
    suggestion.citizen_feedback_at = now
    db.add(TicketTimeline(
        event_id=f"TL-{uuid.uuid4().hex[:16].upper()}", ticket_id=ticket_id,
        incident_id=incident.incident_id, event_type="CITIZEN_INCIDENT_FEEDBACK",
        actor="CITIZEN", actor_id=user.user_id, actor_role=user.role,
        reasoning=f"Citizen marked a suggested match as {body.decision.lower().replace('_', ' ')}.",
        details_json={"suggestion_id": suggestion.suggestion_id, "decision": body.decision}, created_at=now,
    ))
    db.commit()
    return {"ok": True, "suggestion_id": suggestion.suggestion_id, "decision": body.decision}


@router.post("/tickets/{ticket_id}/attachments", status_code=status.HTTP_201_CREATED)
@router.post("/grievances/{ticket_id}/attachments", status_code=status.HTTP_201_CREATED)
async def attach_ticket_photo(
    ticket_id: str,
    file: UploadFile = File(...),
    analyse: bool = Query(default=True),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Attach post-confirmation photo evidence to an open ticket and index in Qdrant."""
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
    if user.role == "citizen" and ticket.user_id != user.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized.")
    if user.role == "department" and ticket.department_id != user.department_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Ticket assigned to another department.")
    if ticket.status in {"CLOSED", "CLOSED_AUTO"}:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Cannot attach photo to closed ticket.")

    raw_bytes = await file.read()
    try:
        stored = store_media_attachment(
            db,
            raw_bytes=raw_bytes,
            original_filename=file.filename or "evidence.jpg",
            content_type=file.content_type,
            uploaded_by=user.user_id,
            ticket_id=ticket.ticket_id,
            commit=False,
        )
    except MediaValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    att = db.get(Attachment, stored["att_id"])
    ai_note = None
    if analyse and att is not None:
        ai_note = analyze_civic_photo(
            db,
            att,
            draft_context=ticket.summary_en or ticket.description_scrubbed,
            original_image_bytes=raw_bytes,
            location_context={
                "location_id": str(ticket.location_id or ""),
                "taluka": str(ticket.broad_location_taluka or ""),
                "locality": str(ticket.broad_location_locality or ""),
            },
        )
        att.vision_note_json = ai_note
        att.contains_faces = bool((att.privacy_redaction_json or {}).get("faces_blurred")) or bool(
            ai_note.get("contains_faces", False)
        )
        log_ai_audit(
            db,
            agent="intake",
            model=str(ai_note.get("model") or "vision-fallback"),
            confidence=float(ai_note.get("confidence", 0.5)),
            reasoning=f"Ticket {ticket.ticket_id} photo note (unverified): {ai_note.get('observation')}",
            action="IMAGE_ANALYSED",
            ticket_id=ticket.ticket_id,
            output_ref=f"attachments/{att.att_id}",
            trace_id=ticket.trace_id,
        )
        index_attachment(
            db,
            att,
            category=ticket.category,
            subcategory=ticket.subcategory,
            restricted=ticket.restricted,
            trace_id=ticket.trace_id,
        )

    log_human_audit(
        db,
        actor="CITIZEN" if user.role == "citizen" else "HUMAN",
        actor_id=user.user_id,
        action="IMAGE_ATTACHED",
        reasoning=f"Attached evidence photo {stored['att_id']} to ticket {ticket.ticket_id}.",
        ticket_id=ticket.ticket_id,
        output_ref=f"attachments/{stored['att_id']}",
        trace_id=ticket.trace_id,
        commit=True,
    )
    return {"attachment": {**stored, "ai_note": ai_note}}


@router.post("/tickets/{ticket_id}/attachments/{att_id}/vision-review")
@router.post("/grievances/{ticket_id}/attachments/{att_id}/vision-review")
def review_civic_photo_analysis(
    ticket_id: str,
    att_id: str,
    body: VisionReviewRequest,
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Record an authorized officer's confirmation or correction of provisional photo triage."""
    ticket = db.get(Ticket, ticket_id)
    attachment = db.get(Attachment, att_id)
    if ticket is None or attachment is None or attachment.ticket_id != ticket_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket attachment not found.")
    if user.role == "department" and ticket.department_id != user.department_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Ticket assigned to another department.")
    if (ticket.restricted or ticket.sensitive or ticket.identity_hiding) and user.role not in SENSITIVE_ROLES:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Sensitive Cell access is required.")
    if not isinstance(attachment.vision_note_json, dict):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="No provisional vision report is available.")
    if body.decision == "CORRECT" and not body.category_id and not body.severity:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A correction must include a category or severity.",
        )

    predicted = dict(attachment.vision_note_json)
    corrected: dict[str, Any] = {"decision": body.decision, "note": body.note.strip()}
    category = db.get(CategoryMaster, body.category_id) if body.category_id else None
    if body.category_id and category is None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Category not found.")
    if category is not None:
        corrected.update({
            "category_id": category.category_id,
            "category": category.category,
            "subcategory": category.subcategory,
            "department_id": category.responsible_department_id,
            "department": category.responsible_department,
        })
    if body.severity:
        corrected["severity"] = body.severity

    report = dict(predicted)
    if category is not None:
        report["suggested_category_id"] = category.category_id
        report["suggested_category"] = category.category
        report["suggested_subcategory"] = category.subcategory
        report["suggested_department_id"] = category.responsible_department_id
        report["suggested_department"] = category.responsible_department
    if isinstance(report.get("detected_issues"), list) and report["detected_issues"]:
        first_issue = dict(report["detected_issues"][0]) if isinstance(report["detected_issues"][0], dict) else {}
        if body.severity:
            first_issue["severity"] = body.severity
        if category is not None:
            first_issue.update({
                "category_id": category.category_id,
                "category": category.category,
                "subcategory": category.subcategory,
                "department_id": category.responsible_department_id,
                "department": category.responsible_department,
            })
        report["detected_issues"] = [first_issue, *report["detected_issues"][1:]]
    report["human_review"] = {
        **corrected,
        "reviewed_by": user.user_id,
        "reviewed_at": datetime.now(timezone.utc).isoformat(),
        "role": user.role,
        "verified_scope": "visual-triage classification only",
        "routing_updated": False,
    }
    report["human_review_required"] = False
    attachment.vision_note_json = report
    db.add(VisionFeedback(
        feedback_id=f"VFB-{uuid.uuid4().hex[:14].upper()}",
        att_id=att_id,
        ticket_id=ticket_id,
        model_name=str(predicted.get("model") or "unknown"),
        predicted_json=predicted,
        corrected_json=corrected,
        reviewed_by=user.user_id,
        review_note=body.note.strip(),
    ))
    now = datetime.now(timezone.utc)
    db.add(TicketTimeline(
        event_id=f"TL-{uuid.uuid4().hex[:16].upper()}",
        ticket_id=ticket.ticket_id,
        incident_id=ticket.incident_id,
        event_type="VISION_TRIAGE_REVIEWED",
        actor="DEPARTMENT" if user.role == "department" else "HUMAN",
        actor_id=user.user_id,
        actor_role=user.role,
        reasoning=f"Officer {'confirmed' if body.decision == 'CONFIRM' else 'corrected'} provisional civic-photo triage for attachment {att_id}.",
        details_json={"att_id": att_id, "decision": body.decision, "category_id": body.category_id,
                      "severity": body.severity},
        created_at=now,
    ))
    log_human_audit(
        db,
        actor="DEPARTMENT" if user.role == "department" else "HUMAN",
        actor_id=user.user_id,
        action="VISION_TRIAGE_REVIEWED",
        reasoning=f"{body.decision} provisional vision triage for attachment {att_id}: {body.note.strip()}",
        ticket_id=ticket.ticket_id,
        output_ref=f"attachments/{att_id}",
        trace_id=ticket.trace_id,
        commit=True,
    )
    return {"ok": True, "att_id": att_id, "human_review": report["human_review"]}


@router.post("/tickets/{ticket_id}/confirm-resolution")
@router.post("/grievances/{ticket_id}/confirm-resolution")
def confirm_resolution(
    ticket_id: str,
    body: ConfirmResolutionRequest | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Citizen confirms proposed/completed resolution -> closes ticket under CITIZEN actor."""
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
    if ticket.user_id != user.user_id and user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the ticket owner may confirm resolution.")

    req = body or ConfirmResolutionRequest()
    res = handle_citizen_confirm_resolution(db, ticket=ticket, citizen_user=user, note=req.note)
    db.commit()
    db.refresh(ticket)
    try:
        from app.services.accountability import apply_positive_reward_if_eligible

        apply_positive_reward_if_eligible(db, ticket=ticket, actor_id=user.user_id)
        db.commit()
    except Exception as exc:
        import logging

        logging.getLogger("voice2fix.api.grievances").warning(
            "On-time reward hook skipped for %s: %s", ticket.ticket_id, type(exc).__name__
        )
    return {"ok": True, "ticket": _serialize_ticket_for_caller(ticket, user.role, user.user_id), "result": res}


@router.post("/tickets/{ticket_id}/dispute")
@router.post("/grievances/{ticket_id}/dispute")
def dispute_resolution(
    ticket_id: str,
    body: DisputeRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Citizen disputes resolution -> auto-reopens ticket into Human Review (Policy R-09)."""
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
    if ticket.user_id != user.user_id and user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the ticket owner may dispute resolution.")

    scanned = scan(body.reason)
    if scanned.flagged:
        analyze_and_guard_input(db, text=body.reason, user_id=user.user_id, authenticated_role=user.role, grievance_id=ticket.ticket_id)
    reason = scanned.genuine or "Citizen disputed the resolution."
    try:
        res = handle_citizen_dispute(db, ticket=ticket, citizen_user=user, reason=reason)
    except EscalationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    db.commit()
    db.refresh(ticket)
    try:
        from app.services.accountability import apply_reopen_penalty

        apply_reopen_penalty(
            db,
            ticket=ticket,
            reopen_number=max(1, int(ticket.reopen_count or 1)),
            actor_id=user.user_id,
            reason=reason,
        )
    except Exception as exc:
        import logging

        logging.getLogger("voice2fix.api.grievances").warning(
            "Reopen penalty hook skipped for %s: %s", ticket.ticket_id, type(exc).__name__
        )
    return {"ok": True, "ticket": _serialize_ticket_for_caller(ticket, user.role, user.user_id), "result": res}


@router.patch("/tickets/{ticket_id}/status")
@router.post("/tickets/{ticket_id}/status")
@router.patch("/grievances/{ticket_id}/status")
@router.post("/grievances/{ticket_id}/status")
def update_ticket_status(
    ticket_id: str,
    body: StatusUpdateRequest,
    actor: ActorPrincipal = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Update ticket status via Single Tool Gateway (blocks AI_SYSTEM closing sensitive tickets!)."""
    if actor.actor_type == "CITIZEN":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Citizens use confirm-resolution or dispute endpoints.")
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")

    target_status = body.status.strip().upper()
    tool_name = "ticket.close" if target_status in {"CLOSED", "CLOSED_AUTO"} else "ticket.update_status"
    try:
        res = execute_tool(
            db,
            tool=tool_name,
            params={"ticket_id": ticket_id, "status": target_status, "resolution_text": body.resolution_text},
            actor_type=actor.actor_type,
            actor_id=actor.actor_id,
            actor_role=actor.role,
            ticket_id=ticket_id,
            reasoning=body.reason or f"Status update to {target_status}",
            model=f"agent:{actor.agent_name}" if actor.actor_type == "AI_SYSTEM" else None,
            confidence=0.9 if actor.actor_type == "AI_SYSTEM" else None,
        )
        db.commit()
        db.refresh(ticket)
        return {"ok": True, "result": res, "status": ticket.status}
    except PolicyGuardrailError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=exc.message) from exc
    except ToolGatewayError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.post("/tickets/{ticket_id}/assign")
@router.post("/grievances/{ticket_id}/assign")
def assign_ticket_endpoint(
    ticket_id: str,
    body: AssignTicketRequest,
    user: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Assign ticket department/assignee through Single Tool Gateway."""
    try:
        res = execute_tool(
            db,
            tool="ticket.assign",
            params={
                "ticket_id": ticket_id,
                "department_id": body.department_id,
                "assignee_id": body.assignee_id,
            },
            actor_type="HUMAN" if user.role != "department" else "DEPARTMENT",
            actor_id=user.user_id,
            actor_role=user.role,
            ticket_id=ticket_id,
            reasoning=body.reason,
        )
        db.commit()
        return {"ok": True, "result": res}
    except ToolGatewayError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.post("/tickets/{ticket_id}/unlink-request")
@router.post("/grievances/{ticket_id}/unlink-request")
def request_unlink_ticket(
    ticket_id: str,
    body: UnlinkRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Citizen submits 'this is a different issue' unlink request for human review."""
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
    if user.role == "citizen" and ticket.user_id != user.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized.")

    execute_tool(
        db,
        tool="ticket.add_timeline",
        params={"ticket_id": ticket_id, "event_type": "UNLINK_REQUESTED", "note": f"Citizen requested incident unlink: {body.reason}"},
        actor_type="CITIZEN",
        actor_id=user.user_id,
        actor_role=user.role,
        ticket_id=ticket_id,
        reasoning=body.reason,
    )
    db.commit()
    return {"ok": True, "message": "Unlink request flagged for human Command Centre review."}
