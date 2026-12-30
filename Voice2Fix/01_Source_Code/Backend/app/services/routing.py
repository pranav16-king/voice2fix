"""Explainable, availability-aware officer assignment for department tasks."""

from __future__ import annotations

from typing import Any

from app.core.mongo_orm import Session
from app.core.mongo import get_mongo_database
from app.db.models import OfficerRoutingProfile, User, WorkOrder

_ACTIVE_WORK = frozenset({"CREATED", "READY", "PENDING_APPROVAL", "ASSIGNED", "IN_PROGRESS", "BLOCKED", "REOPENED"})
_ACTIVE_TASK = _ACTIVE_WORK | frozenset({"UNDER_REVIEW", "ON_HOLD", "REJECTED", "HANDOFF_LOOP_DETECTED"})
_AVAILABILITY = frozenset({"AVAILABLE", "BUSY", "OFF_DUTY", "LEAVE"})


def _tokens(values: Any) -> set[str]:
    if not isinstance(values, list):
        return set()
    return {str(value).strip().casefold() for value in values if str(value).strip()}


def officer_recommendations(
    db: Session,
    department_id: str,
    *,
    category_id: str | None = None,
    location_id: str | None = None,
    reserved_load: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Return eligible officers ordered by normalized open-task load, with decision factors."""
    members = [
        user for user in db.query(User).filter(User.role == "department").all()
        if user.is_active and user.department_id == department_id
    ]
    open_load: dict[str, int] = {}
    for order in db.query(WorkOrder).filter(WorkOrder.department_id == department_id).all():
        owner = str(order.assignee_id or "")
        if owner and str(order.status or "").upper() in _ACTIVE_WORK:
            open_load[owner] = open_load.get(owner, 0) + 1

    # Count linked departmental tasks too, excluding tasks already represented by a work order.
    workflow_db = get_mongo_database()
    workflow_load_available = workflow_db is not None
    if workflow_db is not None and members:
        member_ids = [user.user_id for user in members]
        flows = workflow_db["grievance_workflows"].find(
            {"tasks.department_id": department_id, "tasks.owner_user_id": {"$in": member_ids}},
            {"tasks": 1},
        )
        for flow in flows:
            for task in flow.get("tasks", []):
                owner = str(task.get("owner_user_id") or "")
                status = str(task.get("status") or "").upper()
                if (owner and task.get("department_id") == department_id and status in _ACTIVE_TASK
                        and not task.get("work_order_id")):
                    open_load[owner] = open_load.get(owner, 0) + 1

    candidates: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    for user in members:
        profile = db.get(OfficerRoutingProfile, user.user_id)
        availability = str(profile.availability if profile else "AVAILABLE").upper()
        if availability not in _AVAILABILITY:
            availability = "OFF_DUTY"
        if availability != "AVAILABLE":
            skipped.append({"user_id": user.user_id, "reason": f"Availability is {availability.lower().replace('_', ' ')}."})
            continue

        skills = _tokens(profile.skill_category_ids_json if profile else [])
        if category_id and skills and category_id.casefold() not in skills:
            skipped.append({"user_id": user.user_id, "reason": "Category is outside the officer's configured skills."})
            continue
        territories = _tokens(profile.jurisdiction_ids_json if profile else [])
        if location_id and territories and location_id.casefold() not in territories:
            skipped.append({"user_id": user.user_id, "reason": "Location is outside the officer's configured jurisdiction."})
            continue

        capacity = max(1, int(profile.max_active_tasks if profile else 8))
        load = open_load.get(user.user_id, 0) + int((reserved_load or {}).get(user.user_id, 0))
        if load >= capacity:
            skipped.append({"user_id": user.user_id, "reason": f"Capacity reached ({load}/{capacity} active tasks)."})
            continue
        ratio = load / capacity
        factors = [f"Available for work", f"{load} active task(s) of {capacity} capacity"]
        if category_id and skills:
            factors.append("Category matches configured skill")
        if location_id and territories:
            factors.append("Location matches configured jurisdiction")
        candidates.append({
            "user_id": user.user_id,
            "name": user.full_name or user.user_id,
            "department_id": department_id,
            "availability": availability,
            "active_task_count": load,
            "max_active_tasks": capacity,
            "load_ratio": round(ratio, 4),
            "skills": sorted(skills),
            "jurisdictions": sorted(territories),
            "decision_factors": factors,
        })
    candidates.sort(key=lambda row: (row["load_ratio"], row["active_task_count"], row["name"].casefold(), row["user_id"]))
    return {
        "department_id": department_id,
        "recommended_officer_id": candidates[0]["user_id"] if candidates else None,
        "candidates": candidates,
        "excluded_candidates": skipped,
        "active_task_counts": {user.user_id: open_load.get(user.user_id, 0) for user in members},
        "workflow_task_load_available": workflow_load_available,
        "explanation": (
            "Selected the available eligible officer with the lowest active-task load relative to capacity."
            if candidates else "No eligible available officer has capacity; keep this in the monitored department queue."
        ),
    }


def update_officer_profile(
    db: Session,
    *,
    user: User,
    availability: str | None = None,
    max_active_tasks: int | None = None,
    skill_category_ids: list[str] | None = None,
    jurisdiction_ids: list[str] | None = None,
    updated_by: str,
) -> OfficerRoutingProfile:
    """Validate and persist routing inputs without changing authentication/role fields."""
    if user.role != "department" or not user.is_active:
        raise ValueError("Routing profiles require an active department officer account.")
    profile = db.get(OfficerRoutingProfile, user.user_id)
    if profile is None:
        profile = OfficerRoutingProfile(user_id=user.user_id, department_id=user.department_id or "")
        db.add(profile)
    if availability is not None:
        normalized = availability.strip().upper()
        if normalized not in _AVAILABILITY:
            raise ValueError("Availability must be AVAILABLE, BUSY, OFF_DUTY, or LEAVE.")
        profile.availability = normalized
    if max_active_tasks is not None:
        if not 1 <= max_active_tasks <= 100:
            raise ValueError("Maximum active tasks must be between 1 and 100.")
        profile.max_active_tasks = max_active_tasks
    if skill_category_ids is not None:
        profile.skill_category_ids_json = sorted({value.strip() for value in skill_category_ids if value.strip()})
    if jurisdiction_ids is not None:
        profile.jurisdiction_ids_json = sorted({value.strip() for value in jurisdiction_ids if value.strip()})
    profile.department_id = user.department_id or ""
    profile.updated_by = updated_by
    db.flush()
    return profile
