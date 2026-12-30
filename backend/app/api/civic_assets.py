"""Civic asset registry, maintenance history and rule-based risk proposals."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.core.audit import log_human_audit
from app.core.database import get_db
from app.core.mongo_orm import Session
from app.core.rbac import STAFF_ROLES, require_admin, require_department_or_staff
from app.db.models import CivicAsset, CivicAssetEvent, Department, PreventiveInspection, Ticket, TicketTimeline, User, WorkOrder

router = APIRouter(prefix="/api", tags=["civic-asset-registry"])
_CLOSED = {"RESOLVED", "RESOLVED_PENDING_CITIZEN", "CLOSED", "CLOSED_AUTO", "COMPLETED", "REJECTED", "CANCELLED"}


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


class AssetCreate(BaseModel):
    asset_id: str | None = Field(default=None, min_length=3, max_length=64)
    asset_type: str = Field(min_length=2, max_length=80)
    name: str = Field(min_length=2, max_length=160)
    department_id: str = Field(min_length=2, max_length=32)
    ward_id: str = Field(default="", max_length=64)
    location_id: str = Field(default="", max_length=120)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    criticality: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = "MEDIUM"
    condition_score: float = Field(default=100, ge=0, le=100)
    installed_at: datetime | None = None
    next_inspection_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class AssetUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    asset_type: str | None = Field(default=None, min_length=2, max_length=80)
    department_id: str | None = Field(default=None, min_length=2, max_length=32)
    ward_id: str | None = Field(default=None, max_length=64)
    location_id: str | None = Field(default=None, max_length=120)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    criticality: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] | None = None
    condition_score: float | None = Field(default=None, ge=0, le=100)
    status: Literal["ACTIVE", "UNDER_REPAIR", "RETIRED", "DECOMMISSIONED"] | None = None
    next_inspection_at: datetime | None = None
    metadata: dict[str, Any] | None = None


class AssetEventCreate(BaseModel):
    event_type: Literal["INSPECTION", "MAINTENANCE", "REPAIR", "GRIEVANCE_LINKED", "STATUS_CHANGE"]
    summary: str = Field(min_length=4, max_length=1000)
    condition_score: float | None = Field(default=None, ge=0, le=100)
    ticket_id: str | None = Field(default=None, max_length=64)
    work_order_id: str | None = Field(default=None, max_length=64)
    evidence_urls: list[str] = Field(default_factory=list, max_length=10)


def _asset_json(asset: CivicAsset) -> dict[str, Any]:
    return {
        "asset_id": asset.asset_id,
        "asset_type": asset.asset_type,
        "name": asset.name,
        "department_id": asset.department_id,
        "ward_id": asset.ward_id,
        "location_id": asset.location_id,
        "latitude": asset.latitude,
        "longitude": asset.longitude,
        "criticality": asset.criticality,
        "condition_score": asset.condition_score,
        "status": asset.status,
        "installed_at": asset.installed_at.isoformat() if asset.installed_at else None,
        "last_inspected_at": asset.last_inspected_at.isoformat() if asset.last_inspected_at else None,
        "next_inspection_at": asset.next_inspection_at.isoformat() if asset.next_inspection_at else None,
        "metadata": dict(asset.metadata_json or {}),
        "created_at": asset.created_at.isoformat() if asset.created_at else None,
        "updated_at": asset.updated_at.isoformat() if asset.updated_at else None,
    }


def _check_department_access(user: User, department_id: str) -> None:
    if user.role == "department" and user.department_id != department_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Department access denied.")
    if user.role not in STAFF_ROLES and user.role != "department":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Staff access required.")


def _get_asset(db: Session, asset_id: str) -> CivicAsset:
    asset = db.get(CivicAsset, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Civic asset not found.")
    return asset


def _risk_record(db: Session, asset: CivicAsset, *, now: datetime) -> dict[str, Any]:
    linked = db.query(Ticket).filter(Ticket.asset_id == asset.asset_id).all()
    window_start = now - timedelta(days=90)
    recent = [ticket for ticket in linked if _utc(ticket.created_at) and _utc(ticket.created_at) >= window_start]
    open_recent = [ticket for ticket in recent if str(ticket.status or "").upper() not in _CLOSED]
    asset_events = db.query(CivicAssetEvent).filter(CivicAssetEvent.asset_id == asset.asset_id).all()
    inspected = asset.last_inspected_at is not None or any(
        row.event_type in {"INSPECTION", "MAINTENANCE", "REPAIR"} for row in asset_events
    )
    if not inspected and not linked and asset.next_inspection_at is None:
        return {
            "asset_id": asset.asset_id,
            "asset_name": asset.name,
            "risk_score": None,
            "risk_band": "UNKNOWN",
            "confidence": "LOW",
            "method": "TRANSPARENT_RULE_BASED_MAINTENANCE_SIGNAL",
            "factors": [{"name": "baseline", "value": "missing", "risk_contribution": None}],
            "linked_grievances_90d": 0,
            "open_grievances_90d": 0,
            "recommendation": "Record a baseline inspection before estimating maintenance risk.",
            "human_review_required": True,
        }
    condition_risk = max(0.0, 100.0 - float(asset.condition_score or 0.0))
    repeat_risk = min(100.0, len(recent) * 20.0)
    due_at = _utc(asset.next_inspection_at)
    overdue_days = max(0, (now - due_at).days) if due_at else 0
    inspection_risk = min(100.0, overdue_days * 2.0)
    score = round(0.50 * condition_risk + 0.30 * repeat_risk + 0.20 * inspection_risk, 1)
    factors: list[dict[str, Any]] = [
        {"name": "condition", "value": asset.condition_score, "risk_contribution": round(condition_risk * 0.5, 1)},
        {"name": "linked_reports_90d", "value": len(recent), "risk_contribution": round(repeat_risk * 0.3, 1)},
        {"name": "inspection_overdue_days", "value": overdue_days, "risk_contribution": round(inspection_risk * 0.2, 1)},
    ]
    evidence_count = int(inspected) + int(bool(recent))
    confidence = "LOW" if evidence_count == 0 else "MEDIUM" if evidence_count == 1 else "HIGH"
    band = "HIGH" if score >= 65 else "MEDIUM" if score >= 35 else "LOW"
    return {
        "asset_id": asset.asset_id,
        "asset_name": asset.name,
        "risk_score": score,
        "risk_band": band,
        "confidence": confidence,
        "method": "TRANSPARENT_RULE_BASED_MAINTENANCE_SIGNAL",
        "factors": factors,
        "linked_grievances_90d": len(recent),
        "open_grievances_90d": len(open_recent),
        "recommendation": "Review this asset for inspection." if score >= 35 else "Continue routine monitoring.",
        "human_review_required": True,
    }


@router.get("/assets/registry")
def list_civic_assets(
    department_id: str | None = None,
    ward_id: str | None = None,
    q: str = Query(default="", max_length=120),
    actor: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = db.query(CivicAsset).all()
    if actor.role == "department":
        rows = [row for row in rows if row.department_id == actor.department_id]
    if department_id:
        _check_department_access(actor, department_id)
        rows = [row for row in rows if row.department_id == department_id]
    if ward_id:
        rows = [row for row in rows if row.ward_id.casefold() == ward_id.casefold()]
    needle = q.strip().casefold()
    if needle:
        rows = [row for row in rows if needle in " ".join((row.asset_id, row.name, row.asset_type, row.location_id, row.ward_id)).casefold()]
    rows.sort(key=lambda row: (row.department_id, row.ward_id, row.name.casefold(), row.asset_id))
    return {"assets": [_asset_json(row) for row in rows[:500]], "total": len(rows)}


@router.post("/assets/registry", status_code=status.HTTP_201_CREATED)
def create_civic_asset(body: AssetCreate, actor: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict[str, Any]:
    department = db.get(Department, body.department_id)
    if department is None or not department.is_active:
        raise HTTPException(status_code=422, detail="An active owning department is required.")
    asset_id = body.asset_id or f"AST-{uuid.uuid4().hex[:12].upper()}"
    if db.get(CivicAsset, asset_id) is not None:
        raise HTTPException(status_code=409, detail="That asset ID already exists.")
    asset = CivicAsset(
        asset_id=asset_id,
        asset_type=body.asset_type.strip(),
        name=body.name.strip(),
        department_id=body.department_id,
        ward_id=body.ward_id.strip(),
        location_id=body.location_id.strip(),
        latitude=body.latitude,
        longitude=body.longitude,
        criticality=body.criticality,
        condition_score=body.condition_score,
        installed_at=body.installed_at,
        next_inspection_at=body.next_inspection_at,
        metadata_json=body.metadata,
        created_by=actor.user_id,
    )
    db.add(asset)
    db.add(CivicAssetEvent(
        event_id=f"ASE-{uuid.uuid4().hex[:12].upper()}", asset_id=asset_id, event_type="STATUS_CHANGE",
        summary="Asset registered in Voice2Fix.", actor_id=actor.user_id,
    ))
    log_human_audit(db, actor_id=actor.user_id, action="CIVIC_ASSET_REGISTERED",
                    reasoning=f"Registered asset {asset_id} under department {body.department_id}.", output_ref=asset_id)
    db.commit()
    return {"asset": _asset_json(asset)}


@router.get("/assets/registry/risk")
def civic_asset_risk(actor: User = Depends(require_department_or_staff), db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.query(CivicAsset).all()
    if actor.role == "department":
        rows = [row for row in rows if row.department_id == actor.department_id]
    now = datetime.now(timezone.utc)
    risks = [_risk_record(db, row, now=now) for row in rows if row.status == "ACTIVE"]
    risks.sort(key=lambda row: (row["risk_score"] is None, -(row["risk_score"] or 0), row["asset_id"]))
    return {"signals": risks, "method": "transparent rule-based; not a trained failure predictor"}


@router.post("/assets/registry/risk/scan")
def create_asset_inspection_proposals(actor: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    proposals: list[PreventiveInspection] = []
    for asset in db.query(CivicAsset).all():
        if asset.status != "ACTIVE":
            continue
        signal = _risk_record(db, asset, now=now)
        if signal["risk_score"] is None or signal["risk_score"] < 35:
            continue
        existing = db.query(PreventiveInspection).filter(
            PreventiveInspection.asset_id == asset.asset_id,
            PreventiveInspection.status == "PENDING_REVIEW",
        ).first()
        if existing is not None:
            proposals.append(existing)
            continue
        record = PreventiveInspection(
            inspection_id=f"PIN-{uuid.uuid4().hex[:12].upper()}",
            asset_id=asset.asset_id,
            locality=asset.location_id,
            normalized_locality=asset.location_id.casefold(),
            pattern_type="ASSET_MAINTENANCE_RISK",
            root_cause_hypothesis="Asset risk signal only; root cause is not established.",
            uncertainty_summary=f"Rule-based risk score {signal['risk_score']} ({signal['risk_band']}); review before action.",
            proposed_action="Inspect the registered asset and record its condition and any required repair.",
            checklist_json=["Confirm asset identity", "Inspect current condition", "Record evidence", "Recommend repair or next inspection"],
            cited_case_ids_json=[ticket.ticket_id for ticket in db.query(Ticket).filter(Ticket.asset_id == asset.asset_id).all()],
            department_ids_json=[asset.department_id],
            departments_json=[{"department_id": asset.department_id}],
            status="PENDING_REVIEW",
            proposed_by="RULE_BASED_ASSET_SCAN",
            data_provenance="LIVE_ASSET_REGISTRY + LINKED_GRIEVANCE_HISTORY",
        )
        db.add(record)
        proposals.append(record)
    log_human_audit(db, actor_id=actor.user_id, action="CIVIC_ASSET_RISK_SCAN",
                    reasoning=f"Generated {len(proposals)} asset inspection proposal(s) for human review.")
    db.commit()
    return {"proposals_created_or_pending": len(proposals), "proposals": [
        {"inspection_id": item.inspection_id, "asset_id": item.asset_id, "status": item.status}
        for item in proposals
    ]}


@router.get("/assets/registry/{asset_id}")
def get_civic_asset(asset_id: str, actor: User = Depends(require_department_or_staff), db: Session = Depends(get_db)) -> dict[str, Any]:
    asset = _get_asset(db, asset_id)
    _check_department_access(actor, asset.department_id)
    events = db.query(CivicAssetEvent).filter(CivicAssetEvent.asset_id == asset_id).all()
    events.sort(key=lambda row: row.created_at or datetime.min.replace(tzinfo=timezone.utc))
    tickets = db.query(Ticket).filter(Ticket.asset_id == asset_id).all()
    return {
        "asset": _asset_json(asset),
        "events": [{
            "event_id": event.event_id, "event_type": event.event_type, "summary": event.summary,
            "ticket_id": event.ticket_id, "work_order_id": event.work_order_id,
            "condition_score": event.condition_score, "evidence_urls": list(event.evidence_urls_json or []),
            "actor_id": event.actor_id, "created_at": event.created_at.isoformat() if event.created_at else None,
        } for event in events],
        "linked_grievances": [{"ticket_id": ticket.ticket_id, "status": ticket.status,
                               "created_at": ticket.created_at.isoformat() if ticket.created_at else None} for ticket in tickets],
        "risk": _risk_record(db, asset, now=datetime.now(timezone.utc)),
    }


@router.patch("/assets/registry/{asset_id}")
def update_civic_asset(
    asset_id: str,
    body: AssetUpdate,
    actor: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    asset = _get_asset(db, asset_id)
    changes = body.model_dump(exclude_unset=True)
    if "department_id" in changes:
        department = db.get(Department, changes["department_id"])
        if department is None or not department.is_active:
            raise HTTPException(status_code=422, detail="An active owning department is required.")
    for key, value in changes.items():
        if key == "metadata":
            asset.metadata_json = value or {}
        else:
            setattr(asset, key, value)
    db.add(CivicAssetEvent(
        event_id=f"ASE-{uuid.uuid4().hex[:12].upper()}", asset_id=asset_id, event_type="STATUS_CHANGE",
        summary="Asset registry details updated.", actor_id=actor.user_id,
    ))
    log_human_audit(db, actor_id=actor.user_id, action="CIVIC_ASSET_UPDATED",
                    reasoning=f"Updated registered asset {asset_id}.", output_ref=asset_id)
    db.commit()
    return {"asset": _asset_json(asset)}


@router.post("/assets/registry/{asset_id}/events", status_code=status.HTTP_201_CREATED)
def add_civic_asset_event(
    asset_id: str,
    body: AssetEventCreate,
    actor: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    asset = _get_asset(db, asset_id)
    _check_department_access(actor, asset.department_id)
    ticket = db.get(Ticket, body.ticket_id) if body.ticket_id else None
    if body.ticket_id and ticket is None:
        raise HTTPException(status_code=404, detail="Linked grievance not found.")
    if ticket is not None and actor.role == "department":
        related = ticket.department_id == actor.department_id or ticket.lead_department_id == actor.department_id
        if body.work_order_id:
            related = related or db.query(WorkOrder).filter(
                WorkOrder.work_order_id == body.work_order_id,
                WorkOrder.ticket_id == ticket.ticket_id,
                WorkOrder.department_id == actor.department_id,
            ).first() is not None
        if not related:
            raise HTTPException(status_code=403, detail="The grievance is outside your department assignment.")
    if body.work_order_id:
        work_order = db.get(WorkOrder, body.work_order_id)
        if (work_order is None or work_order.department_id != asset.department_id
                or (body.ticket_id and work_order.ticket_id != body.ticket_id)):
            raise HTTPException(status_code=422, detail="The work order does not match the supplied grievance.")
    if ticket is not None and ticket.asset_id and ticket.asset_id != asset_id:
        raise HTTPException(status_code=409, detail="Grievance is already linked to another asset.")
    event = CivicAssetEvent(
        event_id=f"ASE-{uuid.uuid4().hex[:12].upper()}", asset_id=asset_id, event_type=body.event_type,
        ticket_id=body.ticket_id, work_order_id=body.work_order_id, condition_score=body.condition_score,
        summary=body.summary.strip(), evidence_urls_json=body.evidence_urls, actor_id=actor.user_id,
    )
    db.add(event)
    if ticket is not None and (ticket.asset_id is None or ticket.asset_id == asset_id):
        ticket.asset_id = asset_id
    if body.condition_score is not None:
        asset.condition_score = body.condition_score
    if body.event_type in {"INSPECTION", "MAINTENANCE", "REPAIR"}:
        asset.last_inspected_at = datetime.now(timezone.utc)
    log_human_audit(db, actor_id=actor.user_id, action="CIVIC_ASSET_EVENT_RECORDED",
                    reasoning=f"Recorded {body.event_type.lower()} event for asset {asset_id}.", output_ref=event.event_id)
    db.commit()
    return {"event_id": event.event_id, "asset_id": asset_id, "event_type": event.event_type}


@router.post("/assets/registry/{asset_id}/grievances/{ticket_id}")
def link_grievance_to_asset(
    asset_id: str,
    ticket_id: str,
    actor: User = Depends(require_department_or_staff),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    asset, ticket = _get_asset(db, asset_id), db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Grievance not found.")
    _check_department_access(actor, asset.department_id)
    if actor.role == "department" and ticket.department_id != actor.department_id and ticket.lead_department_id != actor.department_id:
        related = db.query(WorkOrder).filter(
            WorkOrder.ticket_id == ticket_id, WorkOrder.department_id == actor.department_id
        ).first()
        if related is None:
            raise HTTPException(status_code=403, detail="The grievance is outside your department assignment.")
    if ticket.asset_id and ticket.asset_id != asset_id:
        raise HTTPException(status_code=409, detail="Grievance is already linked to another asset.")
    ticket.asset_id = asset_id
    event = CivicAssetEvent(
        event_id=f"ASE-{uuid.uuid4().hex[:12].upper()}", asset_id=asset_id, event_type="GRIEVANCE_LINKED",
        ticket_id=ticket_id, summary=f"Grievance {ticket_id} linked to this asset.", actor_id=actor.user_id,
    )
    db.add(event)
    db.add(TicketTimeline(
        event_id=f"EVT-{uuid.uuid4().hex[:12].upper()}", ticket_id=ticket_id, incident_id=ticket.incident_id,
        event_type="CIVIC_ASSET_LINKED", actor="HUMAN", actor_id=actor.user_id, actor_role=actor.role,
        reasoning=f"Linked grievance to civic asset {asset_id}.", details_json={"asset_id": asset_id}, trace_id=ticket.trace_id,
    ))
    log_human_audit(db, actor_id=actor.user_id, action="GRIEVANCE_LINKED_TO_CIVIC_ASSET",
                    reasoning=f"Linked grievance {ticket_id} to asset {asset_id}.", ticket_id=ticket_id, output_ref=asset_id)
    db.commit()
    return {"ticket_id": ticket_id, "asset_id": asset_id, "linked": True}
