"""Extension 04: the same problem coming back.

Grievances are linked, never merged: each keeps its own ID, status and history. A reviewer
can unlink a wrong match (it stays unlinked) and record what they think actually happened.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from typing import Any

from rapidfuzz import fuzz

from app.agents.predictive.hotspots import classify_episode_sequence
from app.core.config import get_settings
from app.core.mongo import get_mongo_database
from app.core.mongo_orm import Session
from app.db.models import Ticket, User, WorkOrder
from app.services import response_requests as requests

CAUSES = ("UNKNOWN", "REPAIR_FAILED", "NEW_DAMAGE", "REPAIR_INCOMPLETE", "WRONGLY_LINKED")
_RESOLVED = {"RESOLVED", "RESOLVED_PENDING_CITIZEN", "CLOSED", "CLOSED_AUTO", "COMPLETED"}


def _issues():
    return get_mongo_database()["recurring_issues"]


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def same_problem(a: Ticket, b: Ticket) -> bool:
    """Same category and either nearby coordinates or, without them, the same described place."""
    from app.agents.duplicate.agent import _haversine_meters

    settings = get_settings()
    if a.category_id != b.category_id or a.subcategory != b.subcategory:
        return False
    if None not in (a.latitude, a.longitude, b.latitude, b.longitude):
        return _haversine_meters(float(a.latitude), float(a.longitude), float(b.latitude),
                                 float(b.longitude)) <= settings.recurrence_radius_m
    place_a, place_b = (a.location or "").strip(), (b.location or "").strip()
    threshold = settings.recurrence_text_similarity
    if not place_a or not place_b or fuzz.token_set_ratio(place_a.lower(), place_b.lower()) < 90:
        return False
    return fuzz.token_set_ratio((a.description_scrubbed or "").lower(),
                                (b.description_scrubbed or "").lower()) >= threshold


def _groups(tickets: list[Ticket]) -> list[list[Ticket]]:
    groups: list[list[Ticket]] = []
    for ticket in sorted(tickets, key=lambda t: (_utc(t.created_at), t.ticket_id)):
        home = next((g for g in groups if any(same_problem(ticket, other) for other in g)), None)
        if home is None:
            groups.append([ticket])
        else:
            home.append(ticket)
    return groups


def _attempts(ticket: Ticket) -> int:
    """Repairs that were claimed on this grievance, including ones the citizen rejected."""
    return int(ticket.reopen_count or 0) + (1 if ticket.status in _RESOLVED else 0)


def _build(db: Session, issue: dict[str, Any], members: list[Ticket]) -> None:
    from app.services.field_verification import for_ticket
    settings = get_settings()
    window_days = int(settings.repair_durability_window_days)
    timeline, failures, resolved_dates = [], 0, []
    durability_events: list[dict[str, Any]] = []
    for index, t in enumerate(members):
        created = _utc(t.created_at)
        earlier = [m for m in members[:index] if m.resolved_at and _utc(m.resolved_at) <= created]
        failures += int(bool(earlier)) + int(t.reopen_count or 0)
        timeline.append({"at": created.isoformat(), "ticket_id": t.ticket_id,
                         "event": "Reported again after an earlier repair" if earlier else "Problem reported"})
        for previous in earlier:
            resolved = _utc(previous.resolved_at)
            if resolved and created and timedelta(0) <= created - resolved <= timedelta(days=window_days):
                durability_events.append({"ticket_id": t.ticket_id, "prior_ticket_id": previous.ticket_id,
                    "resolved_at": resolved.isoformat(), "reported_at": created.isoformat(), "window_days": window_days})
        if t.reopen_count:
            timeline.append({"at": created.isoformat(), "ticket_id": t.ticket_id,
                "event": f"Citizen reopened it {t.reopen_count} time(s)"})
        if t.resolved_at:
            resolved_dates.append(_utc(t.resolved_at))
            timeline.append({"at": _utc(t.resolved_at).isoformat(), "ticket_id": t.ticket_id, "event": "Repair marked completed"})
        for case in for_ticket(t.ticket_id):
            timeline.append({"at": case["created_at"], "ticket_id": t.ticket_id,
                "event": f"Field evidence {case['evidence_id']}: {case['review_status'].replace('_', ' ').lower()}"})
    ids = [t.ticket_id for t in members]
    orders = db.query(WorkOrder).filter(WorkOrder.ticket_id.in_(ids)).all() if ids else []
    repair_history = []
    for order in orders:
        completed = _utc(order.verified_at or order.completed_at)
        if completed:
            repair_history.append({"work_order_id": order.work_order_id, "ticket_id": order.ticket_id,
                "status": order.status, "task_type": order.task_type, "completed_at": completed.isoformat()})
    repair_history.sort(key=lambda row: row["completed_at"])
    by_ticket: dict[str, list[dict[str, Any]]] = {}
    for row in repair_history:
        by_ticket.setdefault(row["ticket_id"], []).append(row)
    for event in durability_events:
        prior_orders = [row for row in by_ticket.get(event["prior_ticket_id"], [])
                        if row["completed_at"] <= event["reported_at"]]
        if prior_orders:
            event["prior_work_order_id"] = prior_orders[-1]["work_order_id"]
    latest = members[-1]
    # One rule, shared with the hotspot analysis, decides "same incident" against "came back".
    pattern = classify_episode_sequence([{
        "case_id": t.ticket_id, "category_id": t.category_id, "incident_id": t.incident_id,
        "submitted_date": _utc(t.created_at).date(),
        "resolved_date": _utc(t.resolved_at).date() if t.resolved_at else None,
        "reopened": bool(t.reopen_count), "status": t.status,
    } for t in members])
    if failures:
        kind = "REPEAT_FAILURE"
        observation = "A similar problem has been reported after earlier repair attempts at this location."
        recommendation = ("Senior departmental review, a permanent-fix inspection and corrective action are "
                          "recommended rather than another temporary repair.")
    elif pattern["is_recurring"]:
        kind = "RECURRING"
        observation = "Separate incidents of a similar problem have been reported here over time."
        recommendation = "A preventive inspection is recommended. The cause is not yet established."
    else:
        kind = "SIMILAR_REPORTS"
        observation = "Several citizens have reported a similar problem near the same place."
        recommendation = "Handle these together on one site visit."
    issue.update(
        pattern_type=pattern["pattern_type"], independent_incidents=pattern["independent_incidents"],
        pattern_explanation=pattern["explanation"], kind=kind, location=latest.location or latest.broad_location_locality or "Location not named",
        category=latest.category, subcategory=latest.subcategory, department_id=latest.department_id,
        department=latest.department, assignee_id=latest.assignee_id, ticket_ids=ids, grievance_count=len(members),
        first_reported=_utc(members[0].created_at).isoformat(), last_reported=_utc(latest.created_at).isoformat(),
        last_resolved=max(resolved_dates).isoformat() if resolved_dates else None, repeat_failures=failures,
        repair_attempts=sum(_attempts(t) for t in members), high_recurrence=len(members) + failures >= 3,
        status="UNRESOLVED" if any(t.status not in _RESOLVED for t in members) else "RESOLVED",
        reopened=any(t.reopen_count for t in members), observation=observation, recommendation=recommendation,
        previous_officers=sorted({t.assignee_id for t in members[:-1] if t.assignee_id}),
        durability_window_days=window_days, durability_events=durability_events,
        reinspection_recommended=bool(durability_events), repair_history=repair_history,
        timeline=sorted(timeline, key=lambda e: e["at"]))


def detect(db: Session) -> list[dict[str, Any]]:
    """Refresh every recurring issue from current grievances. Safe to run repeatedly."""
    tickets = [t for t in db.query(Ticket).all() if not (t.sensitive or t.restricted or t.identity_hiding)]
    by_id = {t.ticket_id: t for t in tickets}
    issues = {d["_id"]: d for d in _issues().find({})}
    for group in _groups(tickets):
        ids = {t.ticket_id for t in group}
        issue = next((i for i in issues.values() if ids & (set(i["ticket_ids"]) | set(i["manual"]))), None)
        if issue is None:
            if len(group) < 2 and not group[0].reopen_count:
                continue
            issue_id = "REC-" + hashlib.sha256(group[0].ticket_id.encode()).hexdigest()[:8].upper()
            issue = {"_id": issue_id, "issue_id": issue_id, "ticket_ids": [], "excluded": [], "manual": [],
                     "cause": "UNKNOWN", "notes": []}
            issues[issue_id] = issue
        issue.setdefault("_found", set()).update(ids)
    for issue_id, issue in issues.items():
        found = issue.pop("_found", set()) | set(issue["manual"])
        members = sorted((by_id[i] for i in found - set(issue["excluded"]) if i in by_id),
                         key=lambda t: (_utc(t.created_at), t.ticket_id))
        if not members:
            issue.update(ticket_ids=[], grievance_count=0, status="DISMISSED")
        else:
            known = set(issue["ticket_ids"])
            _build(db, issue, members)
            if len(members) == 1 and not issue["repeat_failures"]:
                issue["status"] = "DISMISSED"
            elif issue["kind"] == "REPEAT_FAILURE" and set(issue["ticket_ids"]) - known:
                latest = members[-1]
                requests.notify(db, latest, requests.senior_for(db, latest.department_id),
                                key=f"{issue_id}-{latest.ticket_id}",
                                message=f"Repeat failure at {issue['location']}: {issue_id} now links "
                                        f"{len(members)} grievances.")
                requests.record(db, latest, "RECURRING_ISSUE_LINKED", None,
                                f"{latest.ticket_id} linked to recurring issue {issue_id}.", issue_id=issue_id)
        _issues().replace_one({"_id": issue_id}, issue, upsert=True)
    db.commit()
    return [i for i in issues.values() if i["status"] != "DISMISSED"]


def get(issue_id: str) -> dict[str, Any]:
    doc = _issues().find_one({"_id": issue_id})
    if not doc:
        raise requests.RequestError("Recurring issue not found.", 404)
    return doc


def adjust(db: Session, issue_id: str, user: User, *, action: str, ticket_id: str | None, cause: str | None,
           remarks: str) -> dict[str, Any]:
    issue = get(issue_id)
    if action not in {"assess", "link", "unlink", "reinspect"}:
        raise requests.RequestError("Unsupported recurring-issue action.", 422)
    work_order_id = None
    if action == "assess":
        if cause not in CAUSES:
            raise requests.RequestError(f"Cause must be one of {', '.join(CAUSES)}.", 422)
        issue["cause"] = cause
    elif action == "reinspect":
        ticket_id = ticket_id or ((issue.get("ticket_ids") or [""])[-1])
        if ticket_id not in (issue.get("ticket_ids") or []):
            raise requests.RequestError("Choose a grievance already linked to this recurring issue.", 422)
        ticket = db.get(Ticket, ticket_id)
        if ticket is None:
            raise requests.RequestError("Grievance not found.", 404)
        if ticket.sensitive or ticket.restricted or ticket.identity_hiding:
            raise requests.RequestError("Restricted grievances cannot receive a routine reinspection.", 403)
        history = issue.get("repair_history") or []
        prior = next((row for row in reversed(history) if row.get("ticket_id") != ticket_id), None)
        prior_id = prior.get("work_order_id") if prior else None
        durability_event = next((event for event in reversed(issue.get("durability_events") or [])
                                 if event.get("ticket_id") == ticket_id), {})
        prior_ticket_id = prior.get("ticket_id") if prior else durability_event.get("prior_ticket_id")
        key = f"{issue_id}:REINSPECTION:{ticket_id}"
        order = db.query(WorkOrder).filter(WorkOrder.idempotency_key == key).first()
        if order is None:
            settings = get_settings()
            now = requests.now_utc()
            work_order_id = "WO-REI-" + hashlib.sha256(key.encode()).hexdigest()[:12].upper()
            order = WorkOrder(work_order_id=work_order_id, incident_id=ticket.incident_id or "",
                ticket_id=ticket.ticket_id, department_id=ticket.department_id, department=ticket.department,
                assignee_id=ticket.assignee_id, status="ASSIGNED" if ticket.assignee_id else "READY",
                notes=remarks, issue_id=None,
                task_type="REINSPECTION", sla_hours=settings.repair_reinspection_sla_hours, routing_approved=True,
                due_at=now + timedelta(hours=settings.repair_reinspection_sla_hours), idempotency_key=key,
                source_context=(f"recurring_issue_id={issue_id}; prior_ticket_id={prior_ticket_id or 'not-recorded'}; "
                                f"prior_work_order_id={prior_id or 'not-recorded'}"))
            db.add(order)
            db.flush()
        work_order_id = order.work_order_id
        requests_for_issue = issue.get("reinspection_requests")
        if not isinstance(requests_for_issue, list):
            requests_for_issue = []
            issue["reinspection_requests"] = requests_for_issue
        if not any(row.get("work_order_id") == work_order_id for row in requests_for_issue):
            requests_for_issue.append({"work_order_id": work_order_id, "ticket_id": ticket_id,
                "prior_ticket_id": prior_ticket_id, "prior_work_order_id": prior_id,
                "created_at": requests.now_utc().isoformat(),
                "requested_by": user.user_id, "status": order.status})
    else:
        ticket = db.get(Ticket, ticket_id or "")
        if ticket is None:
            raise requests.RequestError("Grievance not found.", 404)
        if action == "unlink":
            issue["excluded"] = sorted(set(issue["excluded"]) | {ticket_id})
            issue["manual"] = [i for i in issue["manual"] if i != ticket_id]
        else:
            issue["manual"] = sorted(set(issue["manual"]) | {ticket_id})
            issue["excluded"] = [i for i in issue["excluded"] if i != ticket_id]
    issue["notes"].append({"at": requests.now_utc().isoformat(), "by": user.user_id, "action": action,
        "ticket_id": ticket_id, "cause": cause, "remarks": remarks, "work_order_id": work_order_id})
    _issues().replace_one({"_id": issue_id}, issue)
    anchor = db.get(Ticket, ticket_id or (issue.get("ticket_ids") or [""])[0])
    if anchor is not None:
        suffix = f" Reinspection work order {work_order_id}." if work_order_id else ""
        requests.record(db, anchor, f"RECURRING_{action.upper()}", user, f"{issue_id}: {remarks}{suffix}", issue_id=issue_id)
    detect(db)
    return get(issue_id)
