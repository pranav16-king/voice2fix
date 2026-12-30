"""Civic Impact Intelligence endpoints. Aggregates carry no citizen text, identity or coordinates."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.agents.predictive import civic_impact as engine
from app.core.audit import log_ai_audit, log_human_audit
from app.core.database import get_db
from app.core.mongo import get_mongo_database
from app.core.mongo_orm import Session
from app.core.rbac import SENSITIVE_ROLES, require_department_or_staff
from app.core.tracing import trace_span
from app.db.models import Department, User
from app.services import response_requests

router = APIRouter(prefix="/api/civic", tags=["civic-impact"])

DISCLAIMER = ("Civic Impact is a decision aid built from recorded complaint information. Weights and bands are "
              "configurable demonstration assumptions, not official standards. It does not replace ticket priority or SLA.")


def _actions():
    collection = get_mongo_database()["civic_actions"]
    collection.create_index("incident_id")
    return collection


def _record_changes(db: Session, items: list[dict[str, Any]]) -> None:
    """Keep the evidence behind each score, and audit it when it changes."""
    store = get_mongo_database()["civic_snapshots"]
    previous = {d["_id"]: d["fingerprint"] for d in store.find({}, {"fingerprint": 1})}
    changed = []
    for item in items:
        basis = {"score": item["score"], "factors": {k: [v["score"], v["evidence"]] for k, v in item["factors"].items()}}
        mark = hashlib.sha256(json.dumps(basis, sort_keys=True).encode()).hexdigest()
        if previous.get(item["incident_id"]) != mark:
            changed.append((item, mark, basis))
    if not changed:
        return
    with trace_span("agent_5.predictive_sla", metadata={"operation": "civic_impact", "analysed": len(items),
                    "changed": len(changed),
                    "missing_data": sum(1 for i in items if i["missing_factors"])}) as span:
        for item, mark, basis in changed:
            store.replace_one({"_id": item["incident_id"]}, {
                "_id": item["incident_id"], "fingerprint": mark, "basis": basis, "calculation": item["calculation"],
                "at": datetime.now(timezone.utc).isoformat()}, upsert=True)
            log_ai_audit(db, agent="predictive", model="civic_impact_rules_v1",
                         confidence={"HIGH": 0.8, "MEDIUM": 0.6, "LOW": 0.35}[item["confidence"]],
                         reasoning=f"Civic impact {item['score']} ({item['state']}). {item['calculation']}",
                         action="CIVIC_IMPACT_SCORED", incident_id=item["incident_id"])
        span.update(output={"changed": len(changed)})
    db.commit()


def _analysed(db: Session, user: User) -> tuple[list[dict[str, Any]], dict[str, engine.Problem]]:
    problems, resolved, history = engine.load_problems(db)
    acted = {d["incident_id"] for d in _actions().find({}, {"incident_id": 1})}
    now = datetime.now(timezone.utc)
    items = [engine.analyse(p, resolved, history, acted=p.incident_id in acted, now=now) for p in problems]
    _record_changes(db, items)
    if user.role == "department":
        items = [i for i in items if user.department_id and i["department_id"] == user.department_id]
    if user.role not in SENSITIVE_ROLES:
        items = [i for i in items if not i["restricted"]]
    items.sort(key=engine.rank_key, reverse=True)
    return items, {p.incident_id: p for p in problems}


def _summary(item: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in item.items() if k not in {"factors"}}


def _meta() -> dict[str, Any]:
    return {"disclaimer": DISCLAIMER, "uses_synthetic_history": engine.get_settings().civic_uses_synthetic_history,
            "weights": engine.weights()}


@router.get("/overview")
def overview(user: User = Depends(require_department_or_staff), db: Session = Depends(get_db)) -> dict[str, Any]:
    items, _ = _analysed(db, user)
    current = [i for i in items if i["open"]]  # same population as the ranked list
    count = lambda test: sum(1 for i in current if test(i))
    return {
        "total": len(items), "open": len(current),
        "critical": count(lambda i: i["band"] == "CRITICAL"), "high": count(lambda i: i["band"] == "HIGH"),
        "medium": count(lambda i: i["band"] == "MEDIUM"), "low": count(lambda i: i["band"] == "LOW"),
        "incomplete_evidence": count(lambda i: i["state"] != "COMPLETE"),
        "requires_attention": count(lambda i: bool(i["alerts"])), **_meta(),
    }


@router.get("/incidents")
def incidents(
    band: str | None = None, department_id: str | None = None, category: str | None = None,
    locality: str | None = None, attention: bool = False, include_resolved: bool = False,
    limit: int = Query(default=20, ge=1, le=100), offset: int = Query(default=0, ge=0),
    user: User = Depends(require_department_or_staff), db: Session = Depends(get_db),
) -> dict[str, Any]:
    items, _ = _analysed(db, user)
    rows = [i for i in items
            if (include_resolved or i["open"])
            and (not band or i["band"] == band.upper())
            and (not department_id or i["department_id"] == department_id)
            and (not category or i["category"].lower() == category.lower())
            and (not locality or i["locality"].lower() == locality.lower())
            and (not attention or i["alerts"])]
    return {"total": len(rows), "incidents": [_summary(i) for i in rows[offset:offset + limit]], **_meta()}


def _find(db: Session, incident_id: str, user: User) -> tuple[dict[str, Any], engine.Problem]:
    items, problems = _analysed(db, user)
    item = next((i for i in items if i["incident_id"] == incident_id), None)
    if item is None:  # hidden and missing look the same
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Incident not found.")
    return item, problems[incident_id]


@router.get("/incidents/{incident_id}")
def incident_detail(incident_id: str, user: User = Depends(require_department_or_staff),
                    db: Session = Depends(get_db)) -> dict[str, Any]:
    item, problem = _find(db, incident_id, user)
    history = [{"ticket_id": t.ticket_id, "resolved_at": t.resolved_at.isoformat() if t.resolved_at else None,
                "reopened": int(t.reopen_count or 0)} for t in problem.tickets if t.resolved_at or t.reopen_count]
    return {
        **item,
        "complaints": [{"ticket_id": t.ticket_id, "status": t.status, "priority": t.priority_band,
                        "reported_at": t.created_at.isoformat() if t.created_at else None} for t in problem.tickets],
        "possible_associations": problem.possible_links,
        "resolution_history": history,
        "actions": [{k: v for k, v in a.items() if k != "_id"}
                    for a in sorted(_actions().find({"incident_id": incident_id}), key=lambda a: a["at"])],
        **_meta(),
    }


@router.get("/hotspots")
def hotspots(user: User = Depends(require_department_or_staff), db: Session = Depends(get_db)) -> dict[str, Any]:
    items, _ = _analysed(db, user)
    areas: dict[tuple[str, str], dict[str, Any]] = {}
    for i in items:
        if not i["open"] or not (i["taluka"] or i["locality"]):
            continue
        area = areas.setdefault((i["taluka"], i["locality"]), {
            "taluka": i["taluka"], "locality": i["locality"], "incidents": 0, "critical": 0, "high": 0,
            "repeated": 0, "complaints": 0, "max_score": 0, "categories": []})
        area["incidents"] += 1
        area["complaints"] += i["complaint_count"]
        area["critical"] += i["band"] == "CRITICAL"
        area["high"] += i["band"] == "HIGH"
        area["repeated"] += bool(i["factors"]["recurrence"].get("live_repeat"))
        area["max_score"] = max(area["max_score"], i["score"] or 0)
        if i["category"] not in area["categories"]:
            area["categories"].append(i["category"])
    return {"areas": sorted(areas.values(), key=lambda a: (a["max_score"], a["incidents"]), reverse=True), **_meta()}


@router.get("/alerts")
def alerts(limit: int = Query(default=50, ge=1, le=200), user: User = Depends(require_department_or_staff),
           db: Session = Depends(get_db)) -> dict[str, Any]:
    items, _ = _analysed(db, user)
    flagged = [i for i in items if i["alerts"]]
    keys = ("incident_id", "category", "locality", "department", "score", "band", "state", "alerts", "next_step")
    return {"total": len(flagged), "alerts": [{k: i[k] for k in keys} for i in flagged[:limit]], **_meta()}


class Action(BaseModel):
    action: Literal["ACKNOWLEDGE", "REQUEST_INFORMATION", "RECOMMEND_INSPECTION", "FORWARD", "DECISION"]
    reason: str = Field(min_length=5, max_length=500)
    department_id: str | None = Field(default=None, max_length=32)


@router.post("/incidents/{incident_id}/actions", status_code=status.HTTP_201_CREATED)
def record_action(incident_id: str, body: Action, user: User = Depends(require_department_or_staff),
                  db: Session = Depends(get_db)) -> dict[str, Any]:
    """Record what an officer decided. Never creates a work order or changes a grievance's status."""
    item, problem = _find(db, incident_id, user)
    anchor = problem.tickets[0]
    target = body.department_id or anchor.department_id
    if body.department_id and db.get(Department, body.department_id) is None:
        raise HTTPException(422, "Unknown department.")
    if body.action == "FORWARD" and not body.department_id:
        raise HTTPException(422, "Choose the department to forward to.")
    reply_id = None
    if body.action in {"FORWARD", "REQUEST_INFORMATION"}:
        senior = response_requests.senior_for(db, target)
        reply_id = response_requests.create(
            db, anchor, kind=response_requests.SENIOR_QUERY, assignee=senior, actor=user,
            note=f"{body.action.replace('_', ' ').title()} for {incident_id}: {body.reason}")["request_id"]
    entry = {"_id": f"CIA-{uuid.uuid4().hex[:10].upper()}", "incident_id": incident_id, "action": body.action,
             "reason": body.reason, "by": user.user_id, "role": user.role, "department_id": target,
             "score_at_action": item["score"], "reply_request_id": reply_id,
             "at": datetime.now(timezone.utc).isoformat()}
    with trace_span("agent_5.predictive_sla", metadata={"operation": "civic_officer_action", "action": body.action,
                    "incident_id": incident_id, "score": item["score"], "state": item["state"]}):
        _actions().insert_one(dict(entry))
    log_human_audit(db, actor="HUMAN", actor_id=user.user_id, action=f"CIVIC_{body.action}",
                    reasoning=f"{incident_id}: {body.reason}", ticket_id=anchor.ticket_id,
                    trace_id=anchor.trace_id)
    db.commit()
    return {k: v for k, v in entry.items() if k != "_id"}
