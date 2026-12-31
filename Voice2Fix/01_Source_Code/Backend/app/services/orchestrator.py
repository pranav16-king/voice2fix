"""Multi-Department AI Grievance Orchestrator & Policy Migration Service.

Coordinates normalized grievance issues, departmental work orders, directed
acyclic dependency graphs (DAGs), SLA escalation tracking, idempotent creation,
selective reopening, validated closure, read-only simulations, and live
versioned policy migrations backed strictly by real MongoDB records.
"""

from __future__ import annotations

import copy
import logging
import math
import re
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any

logger = logging.getLogger(__name__)

from app.core.audit import log_ai_audit, log_human_audit
from app.core.mongo import next_sequence
from app.core.mongo_orm import DuplicateRecordError, Session, coerce_utc_datetime, desc, utc_now
from app.core.redact import redact_text
from app.core.mongo import get_mongo_database
from app.db.models import (
    CategoryMaster,
    Department,
    GrievanceIssue,
    PolicyConfig,
    Ticket,
    TicketTimeline,
    User,
    WorkOrder,
    WorkOrderDependency,
    WorkOrderEvidence,
)
from app.services import tasks as task_engine, work_order_bridge
from app.services.policy_schema import validate_field_definitions
from app.services.multi_issue_extractor import (
    CANONICAL_CATEGORY_TO_ID,
    ID_TO_CANONICAL_CATEGORY,
    combine_required_fields,
    extract_multi_issues,
    _FIELD_QUESTIONS,
    _canonical_field_name,
)

# ---------------------------------------------------------------------------
# Status Constants & State Machine
# ---------------------------------------------------------------------------

STATUS_DRAFT = "DRAFT"
STATUS_AWAITING_INFORMATION = "AWAITING_INFORMATION"
STATUS_PENDING_APPROVAL = "PENDING_APPROVAL"
STATUS_BLOCKED = "BLOCKED"
STATUS_READY = "READY"
STATUS_ASSIGNED = "ASSIGNED"
STATUS_IN_PROGRESS = "IN_PROGRESS"
STATUS_PENDING_VERIFICATION = "PENDING_VERIFICATION"
STATUS_VERIFIED = "VERIFIED"
STATUS_REOPENED = "REOPENED"
STATUS_CANCELLED = "CANCELLED"

WO_STATUSES: frozenset[str] = frozenset({
    STATUS_DRAFT,
    STATUS_AWAITING_INFORMATION,
    STATUS_PENDING_APPROVAL,
    STATUS_BLOCKED,
    STATUS_READY,
    STATUS_ASSIGNED,
    STATUS_IN_PROGRESS,
    STATUS_PENDING_VERIFICATION,
    STATUS_VERIFIED,
    STATUS_REOPENED,
    STATUS_CANCELLED,
})

VALID_WO_TRANSITIONS: dict[str, frozenset[str]] = {
    STATUS_DRAFT: frozenset({
        STATUS_AWAITING_INFORMATION,
        STATUS_PENDING_APPROVAL,
        STATUS_BLOCKED,
        STATUS_READY,
        STATUS_CANCELLED,
    }),
    STATUS_AWAITING_INFORMATION: frozenset({
        STATUS_PENDING_APPROVAL,
        STATUS_BLOCKED,
        STATUS_READY,
        STATUS_CANCELLED,
    }),
    STATUS_PENDING_APPROVAL: frozenset({
        STATUS_AWAITING_INFORMATION,
        STATUS_BLOCKED,
        STATUS_READY,
        STATUS_CANCELLED,
    }),
    STATUS_BLOCKED: frozenset({
        STATUS_READY,
        STATUS_AWAITING_INFORMATION,
        STATUS_PENDING_APPROVAL,
        STATUS_CANCELLED,
    }),
    STATUS_READY: frozenset({
        STATUS_ASSIGNED,
        STATUS_IN_PROGRESS,
        STATUS_BLOCKED,
        STATUS_AWAITING_INFORMATION,
        STATUS_PENDING_VERIFICATION,
        STATUS_CANCELLED,
    }),
    STATUS_ASSIGNED: frozenset({
        STATUS_IN_PROGRESS,
        STATUS_READY,
        STATUS_BLOCKED,
        STATUS_AWAITING_INFORMATION,
        STATUS_PENDING_VERIFICATION,
        STATUS_CANCELLED,
    }),
    STATUS_IN_PROGRESS: frozenset({
        STATUS_PENDING_VERIFICATION,
        STATUS_AWAITING_INFORMATION,
        STATUS_BLOCKED,
        STATUS_CANCELLED,
    }),
    STATUS_PENDING_VERIFICATION: frozenset({
        STATUS_VERIFIED,
        STATUS_REOPENED,
        STATUS_IN_PROGRESS,
        STATUS_CANCELLED,
    }),
    STATUS_VERIFIED: frozenset({STATUS_REOPENED}),
    STATUS_REOPENED: frozenset({
        STATUS_READY,
        STATUS_ASSIGNED,
        STATUS_IN_PROGRESS,
        STATUS_BLOCKED,
        STATUS_AWAITING_INFORMATION,
        STATUS_PENDING_VERIFICATION,
        STATUS_CANCELLED,
    }),
    STATUS_CANCELLED: frozenset(),
}

_LEGACY_READY_STATUSES = frozenset({"CREATED", "OPEN", "PENDING"})
_LEGACY_ASSIGNED_STATUSES = frozenset({"ACCEPTED"})
_LEGACY_VERIFIED_STATUSES = frozenset({"RESOLVED", "COMPLETED"})

_STAFF_ROLES = frozenset({"officer", "sensitive_cell", "supervisor", "admin"})
_SUPERVISOR_ROLES = frozenset({"supervisor", "admin"})
_SENSITIVE_ROLES = frozenset({"sensitive_cell", "supervisor", "admin"})

_ALLOWED_RELEASE_CONDITIONS = frozenset({"VERIFIED", "COMPLETED"})
_ALLOWED_URL_PREFIXES = ("https://", "http://", "/api/media/")
_ALLOWED_EVIDENCE_TYPES = frozenset({
    "IMAGE",
    "PHOTO",
    "BEFORE_PHOTO",
    "AFTER_PHOTO",
    "DOCUMENT",
    "VIDEO",
    "REPORT",
    "INSPECTION",
})

_DEFAULT_DEPENDENCY_RULES: list[dict[str, Any]] = [
    {
        "from": "WATER_LEAKAGE",
        "to": "ROAD_DAMAGE",
        "dependency_type": "CAUSALLY_RELATED",
        "release_condition": "VERIFIED",
        "is_mandatory": True,
    },
    {
        "from": "BLOCKED_DRAIN",
        "to": "ROAD_DAMAGE",
        "dependency_type": "CAUSALLY_RELATED",
        "release_condition": "VERIFIED",
        "is_mandatory": True,
    },
    {
        "from": "SEWER_OVERFLOW",
        "to": "ROAD_DAMAGE",
        "dependency_type": "CAUSALLY_RELATED",
        "release_condition": "VERIFIED",
        "is_mandatory": True,
    },
    {
        "from": "ELECTRICAL_HAZARD",
        "to": "WATER_LEAKAGE",
        "dependency_type": "SAFETY_PREREQUISITE",
        "release_condition": "VERIFIED",
        "is_mandatory": True,
    },
    {
        "from": "WATER_LEAKAGE",
        "to": "STREETLIGHT_DAMAGE",
        "dependency_type": "CAUSALLY_RELATED",
        "release_condition": "VERIFIED",
        "is_mandatory": True,
    },
]

_TASK_TYPE_BY_CATEGORY: dict[str, str] = {
    "WATER_LEAKAGE": "PIPELINE_REPAIR",
    "ROAD_DAMAGE": "ROAD_REPAIR",
    "STREETLIGHT_DAMAGE": "STREETLIGHT_REPAIR",
    "ELECTRICAL_HAZARD": "SAFETY_INSPECTION",
    "BLOCKED_DRAIN": "DRAIN_CLEANING",
    "SEWER_OVERFLOW": "SEWER_REPAIR",
    "WASTE_COLLECTION": "WASTE_CLEARANCE",
    "OPEN_DUMPING": "WASTE_CLEARANCE",
    "MEDICAL_WASTE": "WASTE_CLEARANCE",
    "WATER_SUPPLY": "WATER_SUPPLY_RESTORATION",
    "TANKER_DELIVERY": "WATER_SUPPLY_RESTORATION",
    "WATER_QUALITY": "WATER_QUALITY_TEST",
    "FALLEN_TREE": "TREE_CLEARANCE",
    "BRIDGE_RAILING": "BRIDGE_REPAIR",
    "TRAFFIC_SIGNAL": "SIGNAL_REPAIR",
    "FOOTPATH_DAMAGE": "FOOTPATH_REPAIR",
    "FLOOD_EMERGENCY": "FLOOD_RESPONSE",
    "WOMEN_SAFETY": "CONFIDENTIAL_REVIEW",
    "CHILD_SAFETY": "CONFIDENTIAL_REVIEW",
    "PUBLIC_SAFETY_THREAT": "CONFIDENTIAL_REVIEW",
    "CONFIDENTIAL_MEDICAL": "CONFIDENTIAL_REVIEW",
    "PORTAL_DATA_EXPOSURE": "CONFIDENTIAL_REVIEW",
}

_DEPT_ALIAS_TOKENS: dict[str, tuple[str, ...]] = {
    "WATER_SUPPLY": ("water supply", "water"),
    "WATER": ("water supply", "water"),
    "PUBLIC_WORKS": ("public works", "roads", "road"),
    "PWD": ("public works", "roads", "road"),
    "ROADS": ("roads", "road", "public works"),
    "ROAD": ("roads", "road", "public works"),
    "ELECTRICAL": ("electrical", "street lighting", "electricity", "street light", "energy"),
    "ELECTRICITY": ("electricity", "electrical", "street lighting", "street light"),
    "STREET_LIGHTING": ("street lighting", "street light", "electrical", "electricity"),
    "STREETLIGHT": ("street lighting", "street light", "electrical", "electricity"),
    "SANITATION": ("sanitation", "solid waste", "waste", "drainage", "sewer"),
    "DRAINAGE": ("drainage", "sewer", "sanitation"),
    "SEWERAGE": ("sewer", "drainage", "sanitation"),
    "WASTE": ("waste", "sanitation"),
}

_RESTRICTED_PLACEHOLDER = "[RESTRICTED - AUTHORIZED DEPARTMENT ONLY]"
_SAFETY_PRIORITY_CATEGORIES = frozenset({
    "ELECTRICAL_HAZARD",
    "WOMEN_SAFETY",
    "CHILD_SAFETY",
    "PUBLIC_SAFETY_THREAT",
    "CONFIDENTIAL_MEDICAL",
    "PORTAL_DATA_EXPOSURE",
})


class OrchestrationError(Exception):
    """Domain error carrying an HTTP-ready status code and structured details."""

    def __init__(self, message: str, status_code: int = 400, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = str(message)
        self.status_code = int(status_code)
        self.details = dict(details or {})


# ---------------------------------------------------------------------------
# Basic Helpers
# ---------------------------------------------------------------------------


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (value or "").strip().lower()).strip("_")


def _iso(val: Any) -> str | None:
    dt = coerce_utc_datetime(val)
    return dt.isoformat() if dt is not None else None


def _is_mandatory(obj: Any) -> bool:
    raw = obj.is_mandatory if hasattr(obj, "is_mandatory") else (obj.get("is_mandatory", True) if isinstance(obj, dict) else True)
    return bool(True if raw is None else raw)


def _is_routing_approved(obj: Any) -> bool:
    raw = obj.routing_approved if hasattr(obj, "routing_approved") else (obj.get("routing_approved", True) if isinstance(obj, dict) else True)
    return bool(True if raw is None else raw)


def _norm_status(obj: Any) -> str:
    """Map modern and legacy WorkOrder statuses into canonical orchestration statuses."""
    if isinstance(obj, str):
        raw = obj.strip().upper()
        routing_approved = True
    elif hasattr(obj, "status"):
        raw = str(obj.status or "").strip().upper()
        routing_approved = _is_routing_approved(obj)
    elif isinstance(obj, dict):
        raw = str(obj.get("status") or "").strip().upper()
        routing_approved = _is_routing_approved(obj)
    else:
        raw = ""
        routing_approved = True

    if raw in _LEGACY_READY_STATUSES:
        return STATUS_PENDING_APPROVAL if not routing_approved else STATUS_READY
    if raw in _LEGACY_ASSIGNED_STATUSES:
        return STATUS_ASSIGNED
    if raw in _LEGACY_VERIFIED_STATUSES:
        return STATUS_VERIFIED
    if raw in WO_STATUSES:
        return raw
    return raw or STATUS_READY


def _actor_info(actor: Any) -> tuple[str, str, str | None]:
    if isinstance(actor, dict):
        uid = str(actor.get("user_id") or actor.get("actor_id") or "system")
        role = str(actor.get("role") or "").strip().lower()
        dept_id = actor.get("department_id")
    else:
        uid = str(getattr(actor, "user_id", None) or getattr(actor, "actor_id", None) or "system")
        role = str(getattr(actor, "role", "") or "").strip().lower()
        dept_id = getattr(actor, "department_id", None)
    return uid, role, str(dept_id).strip() if dept_id else None


def _audit_actor_type(role: str) -> str:
    if role == "citizen":
        return "CITIZEN"
    if role == "department":
        return "DEPARTMENT"
    return "HUMAN"


def _next_counter_id(db: Session, coll_name: str, field_name: str, prefix: str, *, sync_from_db: bool = False) -> str:
    from app.core.mongo import next_prefixed_sequence_id

    mdb = db.mongo_db
    for attempt in range(4):
        candidate = next_prefixed_sequence_id(
            mdb, coll_name, field_name, prefix, sync_from_db=(sync_from_db or attempt > 0)
        )
        if mdb[coll_name].find_one({field_name: candidate}, {"_id": 1}) is None:
            return candidate
    return f"{prefix}{uuid.uuid4().hex[:6].upper()}"


def _next_ticket_id(db: Session, *, sync_from_db: bool = False) -> str:
    prefix = f"GRV-{datetime.now(timezone.utc).strftime('%Y%m%d')}-"
    return _next_counter_id(db, "tickets", "ticket_id", prefix, sync_from_db=sync_from_db)


def _next_work_order_id(db: Session, *, sync_from_db: bool = False) -> str:
    prefix = f"WO-{datetime.now(timezone.utc).strftime('%Y%m%d')}-"
    return _next_counter_id(db, "work_orders", "work_order_id", prefix, sync_from_db=sync_from_db)


def _append_timeline(
    db: Session,
    *,
    ticket: Ticket,
    event_type: str,
    actor: str,
    actor_id: str | None = None,
    actor_role: str | None = None,
    status_from: str | None = None,
    status_to: str | None = None,
    reasoning: str = "",
    details: dict[str, Any] | None = None,
    model: str | None = None,
    confidence: float | None = None,
) -> TicketTimeline:
    clean_reasoning, _ = redact_text(reasoning)
    row = TicketTimeline(
        event_id=f"EVT-{uuid.uuid4().hex[:12].upper()}",
        ticket_id=ticket.ticket_id,
        incident_id=ticket.incident_id,
        event_type=event_type,
        status_from=status_from,
        status_to=status_to,
        actor=actor,
        actor_id=actor_id,
        actor_role=actor_role,
        model=model,
        confidence=confidence,
        reasoning=clean_reasoning[:500],
        details_json=copy.deepcopy(details or {}),
        trace_id=ticket.trace_id,
        created_at=utc_now(),
    )
    db.add(row)
    db.flush()
    return row


def _append_note(existing: str | None, note: str | None) -> str:
    clean, _ = redact_text((note or "").strip())
    if not clean:
        return existing or ""
    base = (existing or "").strip()
    return f"{base}\n{clean}".strip()[:2000] if base else clean[:2000]


def _canonical_code_for_category_row(row: CategoryMaster) -> str:
    cid = str(row.category_id or "").strip().upper()
    if cid in ID_TO_CANONICAL_CATEGORY:
        return ID_TO_CANONICAL_CATEGORY[cid]
    return (_slug(row.subcategory or row.category or cid) or cid).upper()


def _resolve_category_row(db: Session, *, category_id: str | None = None, category: str | None = None) -> tuple[str, CategoryMaster] | None:
    rows = db.query(CategoryMaster).order_by(CategoryMaster.category_id.asc()).all()
    by_id = {str(r.category_id or "").strip().upper(): r for r in rows if r.category_id}
    cid = str(category_id or "").strip().upper()
    if cid and cid in by_id:
        row = by_id[cid]
        return _canonical_code_for_category_row(row), row
    cat_raw = str(category or "").strip()
    if not cat_raw:
        return None
    cat_up = cat_raw.upper()
    if cat_up in by_id:
        row = by_id[cat_up]
        return _canonical_code_for_category_row(row), row
    cat_slug = _slug(cat_raw).upper()
    mapped_id = CANONICAL_CATEGORY_TO_ID.get(cat_slug)
    if mapped_id and mapped_id in by_id:
        return cat_slug, by_id[mapped_id]
    for row in rows:
        if _slug(row.subcategory or "").upper() == cat_slug or _slug(row.category or "").upper() == cat_slug:
            return _canonical_code_for_category_row(row), row
    return None


def _active_departments(db: Session) -> list[Department]:
    return db.query(Department).filter(Department.is_active == True).order_by(Department.department_id.asc()).all()  # noqa: E712


def _resolve_department(db: Session, dept_ref: str | None) -> Department | None:
    """Resolve a department ID, exact name, slug, or controlled alias strictly to an active DB row."""
    raw = str(dept_ref or "").strip()
    if not raw:
        return None
    depts = _active_departments(db)
    if not depts:
        return None

    low = raw.lower()
    norm_slug = _slug(raw)
    norm_up = norm_slug.upper()

    for d in depts:
        if str(d.department_id or "").strip().lower() == low:
            return d
    for d in depts:
        if str(d.department_name or "").strip().lower() == low:
            return d
    for d in depts:
        if _slug(d.department_name or "") == norm_slug and norm_slug:
            return d

    alias_tokens = _DEPT_ALIAS_TOKENS.get(norm_up)
    if alias_tokens:
        for token in alias_tokens:
            for d in depts:
                if token in str(d.department_name or "").lower():
                    return d
        for token in alias_tokens:
            for d in depts:
                if token in str(d.service_scope or "").lower():
                    return d

    # Exact substring fallback for multi-word references (e.g. ROAD_INSPECTION matches "Road Inspection Dept")
    phrase = norm_slug.replace("_", " ").strip()
    if len(phrase) >= 4:
        for d in depts:
            if phrase in str(d.department_name or "").lower():
                return d
    return None


def build_idempotency_key(grievance_id: str, issue_code: str, task_type: str) -> str:
    """Deterministic key scoped strictly to grievance, issue code, and task type."""
    return f"{str(grievance_id).strip()}:{str(issue_code).strip()}:{str(task_type).strip()}"


# ---------------------------------------------------------------------------
# Parent Status, Progress & DAG Engine
# ---------------------------------------------------------------------------


def compute_parent_status(work_orders: list[Any], review_required: bool = False) -> str:
    """Compute parent grievance orchestration status per Section 8 specification."""
    if review_required:
        return STATUS_PENDING_APPROVAL
    required = [o for o in (work_orders or []) if _is_mandatory(o) and _norm_status(o) != STATUS_CANCELLED]
    if not required:
        return "PENDING_REVIEW"
    statuses = [_norm_status(o) for o in required]
    if any(s == STATUS_REOPENED for s in statuses):
        return STATUS_REOPENED
    if all(s == STATUS_VERIFIED for s in statuses):
        return "READY_FOR_CLOSURE"
    if any(s == STATUS_VERIFIED for s in statuses):
        return "PARTIALLY_RESOLVED"
    if any(s == STATUS_IN_PROGRESS for s in statuses):
        return STATUS_IN_PROGRESS
    if any(s == STATUS_AWAITING_INFORMATION for s in statuses):
        return STATUS_AWAITING_INFORMATION
    if any(s == STATUS_PENDING_VERIFICATION for s in statuses):
        return STATUS_PENDING_VERIFICATION
    if all(s == STATUS_BLOCKED for s in statuses):
        return STATUS_BLOCKED
    return "PENDING_RESOLUTION"


def compute_progress_pct(work_orders: list[Any]) -> int:
    """Return rounded completion percentage across mandatory non-cancelled work orders."""
    required = [o for o in (work_orders or []) if _is_mandatory(o) and _norm_status(o) != STATUS_CANCELLED]
    if not required:
        return 0
    verified = sum(1 for o in required if _norm_status(o) == STATUS_VERIFIED)
    return int(round((verified / len(required)) * 100))


def _sync_parent_status(ticket: Ticket, work_orders: list[WorkOrder]) -> str:
    required = [o for o in work_orders if _is_mandatory(o) and _norm_status(o) != STATUS_CANCELLED]
    if ticket.status == "CLOSED" and not any(_norm_status(o) == STATUS_REOPENED for o in required):
        ticket.orchestration_status = "CLOSED"
        return "CLOSED"
    review_required = any(
        _norm_status(o) == STATUS_PENDING_APPROVAL or not _is_routing_approved(o)
        for o in required
    )
    computed = compute_parent_status(work_orders, review_required=review_required)
    ticket.orchestration_status = computed
    return computed


def validate_dag(nodes: list[str], edges: list[tuple[str, str]]) -> None:
    """Validate that dependency edges reference known nodes, have no self-loops, and are acyclic."""
    node_set = {str(n) for n in nodes}
    adj: dict[str, list[str]] = {n: [] for n in node_set}
    seen_edges: set[tuple[str, str]] = set()

    for raw_u, raw_v in edges:
        u, v = str(raw_u), str(raw_v)
        if u not in node_set or v not in node_set:
            raise OrchestrationError(
                f"Dependency edge ({u} -> {v}) references an unknown node.",
                422,
                details={"edge": [u, v]},
            )
        if u == v:
            raise OrchestrationError(
                f"Self-loop dependency detected on '{u}'.",
                422,
                details={"cycle": [u, u]},
            )
        if (u, v) not in seen_edges:
            seen_edges.add((u, v))
            adj[u].append(v)

    color: dict[str, int] = {n: 0 for n in node_set}
    stack: list[str] = []

    def _dfs(node: str) -> None:
        color[node] = 1
        stack.append(node)
        for nxt in adj[node]:
            if color[nxt] == 1:
                idx = stack.index(nxt)
                cycle = stack[idx:] + [nxt]
                raise OrchestrationError(
                    f"Circular dependency detected: {' -> '.join(cycle)}.",
                    422,
                    details={"cycle": cycle},
                )
            if color[nxt] == 0:
                _dfs(nxt)
        stack.pop()
        color[node] = 2

    for n in sorted(node_set):
        if color[n] == 0:
            _dfs(n)


def detect_execution_model(nodes: list[str], edges: list[tuple[str, str]]) -> str:
    """Classify DAG shape as SINGLE, PARALLEL, SEQUENTIAL, or HYBRID."""
    unique_nodes = list(dict.fromkeys(str(n) for n in nodes))
    node_set = set(unique_nodes)
    if len(node_set) <= 1:
        return "SINGLE"
    unique_edges = list({(str(u), str(v)) for u, v in edges if str(u) in node_set and str(v) in node_set and str(u) != str(v)})
    if not unique_edges:
        return "PARALLEL"

    in_deg: dict[str, int] = {n: 0 for n in node_set}
    out_deg: dict[str, int] = {n: 0 for n in node_set}
    adj: dict[str, list[str]] = {n: [] for n in node_set}
    for u, v in unique_edges:
        out_deg[u] += 1
        in_deg[v] += 1
        adj[u].append(v)

    if (
        len(unique_edges) == len(node_set) - 1
        and all(d <= 1 for d in in_deg.values())
        and all(d <= 1 for d in out_deg.values())
    ):
        starts = [n for n, d in in_deg.items() if d == 0]
        ends = [n for n, d in out_deg.items() if d == 0]
        if len(starts) == 1 and len(ends) == 1:
            visited: set[str] = set()
            q = deque([starts[0]])
            while q:
                cur = q.popleft()
                if cur in visited:
                    continue
                visited.add(cur)
                for nxt in adj[cur]:
                    q.append(nxt)
            if len(visited) == len(node_set):
                return "SEQUENTIAL"
    return "HYBRID"


def _dependency_satisfied(pred_status: str, release_condition: str | None) -> bool:
    if pred_status == STATUS_CANCELLED:
        return True
    cond = str(release_condition or "VERIFIED").strip().upper()
    if cond == "COMPLETED":
        return pred_status in {STATUS_PENDING_VERIFICATION, STATUS_VERIFIED}
    return pred_status == STATUS_VERIFIED


def _unmet_predecessors(
    wo_id: str,
    wo_by_id: dict[str, WorkOrder],
    incoming_deps: dict[str, list[WorkOrderDependency]],
) -> list[WorkOrderDependency]:
    unmet: list[WorkOrderDependency] = []
    for dep in incoming_deps.get(wo_id, []):
        if not _is_mandatory(dep):
            continue
        pred = wo_by_id.get(dep.predecessor_id)
        if pred is None:
            continue
        if not _dependency_satisfied(_norm_status(pred), dep.release_condition):
            unmet.append(dep)
    return unmet


def recalculate_blocked_ready(db: Session, ticket_id: str) -> list[WorkOrder]:
    """Recompute BLOCKED <-> READY strictly for work orders awaiting dependency release."""
    wos = db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket_id).all()
    deps = db.query(WorkOrderDependency).filter(WorkOrderDependency.grievance_id == ticket_id).all()
    wo_by_id = {w.work_order_id: w for w in wos}
    incoming: dict[str, list[WorkOrderDependency]] = defaultdict(list)
    for dep in deps:
        incoming[dep.successor_id].append(dep)

    changed: list[WorkOrder] = []
    now = utc_now()
    for wo in wos:
        if not _is_routing_approved(wo):
            continue
        cur = _norm_status(wo)
        if cur not in {STATUS_BLOCKED, STATUS_READY}:
            continue
        target = STATUS_BLOCKED if _unmet_predecessors(wo.work_order_id, wo_by_id, incoming) else STATUS_READY
        if wo.status != target:
            wo.status = target
            wo.updated_at = now
            changed.append(wo)
    if changed:
        db.flush()
    return changed


# ---------------------------------------------------------------------------
# Active Orchestration Policy Management
# ---------------------------------------------------------------------------


_POLICY_KEYS = {
    "policy_version", "multi_department_enabled", "routing", "escalation_thresholds",
    "pause_sla_when_blocked", "closure_rule", "rules", "dependency_rules", "field_definitions",
}
_RULE_KEYS = {
    "category_id", "category", "department_id", "department", "task_type", "sla_hours",
    "required_fields", "is_sensitive",
}
_BUILTIN_FIELDS = set(_FIELD_QUESTIONS) | {"location", "description", "landmark", "nearest_landmark", "district", "area"}


def _build_default_orchestration_policy(db: Session) -> dict[str, Any]:
    depts = _active_departments(db)
    dept_by_id = {d.department_id: d for d in depts}
    categories = db.query(CategoryMaster).order_by(CategoryMaster.category_id.asc()).all()

    rules: list[dict[str, Any]] = []
    for cat in categories:
        dept = dept_by_id.get(cat.responsible_department_id) or _resolve_department(db, cat.responsible_department)
        if dept is None:
            continue
        sla_hours = max(1, int(cat.sla_days or 5)) * 24
        canonical = _canonical_code_for_category_row(cat)
        rules.append({
            "category_id": cat.category_id,
            "category": canonical,
            "department_id": dept.department_id,
            "department": dept.department_name,
            "task_type": _TASK_TYPE_BY_CATEGORY.get(canonical, "PRIMARY_RESOLUTION"),
            "sla_hours": sla_hours,
            "required_fields": [],
            "is_sensitive": bool(cat.sensitive or cat.identity_hiding or canonical in _SAFETY_PRIORITY_CATEGORIES),
        })

    return {
        "policy_version": "V1",
        "multi_department_enabled": True,
        "routing": {
            "sensitive_auto_route": False,
            "normal_auto_route": True,
        },
        "escalation_thresholds": [75, 90, 100],
        "pause_sla_when_blocked": False,
        "closure_rule": "ALL_MANDATORY_TASKS_VERIFIED",
        "rules": rules,
        "dependency_rules": copy.deepcopy(_DEFAULT_DEPENDENCY_RULES),
    }


def _rule_identity_key(rule: dict[str, Any]) -> str:
    cat = str(rule.get("category") or "").strip().upper()
    if cat:
        return f"CAT:{cat}"
    cid = str(rule.get("category_id") or "").strip().upper()
    if cid:
        return f"CID:{cid}"
    dept = str(rule.get("department") or rule.get("department_id") or "").strip().upper()
    return f"DEPT:{dept}"


def get_active_orchestration_policy(db: Session) -> dict[str, Any]:
    """Read latest PolicyConfig and overlay config_json['orchestration'] onto live DB defaults."""
    return _merged_policy(db, db.query(PolicyConfig).order_by(desc(PolicyConfig.version)).first())


def _merged_policy(db: Session, cfg: PolicyConfig | None) -> dict[str, Any]:
    defaults = _build_default_orchestration_policy(db)
    if cfg is None or not isinstance(cfg.config_json, dict):
        return defaults
    stored = cfg.config_json.get("orchestration")
    if not isinstance(stored, dict):
        return defaults

    merged = copy.deepcopy(defaults)
    if stored.get("policy_version"):
        merged["policy_version"] = str(stored["policy_version"]).strip()
    if "multi_department_enabled" in stored:
        merged["multi_department_enabled"] = bool(stored["multi_department_enabled"])
    if isinstance(stored.get("routing"), dict):
        merged["routing"] = {**merged["routing"], **stored["routing"]}
    if isinstance(stored.get("escalation_thresholds"), list):
        merged["escalation_thresholds"] = copy.deepcopy(stored["escalation_thresholds"])
    if "pause_sla_when_blocked" in stored:
        merged["pause_sla_when_blocked"] = bool(stored["pause_sla_when_blocked"])
    if stored.get("closure_rule"):
        merged["closure_rule"] = str(stored["closure_rule"]).strip()

    if isinstance(stored.get("rules"), list) and stored["rules"]:
        merged_rules: dict[str, dict[str, Any]] = {
            _rule_identity_key(r): r for r in defaults["rules"]
        }
        # Track category_ids overridden by category-code rules to avoid duplicates
        overridden_cids: set[str] = set()
        for raw_rule in stored["rules"]:
            if not isinstance(raw_rule, dict):
                continue
            r = copy.deepcopy(raw_rule)
            if r.get("category_id"):
                overridden_cids.add(str(r["category_id"]).strip().upper())
            if r.get("category"):
                mapped = CANONICAL_CATEGORY_TO_ID.get(_slug(str(r["category"])).upper())
                if mapped:
                    overridden_cids.add(mapped)
        # Drop default rules replaced by explicit stored overrides
        filtered: list[dict[str, Any]] = []
        stored_keys = {_rule_identity_key(r) for r in stored["rules"] if isinstance(r, dict)}
        for r in defaults["rules"]:
            rk = _rule_identity_key(r)
            rcid = str(r.get("category_id") or "").strip().upper()
            if rk not in stored_keys and rcid not in overridden_cids:
                filtered.append(r)
        for raw_rule in stored["rules"]:
            if isinstance(raw_rule, dict):
                filtered.append(copy.deepcopy(raw_rule))
        merged["rules"] = filtered
        del merged_rules

    if "dependency_rules" in stored and isinstance(stored["dependency_rules"], list):
        merged["dependency_rules"] = copy.deepcopy(stored["dependency_rules"])
    if isinstance(stored.get("field_definitions"), list):
        merged["field_definitions"] = copy.deepcopy(stored["field_definitions"])

    return merged


def _dep_endpoints(dep: dict[str, Any]) -> tuple[str, str]:
    src = str(dep.get("from") or dep.get("predecessor") or dep.get("source") or "").strip().upper()
    tgt = str(dep.get("to") or dep.get("successor") or dep.get("target") or "").strip().upper()
    return src, tgt


def validate_orchestration_policy(db: Session, policy: dict[str, Any]) -> list[str]:
    """Validate orchestration policy against live DB departments, SLA bounds, safety, and DAG acyclicity."""
    errors: list[str] = []
    if not isinstance(policy, dict):
        return ["Policy payload must be a JSON object."]

    version = str(policy.get("policy_version") or "").strip()
    if not version:
        errors.append("policy_version must be a non-empty string.")
    elif _version_number(version) is None:
        errors.append("policy_version must look like V2, V3, V4.")

    unknown = sorted(set(policy) - _POLICY_KEYS)
    if unknown:
        errors.append(f"Unknown policy key(s): {', '.join(unknown)}.")

    definitions = policy.get("field_definitions", [])
    errors.extend(validate_field_definitions(definitions))
    defined = {d.get("name") for d in definitions if isinstance(d, dict)} if isinstance(definitions, list) else set()
    known_fields = _BUILTIN_FIELDS | defined

    routing = policy.get("routing")
    if routing is not None:
        if not isinstance(routing, dict):
            errors.append("routing must be an object.")
        else:
            if routing.get("sensitive_auto_route") is True:
                errors.append("routing.sensitive_auto_route must be false; sensitive grievances cannot be auto-routed.")
            elif "sensitive_auto_route" in routing and not isinstance(routing["sensitive_auto_route"], bool):
                errors.append("routing.sensitive_auto_route must be a boolean.")
            if "normal_auto_route" in routing and not isinstance(routing["normal_auto_route"], bool):
                errors.append("routing.normal_auto_route must be a boolean.")

    if "escalation_thresholds" in policy:
        thresholds = policy.get("escalation_thresholds")
        if not isinstance(thresholds, list) or not thresholds:
            errors.append("escalation_thresholds must be a non-empty list of numbers in (0, 100].")
        else:
            parsed: list[float] = []
            bad = False
            for val in thresholds:
                if isinstance(val, bool) or not isinstance(val, (int, float)):
                    errors.append(f"Invalid escalation threshold value: {val!r}.")
                    bad = True
                    continue
                fv = float(val)
                if not (0.0 < fv <= 100.0):
                    errors.append(f"Escalation threshold {fv} must be in (0, 100].")
                    bad = True
                parsed.append(fv)
            if not bad and any(parsed[i] >= parsed[i + 1] for i in range(len(parsed) - 1)):
                errors.append("escalation_thresholds must be strictly ascending.")

    if "pause_sla_when_blocked" in policy and not isinstance(policy["pause_sla_when_blocked"], bool):
        errors.append("pause_sla_when_blocked must be a boolean.")

    rules = policy.get("rules")
    if rules is not None:
        if not isinstance(rules, list):
            errors.append("rules must be a list.")
        else:
            for idx, rule in enumerate(rules):
                if not isinstance(rule, dict):
                    errors.append(f"rules[{idx}] must be an object.")
                    continue
                dept_ref = str(rule.get("department") or rule.get("department_id") or "").strip()
                if not dept_ref:
                    errors.append(f"rules[{idx}] is missing a department reference.")
                elif _resolve_department(db, dept_ref) is None:
                    errors.append(f"rules[{idx}] references unknown or inactive department '{dept_ref}'.")
                sla_hours = rule.get("sla_hours")
                if isinstance(sla_hours, bool) or not isinstance(sla_hours, int) or not (1 <= sla_hours <= 8760):
                    errors.append(f"rules[{idx}].sla_hours must be an integer between 1 and 8760.")
                unknown = sorted(set(rule) - _RULE_KEYS)
                if unknown:
                    errors.append(f"rules[{idx}] has unknown key(s): {', '.join(unknown)}.")
                req_fields = rule.get("required_fields")
                if isinstance(req_fields, list):
                    undefined = sorted(
                        str(f) for f in req_fields
                        if isinstance(f, str) and f.strip()
                        and f not in known_fields and _canonical_field_name(f) not in known_fields
                    )
                    if undefined:
                        errors.append(
                            f"rules[{idx}] requires undefined field(s): {', '.join(undefined)}. "
                            "Add them to field_definitions."
                        )
                if req_fields is not None:
                    if not isinstance(req_fields, list) or not all(isinstance(f, str) and f.strip() for f in req_fields):
                        errors.append(f"rules[{idx}].required_fields must be a list of non-empty strings.")

    dep_rules = policy.get("dependency_rules")
    if dep_rules is not None:
        if not isinstance(dep_rules, list):
            errors.append("dependency_rules must be a list.")
        else:
            nodes: list[str] = []
            edges: list[tuple[str, str]] = []
            for idx, dep in enumerate(dep_rules):
                if not isinstance(dep, dict):
                    errors.append(f"dependency_rules[{idx}] must be an object.")
                    continue
                src, tgt = _dep_endpoints(dep)
                if not src or not tgt:
                    errors.append(f"dependency_rules[{idx}] must define both 'from' and 'to'.")
                    continue
                rel = str(dep.get("release_condition") or "VERIFIED").strip().upper()
                if rel not in _ALLOWED_RELEASE_CONDITIONS:
                    errors.append(f"dependency_rules[{idx}].release_condition '{rel}' must be VERIFIED or COMPLETED.")
                if src not in nodes:
                    nodes.append(src)
                if tgt not in nodes:
                    nodes.append(tgt)
                edges.append((src, tgt))
            if edges:
                try:
                    validate_dag(nodes, edges)
                except OrchestrationError as exc:
                    errors.append(exc.message)

    return errors


def _find_rule_for_issue(
    policy: dict[str, Any],
    *,
    category: str | None = None,
    category_id: str | None = None,
    department_id: str | None = None,
) -> dict[str, Any] | None:
    rules = [r for r in (policy.get("rules") or []) if isinstance(r, dict)]
    cat_up = _slug(category or "").upper()
    cid_up = str(category_id or "").strip().upper()
    dept_up = str(department_id or "").strip().upper()

    for r in rules:
        r_cid = str(r.get("category_id") or "").strip().upper()
        r_cat = _slug(str(r.get("category") or "")).upper()
        if cid_up and r_cid and r_cid == cid_up:
            return r
        if cat_up and r_cat and r_cat == cat_up:
            return r
    if dept_up:
        for r in rules:
            r_dept_id = str(r.get("department_id") or "").strip().upper()
            if r_dept_id and r_dept_id == dept_up and not r.get("category") and not r.get("category_id"):
                return r
    return None


def _resolve_issue_routing(
    db: Session,
    policy: dict[str, Any],
    *,
    category: str,
    category_id: str,
    cat_row: CategoryMaster | None,
    explicit_department: str | None = None,
) -> tuple[Department, int, str, list[str]]:
    """Resolve (Department, sla_hours, task_type, required_fields) strictly from DB & policy."""
    rule = _find_rule_for_issue(policy, category=category, category_id=category_id)
    dept: Department | None = None
    if explicit_department:
        dept = _resolve_department(db, explicit_department)
        if dept is None:
            raise OrchestrationError(f"Unknown or inactive department '{explicit_department}'.", 422)
    if dept is None and rule is not None:
        dept = _resolve_department(db, rule.get("department_id") or rule.get("department"))
    if dept is None and cat_row is not None:
        dept = _resolve_department(db, cat_row.responsible_department_id) or _resolve_department(db, cat_row.responsible_department)
    if dept is None:
        raise OrchestrationError(
            f"No active department found in DB for category '{category}' ({category_id}).",
            422,
        )

    if rule is not None and isinstance(rule.get("sla_hours"), int) and not isinstance(rule.get("sla_hours"), bool):
        sla_hours = max(1, int(rule["sla_hours"]))
    elif cat_row is not None:
        sla_hours = max(1, int(cat_row.sla_days or 5)) * 24
    else:
        sla_hours = 120

    task_type = str(
        (rule.get("task_type") if rule else None)
        or _TASK_TYPE_BY_CATEGORY.get(category.upper())
        or "PRIMARY_RESOLUTION"
    ).strip().upper()

    req_fields = [
        str(f).strip()
        for f in ((rule.get("required_fields") if rule else None) or [])
        if str(f).strip()
    ]
    return dept, sla_hours, task_type, req_fields


# ---------------------------------------------------------------------------
# Idempotent Multi-Department Creation
# ---------------------------------------------------------------------------


def _next_issue_number(existing_issues: list[GrievanceIssue]) -> int:
    max_num = 0
    for iss in existing_issues:
        m = re.search(r"(\d+)$", str(iss.issue_code or ""))
        if m:
            max_num = max(max_num, int(m.group(1)))
    return max_num + 1


def _missing_fields_for_wo(
    *,
    issue_category: str,
    issue_category_id: str,
    department_id: str,
    required_fields: list[str],
    collected_fields: dict[str, Any],
    context_text: str,
    field_definitions: list[dict[str, Any]] | None = None,
) -> list[str]:
    if not required_fields and not any(
        isinstance(definition, dict) and definition.get("required")
        for definition in (field_definitions or [])
    ):
        return []
    combined = combine_required_fields(
        [{
            "category_id": issue_category_id,
            "category": issue_category,
            "department_id": department_id,
        }],
        [{
            "category_id": issue_category_id,
            "category": issue_category,
            "department_id": department_id,
            "required_fields": required_fields,
        }],
        existing_fields=collected_fields,
        text=context_text,
        field_definitions=field_definitions,
    )
    return list(combined.get("missing_fields") or [])


def _pick_lead_issue(
    issues: list[dict[str, Any]],
    relationships: list[dict[str, str]],
) -> dict[str, Any]:
    if len(issues) == 1:
        return issues[0]
    by_key = {str(i.get("issue_key") or "").lower(): i for i in issues}
    for key in ("electrical_hazard", "child_safety", "women_safety", "public_safety_threat"):
        if key in by_key:
            return by_key[key]
    targets = {str(r.get("target") or "").lower() for r in relationships}
    roots = [i for i in issues if str(i.get("issue_key") or "").lower() not in targets]
    if roots:
        return roots[0]
    return issues[0]


def _get_or_create_dependency(
    db: Session,
    *,
    grievance_id: str,
    predecessor_id: str,
    successor_id: str,
    dependency_type: str,
    release_condition: str,
    is_mandatory: bool = True,
) -> tuple[WorkOrderDependency, bool]:
    existing = (
        db.query(WorkOrderDependency)
        .filter(
            WorkOrderDependency.predecessor_id == predecessor_id,
            WorkOrderDependency.successor_id == successor_id,
        )
        .first()
    )
    if existing is not None:
        return existing, False
    dep = WorkOrderDependency(
        dependency_id=f"DEP-{uuid.uuid4().hex[:12].upper()}",
        grievance_id=grievance_id,
        predecessor_id=predecessor_id,
        successor_id=successor_id,
        dependency_type=str(dependency_type or "SEQUENTIAL").upper(),
        is_mandatory=bool(is_mandatory),
        release_condition=str(release_condition or "VERIFIED").upper(),
        created_at=utc_now(),
    )
    try:
        db.add(dep)
        db.flush()
        return dep, True
    except DuplicateRecordError:
        db.rollback()
        reread = (
            db.query(WorkOrderDependency)
            .filter(
                WorkOrderDependency.predecessor_id == predecessor_id,
                WorkOrderDependency.successor_id == successor_id,
            )
            .first()
        )
        if reread is None:
            raise
        return reread, False


def _get_or_create_issue(
    db: Session,
    *,
    ticket_id: str,
    issue_key: str,
    issue_code: str,
    category_id: str,
    category: str,
    description: str,
    source_text: str,
    is_sensitive: bool,
    status: str = "OPEN",
) -> tuple[GrievanceIssue, bool]:
    existing = (
        db.query(GrievanceIssue)
        .filter(GrievanceIssue.grievance_id == ticket_id, GrievanceIssue.issue_key == issue_key)
        .first()
    )
    if existing is not None:
        return existing, False
    issue_id = f"{ticket_id}:{issue_code}"
    clean_desc, _ = redact_text(description)
    clean_src, _ = redact_text(source_text or description)
    row = GrievanceIssue(
        issue_id=issue_id,
        issue_code=issue_code,
        grievance_id=ticket_id,
        issue_key=issue_key,
        category_id=category_id,
        category=category,
        description=clean_desc[:400],
        source_text=clean_src[:400],
        status=status,
        is_sensitive=bool(is_sensitive),
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    try:
        db.add(row)
        db.flush()
        return row, True
    except DuplicateRecordError:
        db.rollback()
        reread = (
            db.query(GrievanceIssue)
            .filter(GrievanceIssue.grievance_id == ticket_id, GrievanceIssue.issue_key == issue_key)
            .first()
        )
        if reread is None:
            raise
        return reread, False


def _get_or_create_work_order(
    db: Session,
    *,
    ticket: Ticket,
    issue: GrievanceIssue,
    dept: Department,
    task_type: str,
    sla_hours: int,
    policy_version: str,
    status: str,
    routing_approved: bool,
    source_context: str,
    is_mandatory: bool = True,
    notes: str = "",
) -> tuple[WorkOrder, bool]:
    idem_key = build_idempotency_key(ticket.ticket_id, issue.issue_code, task_type)
    existing = db.query(WorkOrder).filter(WorkOrder.idempotency_key == idem_key).first()
    if existing is not None:
        return existing, False
    orig_created = coerce_utc_datetime(ticket.created_at) or utc_now()
    clean_ctx, _ = redact_text(source_context)
    clean_notes, _ = redact_text(notes)
    for attempt in range(4):
        wo = WorkOrder(
            work_order_id=_next_work_order_id(db, sync_from_db=(attempt > 0)),
            incident_id=ticket.incident_id or "",
            ticket_id=ticket.ticket_id,
            department_id=dept.department_id,
            department=dept.department_name,
            assignee_id=None,
            status=status,
            notes=clean_notes[:2000],
            issue_id=issue.issue_id,
            task_type=task_type,
            sla_hours=int(sla_hours),
            due_at=orig_created + timedelta(hours=max(1, int(sla_hours))),
            policy_version=policy_version,
            idempotency_key=idem_key,
            is_mandatory=bool(is_mandatory),
            routing_approved=bool(routing_approved),
            source_context=clean_ctx[:400],
            created_at=utc_now(),
            updated_at=utc_now(),
        )
        try:
            db.add(wo)
            db.flush()
            return wo, True
        except DuplicateRecordError:
            db.rollback()
            reread = db.query(WorkOrder).filter(WorkOrder.idempotency_key == idem_key).first()
            if reread is not None:
                return reread, False
            if attempt == 3:
                raise
    raise DuplicateRecordError(f"Unable to allocate unique work_order_id for {ticket.ticket_id}")


def create_or_get_orchestrated_grievance(
    db: Session,
    *,
    user: User,
    text: str,
    extraction: dict[str, Any] | None = None,
    existing_ticket: Ticket | None = None,
    ticket_id: str | None = None,
    location: str | None = None,
    area: str | None = None,
    district: str | None = None,
    landmark: str | None = None,
    existing_fields: dict[str, Any] | None = None,
    source: str = "mobile",
    lang: str = "en",
    use_llm: bool = True,
) -> dict[str, Any]:
    """Idempotently create or populate a single- or multi-department grievance orchestration graph."""
    actor_id, actor_role, actor_dept = _actor_info(user)
    policy = get_active_orchestration_policy(db)
    policy_version = str(policy.get("policy_version") or "V1")

    merged_fields: dict[str, Any] = dict(existing_fields or {})
    if area:
        merged_fields.setdefault("area", area)
    if district:
        merged_fields.setdefault("district", district)
    if landmark:
        merged_fields.setdefault("nearest_landmark", landmark)
    if location:
        merged_fields.setdefault("location", location)

    ticket = existing_ticket
    if ticket is None and ticket_id:
        ticket = db.get(Ticket, ticket_id)

    raw_text = str(text or (ticket.description if ticket else "") or "").strip()
    if extraction is None:
        extraction = extract_multi_issues(
            db,
            text=raw_text,
            source=source,
            user_id=actor_id,
            authenticated_role=actor_role or "citizen",
            existing_fields=merged_fields,
            use_llm=use_llm,
            lang=lang,
        )

    extracted_issues = [i for i in (extraction.get("issues") or []) if isinstance(i, dict)]
    relationships = [r for r in (extraction.get("relationships") or []) if isinstance(r, dict)]
    ext_loc = extraction.get("location") if isinstance(extraction.get("location"), dict) else {}

    loc_district = str(district or ext_loc.get("district") or (ticket.broad_location_taluka if ticket else "") or "").strip()
    loc_area = str(area or ext_loc.get("area") or (ticket.broad_location_locality if ticket else "") or "").strip()
    loc_landmark = str(landmark or ext_loc.get("landmark") or "").strip()
    loc_label = str(location or ", ".join(p for p in (loc_landmark, loc_area, loc_district) if p) or (ticket.location if ticket else "")).strip()

    if loc_area:
        merged_fields.setdefault("area", loc_area)
    if loc_district:
        merged_fields.setdefault("district", loc_district)
    if loc_landmark:
        merged_fields.setdefault("nearest_landmark", loc_landmark)
    if loc_label:
        merged_fields.setdefault("location", loc_label)

    # Resolve every extracted issue to a live CategoryMaster & Department before writing
    if not extracted_issues:
        if ticket is not None and ticket.category_id:
            resolved_fallback = _resolve_category_row(db, category_id=ticket.category_id, category=ticket.category)
            if resolved_fallback:
                canon_fb, row_fb = resolved_fallback
                extracted_issues = [{
                    "issue_key": canon_fb.lower(),
                    "category": canon_fb,
                    "category_id": row_fb.category_id,
                    "description": ticket.description_scrubbed or ticket.description or row_fb.subcategory,
                    "source_text": ticket.description_scrubbed or ticket.description or "",
                    "is_sensitive": bool(ticket.sensitive or row_fb.sensitive or row_fb.identity_hiding or canon_fb in _SAFETY_PRIORITY_CATEGORIES),
                    "confidence": float(extraction.get("confidence") or 0.7),
                }]
        if not extracted_issues:
            raise OrchestrationError(
                "No recognizable civic issue grounded in CategoryMaster could be extracted.",
                422,
            )

    planned: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for raw_iss in extracted_issues:
        resolved = _resolve_category_row(
            db,
            category_id=raw_iss.get("category_id"),
            category=raw_iss.get("category"),
        )
        if resolved is None:
            continue
        canonical, cat_row = resolved
        issue_key = _slug(str(raw_iss.get("issue_key") or canonical)) or canonical.lower()
        if issue_key in seen_keys:
            continue
        seen_keys.add(issue_key)
        dept, sla_hours, task_type, req_fields = _resolve_issue_routing(
            db,
            policy,
            category=canonical,
            category_id=cat_row.category_id,
            cat_row=cat_row,
        )
        is_sens = bool(
            raw_iss.get("is_sensitive")
            or cat_row.sensitive
            or cat_row.identity_hiding
            or canonical in _SAFETY_PRIORITY_CATEGORIES
        )
        planned.append({
            "issue_key": issue_key,
            "category": canonical,
            "category_id": cat_row.category_id,
            "cat_row": cat_row,
            "dept": dept,
            "sla_hours": sla_hours,
            "task_type": task_type,
            "required_fields": req_fields,
            "description": str(raw_iss.get("description") or f"{cat_row.category} - {cat_row.subcategory}").strip(),
            "source_text": str(raw_iss.get("source_text") or raw_iss.get("description") or "").strip(),
            "is_sensitive": is_sens,
        })

    if not planned:
        raise OrchestrationError("Extracted issues could not be mapped to active DB categories/departments.", 422)

    lead_plan = _pick_lead_issue(planned, relationships)
    distinct_depts = {p["dept"].department_id for p in planned}
    grievance_type = "MULTI_DEPARTMENT" if len(distinct_depts) >= 2 else "SINGLE"
    any_sensitive = any(p["is_sensitive"] for p in planned)
    requires_safety_review = bool(extraction.get("requires_safety_review"))

    created_ticket = False
    clean_full_text, _ = redact_text(raw_text)
    if ticket is None:
        new_tid = ticket_id or _next_ticket_id(db)
        now = utc_now()
        max_sla_days = max(1, max(math.ceil(p["sla_hours"] / 24.0) for p in planned))
        lead_cat = lead_plan["cat_row"]
        lead_dept = lead_plan["dept"]
        normal_auto = bool((policy.get("routing") or {}).get("normal_auto_route", True))
        sensitive_gate = bool(any_sensitive or requires_safety_review or not normal_auto)
        ticket_obj = Ticket(
            ticket_id=new_tid,
            user_id=actor_id,
            citizen_pseudonym=str(getattr(user, "pseudonym", "") or actor_id),
            category_id=lead_cat.category_id,
            category=lead_cat.category,
            subcategory=lead_cat.subcategory,
            department_id=lead_dept.department_id,
            department=lead_dept.department_name,
            status="PENDING_REVIEW" if sensitive_gate else "RECEIVED",
            urgency=str(lead_cat.default_priority or "MEDIUM").upper(),
            priority_band=str(lead_cat.default_priority or "MEDIUM").upper(),
            analysis_snapshot_json={
                "multi_issue_extraction": {
                    "grievance_type": grievance_type,
                    "title": extraction.get("title"),
                    "location": {"district": loc_district, "area": loc_area, "landmark": loc_landmark},
                    "missing_information": list(extraction.get("missing_information") or []),
                    "requires_safety_review": requires_safety_review,
                    "confidence": float(extraction.get("confidence") or 0.0),
                    "model": extraction.get("model"),
                    "extraction_mode": extraction.get("extraction_mode"),
                    "security_event_id": extraction.get("security_event_id"),
                },
                "collected_fields": copy.deepcopy(merged_fields),
                "location_details": {"district": loc_district, "area": loc_area, "landmark": loc_landmark},
            },
            description=raw_text[:4000],
            description_scrubbed=clean_full_text[:4000],
            summary_en=str(extraction.get("title") or lead_plan["description"])[:240],
            language=lang or "en",
            location=loc_label[:240],
            broad_location_taluka=loc_district[:120],
            broad_location_locality=loc_area[:120],
            location_id=loc_area.upper().replace(" ", "_")[:60] if loc_area else "UNKNOWN",
            sensitive=bool(any_sensitive),
            identity_hiding=bool(any(p["cat_row"].identity_hiding for p in planned)),
            restricted=bool(any_sensitive),
            sla_days=max_sla_days,
            sla_deadline=now + timedelta(days=max_sla_days),
            last_actor="CITIZEN" if actor_role == "citizen" else "HUMAN",
            grievance_type=grievance_type,
            lead_department_id=lead_dept.department_id,
            orchestration_status=STATUS_PENDING_APPROVAL if sensitive_gate else "PENDING_RESOLUTION",
            policy_version=policy_version,
            created_at=now,
            updated_at=now,
        )
        try:
            db.add(ticket_obj)
            db.flush()
            ticket = ticket_obj
            created_ticket = True
        except DuplicateRecordError:
            db.rollback()
            ticket = db.get(Ticket, new_tid)
            if ticket is None:
                raise
    else:
        # Preserve existing ticket fields while enriching orchestration metadata safely
        snap = dict(ticket.analysis_snapshot_json or {})
        existing_collected = dict(snap.get("collected_fields") or {})
        existing_collected.update({k: v for k, v in merged_fields.items() if v})
        snap["collected_fields"] = existing_collected
        snap.setdefault("location_details", {"district": loc_district, "area": loc_area, "landmark": loc_landmark})
        ticket.analysis_snapshot_json = snap
        if any_sensitive:
            ticket.sensitive = True
            ticket.restricted = True
        if not ticket.lead_department_id:
            ticket.lead_department_id = lead_plan["dept"].department_id
        if not ticket.policy_version:
            ticket.policy_version = policy_version
        merged_fields = existing_collected

    # Highest priority safety/sensitivity gate
    normal_auto = bool((policy.get("routing") or {}).get("normal_auto_route", True))
    sensitive_gate = bool(
        ticket.sensitive
        or ticket.restricted
        or ticket.identity_hiding
        or any_sensitive
        or requires_safety_review
        or not normal_auto
    )

    existing_issues = db.query(GrievanceIssue).filter(GrievanceIssue.grievance_id == ticket.ticket_id).all()
    next_num = _next_issue_number(existing_issues)
    issues_by_key: dict[str, GrievanceIssue] = {i.issue_key: i for i in existing_issues}
    created_any_issue = False
    created_any_wo = False
    created_any_dep = False

    cat_to_wo: dict[str, WorkOrder] = {}
    planned_by_cat: dict[str, dict[str, Any]] = {}
    wo_by_id: dict[str, WorkOrder] = {
        w.work_order_id: w for w in db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket.ticket_id).all()
    }

    loc_context_text = " ".join(p for p in (loc_label, loc_area, loc_district, loc_landmark) if p)

    for plan in planned:
        ikey = plan["issue_key"]
        if ikey in issues_by_key:
            iss_row = issues_by_key[ikey]
        else:
            code = f"ISS-{next_num:03d}"
            next_num += 1
            iss_row, is_new_iss = _get_or_create_issue(
                db,
                ticket_id=ticket.ticket_id,
                issue_key=ikey,
                issue_code=code,
                category_id=plan["category_id"],
                category=plan["category"],
                description=plan["description"],
                source_text=plan["source_text"],
                is_sensitive=plan["is_sensitive"],
            )
            issues_by_key[ikey] = iss_row
            created_any_issue = created_any_issue or is_new_iss

        # Strict per-issue source context (never copy unrelated sensitive excerpts)
        scoped_ctx = iss_row.source_text or plan["source_text"] or plan["description"]
        missing = _missing_fields_for_wo(
            issue_category=plan["category"],
            issue_category_id=plan["category_id"],
            department_id=plan["dept"].department_id,
            required_fields=plan["required_fields"],
            collected_fields=merged_fields,
            context_text=f"{scoped_ctx} {loc_context_text}".strip(),
            field_definitions=policy.get("field_definitions") or [],
        )
        if sensitive_gate:
            init_status = STATUS_PENDING_APPROVAL
            routing_approved = False
        elif missing:
            init_status = STATUS_AWAITING_INFORMATION
            routing_approved = True
        else:
            init_status = STATUS_READY
            routing_approved = True

        wo_row, is_new_wo = _get_or_create_work_order(
            db,
            ticket=ticket,
            issue=iss_row,
            dept=plan["dept"],
            task_type=plan["task_type"],
            sla_hours=plan["sla_hours"],
            policy_version=policy_version,
            status=init_status,
            routing_approved=routing_approved,
            source_context=scoped_ctx,
            is_mandatory=True,
            notes=(f"Missing required intake fields: {', '.join(missing)}" if (missing and not sensitive_gate) else ""),
        )
        created_any_wo = created_any_wo or is_new_wo
        wo_by_id[wo_row.work_order_id] = wo_row
        cat_to_wo[plan["category"].upper()] = wo_row
        planned_by_cat[plan["category"].upper()] = plan

    # Optional grounded hybrid SAFETY_INSPECTION WO when WATER_LEAKAGE affects STREETLIGHT_DAMAGE
    # without an explicit ELECTRICAL_HAZARD issue already extracted.
    safety_wo: WorkOrder | None = cat_to_wo.get("ELECTRICAL_HAZARD")
    extra_edges: list[tuple[str, str, str, str]] = []
    has_water_light_link = any(
        _slug(str(r.get("source") or "")).upper() == "WATER_LEAKAGE"
        and _slug(str(r.get("target") or "")).upper() == "STREETLIGHT_DAMAGE"
        for r in relationships
    )
    if (
        safety_wo is None
        and "WATER_LEAKAGE" in cat_to_wo
        and "STREETLIGHT_DAMAGE" in cat_to_wo
        and has_water_light_link
    ):
        elec_cat = _resolve_category_row(db, category="ELECTRICAL_HAZARD")
        if elec_cat is not None:
            elec_code, elec_row = elec_cat
            try:
                elec_dept, elec_sla, _t, _rf = _resolve_issue_routing(
                    db,
                    policy,
                    category=elec_code,
                    category_id=elec_row.category_id,
                    cat_row=elec_row,
                )
            except OrchestrationError:
                elec_dept = planned_by_cat["STREETLIGHT_DAMAGE"]["dept"]
                elec_sla = max(1, int(elec_row.sla_days or 1)) * 24
            light_issue = issues_by_key.get(planned_by_cat["STREETLIGHT_DAMAGE"]["issue_key"])
            if light_issue is not None:
                safety_wo, is_new_safety = _get_or_create_work_order(
                    db,
                    ticket=ticket,
                    issue=light_issue,
                    dept=elec_dept,
                    task_type="SAFETY_INSPECTION",
                    sla_hours=min(elec_sla, 24),
                    policy_version=policy_version,
                    status=STATUS_PENDING_APPROVAL if sensitive_gate else STATUS_READY,
                    routing_approved=not sensitive_gate,
                    source_context=light_issue.source_text,
                    is_mandatory=True,
                    notes="Electrical safety inspection prerequisite for wet/damaged streetlight area.",
                )
                created_any_wo = created_any_wo or is_new_safety
                wo_by_id[safety_wo.work_order_id] = safety_wo
                extra_edges.append((
                    safety_wo.work_order_id,
                    cat_to_wo["STREETLIGHT_DAMAGE"].work_order_id,
                    "SAFETY_PREREQUISITE",
                    "VERIFIED",
                ))
                extra_edges.append((
                    safety_wo.work_order_id,
                    cat_to_wo["WATER_LEAKAGE"].work_order_id,
                    "SAFETY_PREREQUISITE",
                    "VERIFIED",
                ))

    # Build candidate dependencies from policy rules + extraction SAFETY_PREREQUISITE edges
    existing_deps = db.query(WorkOrderDependency).filter(WorkOrderDependency.grievance_id == ticket.ticket_id).all()
    candidate_dep_specs: list[tuple[str, str, str, str, bool]] = []
    seen_pairs: set[tuple[str, str]] = {(d.predecessor_id, d.successor_id) for d in existing_deps}

    for dep_rule in policy.get("dependency_rules") or []:
        if not isinstance(dep_rule, dict):
            continue
        src_cat, tgt_cat = _dep_endpoints(dep_rule)
        pred_wo = cat_to_wo.get(src_cat)
        succ_wo = cat_to_wo.get(tgt_cat)
        if pred_wo is None or succ_wo is None or pred_wo.work_order_id == succ_wo.work_order_id:
            continue
        pair = (pred_wo.work_order_id, succ_wo.work_order_id)
        if pair not in seen_pairs:
            seen_pairs.add(pair)
            candidate_dep_specs.append((
                pair[0],
                pair[1],
                str(dep_rule.get("dependency_type") or "SEQUENTIAL").upper(),
                str(dep_rule.get("release_condition") or "VERIFIED").upper(),
                bool(dep_rule.get("is_mandatory", True)),
            ))

    for rel in relationships:
        if str(rel.get("type") or "").upper() != "SAFETY_PREREQUISITE":
            continue
        src_cat = _slug(str(rel.get("source") or "")).upper()
        tgt_cat = _slug(str(rel.get("target") or "")).upper()
        pred_wo = cat_to_wo.get(src_cat)
        succ_wo = cat_to_wo.get(tgt_cat)
        if pred_wo is None or succ_wo is None or pred_wo.work_order_id == succ_wo.work_order_id:
            continue
        pair = (pred_wo.work_order_id, succ_wo.work_order_id)
        if pair not in seen_pairs:
            seen_pairs.add(pair)
            candidate_dep_specs.append((pair[0], pair[1], "SAFETY_PREREQUISITE", "VERIFIED", True))

    for pred_id, succ_id, dtype, rcond in extra_edges:
        pair = (pred_id, succ_id)
        if pred_id != succ_id and pair not in seen_pairs:
            seen_pairs.add(pair)
            candidate_dep_specs.append((pred_id, succ_id, dtype, rcond, True))

    all_nodes = list(wo_by_id.keys())
    all_edges = [(d.predecessor_id, d.successor_id) for d in existing_deps] + [
        (spec[0], spec[1]) for spec in candidate_dep_specs
    ]
    if all_edges:
        validate_dag(all_nodes, all_edges)

    for pred_id, succ_id, dtype, rcond, mandatory in candidate_dep_specs:
        _dep, is_new_dep = _get_or_create_dependency(
            db,
            grievance_id=ticket.ticket_id,
            predecessor_id=pred_id,
            successor_id=succ_id,
            dependency_type=dtype,
            release_condition=rcond,
            is_mandatory=mandatory,
        )
        created_any_dep = created_any_dep or is_new_dep

    # If upgrading an existing single-dept ticket into orchestrated issue-linked WOs, cleanly supersede
    # any unlinked legacy WorkOrder created before issue splitting so it never orphans or blocks closure.
    if existing_ticket is not None and created_any_wo:
        for legacy_wo in list(wo_by_id.values()):
            if (
                legacy_wo.issue_id is None
                and legacy_wo.ticket_id == ticket.ticket_id
                and _norm_status(legacy_wo) not in {STATUS_CANCELLED, STATUS_VERIFIED}
            ):
                legacy_wo.status = STATUS_CANCELLED
                legacy_wo.is_mandatory = False
                legacy_wo.waived_reason = "Superseded by multi-department orchestrated work orders."
                legacy_wo.notes = _append_note(
                    legacy_wo.notes,
                    "Superseded by multi-department orchestrated work orders.",
                )
                legacy_wo.updated_at = utc_now()
        db.flush()

    # Recompute DAG statuses and parent status
    recalculate_blocked_ready(db, ticket.ticket_id)
    all_wos = db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket.ticket_id).all()
    all_dept_ids = {w.department_id for w in all_wos if w.department_id and _norm_status(w) != STATUS_CANCELLED}
    ticket.grievance_type = "MULTI_DEPARTMENT" if len(all_dept_ids) >= 2 else "SINGLE"
    ticket.policy_version = policy_version
    _sync_parent_status(ticket, all_wos)
    ticket.updated_at = utc_now()
    db.flush()

    mutated = bool(created_ticket or created_any_issue or created_any_wo or created_any_dep)
    if mutated:
        _append_timeline(
            db,
            ticket=ticket,
            event_type="ORCHESTRATION_CREATED" if created_ticket else "ORCHESTRATION_UPDATED",
            actor="AI_SYSTEM",
            actor_id="agent:orchestrator",
            status_to=ticket.orchestration_status,
            model=str(extraction.get("model") or "deterministic-multi-issue-v1"),
            confidence=float(extraction.get("confidence") or 0.0),
            reasoning=(
                f"Orchestrated {len(all_wos)} work order(s) across {len(all_dept_ids)} department(s) "
                f"under policy {policy_version} ({ticket.orchestration_status})."
            ),
            details={
                "grievance_type": ticket.grievance_type,
                "sensitive_gate": sensitive_gate,
                "work_order_ids": [w.work_order_id for w in all_wos],
                "policy_version": policy_version,
            },
        )
        log_ai_audit(
            db,
            agent="orchestrator",
            model=str(extraction.get("model") or "deterministic-multi-issue-v1"),
            confidence=float(extraction.get("confidence") or 0.0),
            reasoning=(
                f"Created/updated orchestrated grievance {ticket.ticket_id} with {len(all_wos)} work orders "
                f"(sensitive_gate={sensitive_gate}, policy={policy_version})."
            ),
            action="GRIEVANCE_ORCHESTRATED",
            ticket_id=ticket.ticket_id,
            incident_id=ticket.incident_id,
            rule_applied=f"orchestration_policy:{policy_version}",
            output_ref=f"tickets/{ticket.ticket_id}",
            trace_id=ticket.trace_id,
            commit=False,
        )
    db.commit()

    if created_ticket:
        try:
            from app.core.notifications import dispatch_ticket_status_notifications

            is_restricted_ticket = bool(ticket.restricted or ticket.sensitive or ticket.identity_hiding)
            sub_msg = (
                f"Your confidential grievance {ticket.ticket_id} has been received."
                if is_restricted_ticket
                else f"Your grievance {ticket.ticket_id} has been registered across {len(all_dept_ids)} department(s)."
            )
            dispatch_ticket_status_notifications(
                db,
                ticket=ticket,
                status_to=ticket.status or "RECEIVED",
                status_from=None,
                event_type="GRIEVANCE_SUBMITTED",
                actor="AI_SYSTEM",
                message=sub_msg,
                idempotency_key=f"submit-{ticket.ticket_id}",
                emit_sse=True,
            )
            db.commit()
        except Exception as exc:
            db.rollback()
            logger.warning("Orchestration submission notification skipped for %s (%s)", ticket.ticket_id, type(exc).__name__)

    bundle = get_orchestration_bundle(db, ticket, actor_role=actor_role or "admin", actor_dept_id=actor_dept)
    bundle["created"] = created_ticket
    bundle["idempotent_replay"] = not mutated
    bundle["extraction"] = extraction
    return bundle


# ---------------------------------------------------------------------------
# Lifecycle Actions (RBAC-ready & Audited)
# ---------------------------------------------------------------------------


def approve_routing(db: Session, ticket: Ticket, actor: User, note: str = "") -> dict[str, Any]:
    """Approve sensitive/review-gated routing and release work orders into the DAG."""
    actor_id, actor_role, actor_dept = _actor_info(actor)
    is_sensitive_ticket = bool(ticket.sensitive or ticket.restricted or ticket.identity_hiding)
    allowed = _SENSITIVE_ROLES if is_sensitive_ticket else _STAFF_ROLES
    if actor_role not in allowed:
        raise OrchestrationError(f"Role '{actor_role}' is not authorized to approve routing.", 403)

    policy = get_active_orchestration_policy(db)
    wos = db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket.ticket_id).all()
    if not wos:
        raise OrchestrationError("No work orders found for this grievance.", 404)

    issues_by_id = {
        i.issue_id: i for i in db.query(GrievanceIssue).filter(GrievanceIssue.grievance_id == ticket.ticket_id).all()
    }
    snap = ticket.analysis_snapshot_json if isinstance(ticket.analysis_snapshot_json, dict) else {}
    collected = dict(snap.get("collected_fields") or {})
    loc_details = snap.get("location_details") if isinstance(snap.get("location_details"), dict) else {}
    loc_text = " ".join(
        str(p)
        for p in (
            ticket.location,
            ticket.broad_location_locality,
            ticket.broad_location_taluka,
            loc_details.get("landmark"),
        )
        if p
    )

    released_ids: list[str] = []
    now = utc_now()
    for wo in wos:
        if not _is_routing_approved(wo) or _norm_status(wo) == STATUS_PENDING_APPROVAL:
            wo.routing_approved = True
            if _norm_status(wo) == STATUS_PENDING_APPROVAL:
                iss = issues_by_id.get(wo.issue_id or "")
                rule = _find_rule_for_issue(
                    policy,
                    category=iss.category if iss else None,
                    category_id=iss.category_id if iss else None,
                    department_id=wo.department_id,
                )
                req_fields = list((rule or {}).get("required_fields") or [])
                missing = _missing_fields_for_wo(
                    issue_category=iss.category if iss else "",
                    issue_category_id=iss.category_id if iss else "",
                    department_id=wo.department_id,
                    required_fields=req_fields,
                    collected_fields=collected,
                    context_text=f"{wo.source_context or ''} {loc_text}".strip(),
                    field_definitions=policy.get("field_definitions") or [],
                )
                wo.status = STATUS_AWAITING_INFORMATION if missing else STATUS_READY
            wo.notes = _append_note(wo.notes, note or "Routing approved by authorized officer.")
            wo.updated_at = now
            released_ids.append(wo.work_order_id)

    db.flush()
    recalculate_blocked_ready(db, ticket.ticket_id)
    wos = db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket.ticket_id).all()
    prev_status = ticket.orchestration_status
    _sync_parent_status(ticket, wos)
    if ticket.status == "PENDING_REVIEW":
        ticket.status = "RECEIVED"
    ticket.last_actor = "HUMAN"
    ticket.updated_at = now

    _append_timeline(
        db,
        ticket=ticket,
        event_type="ROUTING_APPROVED",
        actor=_audit_actor_type(actor_role),
        actor_id=actor_id,
        actor_role=actor_role,
        status_from=prev_status,
        status_to=ticket.orchestration_status,
        reasoning=note or f"Approved routing for {len(released_ids)} work order(s).",
        details={"released_work_order_ids": released_ids},
    )
    log_human_audit(
        db,
        actor=_audit_actor_type(actor_role),  # type: ignore[arg-type]
        actor_id=actor_id,
        action="ORCHESTRATION_ROUTING_APPROVED",
        reasoning=note or f"Approved routing for {ticket.ticket_id} ({len(released_ids)} work orders).",
        ticket_id=ticket.ticket_id,
        incident_id=ticket.incident_id,
        output_ref=f"tickets/{ticket.ticket_id}",
        trace_id=ticket.trace_id,
        commit=False,
    )
    db.commit()
    return get_orchestration_bundle(db, ticket, actor_role=actor_role, actor_dept_id=actor_dept)


def add_issue_to_grievance(db: Session, ticket: Ticket, payload: dict[str, Any], actor: User) -> dict[str, Any]:
    """Add a new normalized issue + idempotent work order + validated dependencies to an existing grievance."""
    actor_id, actor_role, actor_dept = _actor_info(actor)
    is_owner = actor_role == "citizen" and ticket.user_id == actor_id
    if actor_role not in _STAFF_ROLES and not is_owner:
        raise OrchestrationError(f"Role '{actor_role}' is not authorized to add issues to this grievance.", 403)
    if ticket.status == "CLOSED":
        raise OrchestrationError("Cannot add an issue to a CLOSED grievance.", 409)
    if not isinstance(payload, dict):
        raise OrchestrationError("Payload must be a JSON object.", 422)

    resolved = _resolve_category_row(
        db,
        category_id=payload.get("category_id"),
        category=payload.get("category"),
    )
    if resolved is None:
        raise OrchestrationError("Issue category does not match any active CategoryMaster row.", 422)
    canonical, cat_row = resolved

    policy = get_active_orchestration_policy(db)
    policy_version = str(policy.get("policy_version") or ticket.policy_version or "V1")
    explicit_dept = payload.get("department_id") or payload.get("department")
    dept, default_sla_hours, default_task_type, rule_req_fields = _resolve_issue_routing(
        db,
        policy,
        category=canonical,
        category_id=cat_row.category_id,
        cat_row=cat_row,
        explicit_department=str(explicit_dept) if explicit_dept else None,
    )

    sla_raw = payload.get("sla_hours")
    if sla_raw is not None:
        if isinstance(sla_raw, bool) or not isinstance(sla_raw, int) or not (1 <= sla_raw <= 8760):
            raise OrchestrationError("sla_hours must be an integer between 1 and 8760.", 422)
        sla_hours = sla_raw
    else:
        sla_hours = default_sla_hours

    task_type = str(payload.get("task_type") or default_task_type).strip().upper()
    description = str(payload.get("description") or f"{cat_row.category} - {cat_row.subcategory}").strip()
    source_text = str(payload.get("source_text") or description).strip()
    is_sensitive = bool(
        payload.get("is_sensitive")
        or cat_row.sensitive
        or cat_row.identity_hiding
        or canonical in _SAFETY_PRIORITY_CATEGORIES
    )
    is_mandatory = bool(payload.get("is_mandatory", True))
    req_fields = list(payload.get("required_fields") or rule_req_fields)

    existing_issues = db.query(GrievanceIssue).filter(GrievanceIssue.grievance_id == ticket.ticket_id).all()
    existing_wos = db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket.ticket_id).all()
    existing_deps = db.query(WorkOrderDependency).filter(WorkOrderDependency.grievance_id == ticket.ticket_id).all()
    wo_by_id = {w.work_order_id: w for w in existing_wos}
    issue_key = _slug(str(payload.get("issue_key") or canonical)) or canonical.lower()
    existing_issue = next((i for i in existing_issues if i.issue_key == issue_key), None)

    # Pre-resolve explicit dependency references BEFORE mutating DB so cycles fail cleanly!
    raw_depends_on = list(payload.get("depends_on") or payload.get("dependencies") or [])
    raw_blocks = list(payload.get("blocks") or [])
    temp_new_node = f"__NEW__:{issue_key}:{task_type}"
    if existing_issue is not None:
        idem_preview = build_idempotency_key(ticket.ticket_id, existing_issue.issue_code, task_type)
        existing_same_wo = next((w for w in existing_wos if w.idempotency_key == idem_preview), None)
        if existing_same_wo is not None:
            temp_new_node = existing_same_wo.work_order_id

    def _resolve_ref_wo(ref: Any) -> str:
        ref_s = str(ref.get("work_order_id") or ref.get("predecessor_id") or ref.get("id") if isinstance(ref, dict) else ref).strip()
        if ref_s in wo_by_id:
            return ref_s
        for w in existing_wos:
            if w.issue_id and w.issue_id.lower() == ref_s.lower():
                return w.work_order_id
        for iss in existing_issues:
            if iss.issue_key == _slug(ref_s) or iss.category.upper() == ref_s.upper() or iss.issue_code.upper() == ref_s.upper():
                matched = next((w for w in existing_wos if w.issue_id == iss.issue_id), None)
                if matched is not None:
                    return matched.work_order_id
        raise OrchestrationError(f"Unknown dependency work order reference '{ref_s}'.", 422)

    resolved_pred_edges: list[tuple[str, str, str]] = []
    for item in raw_depends_on:
        pred_id = _resolve_ref_wo(item)
        dtype = str(item.get("dependency_type") or "SEQUENTIAL").upper() if isinstance(item, dict) else "SEQUENTIAL"
        rcond = str(item.get("release_condition") or "VERIFIED").upper() if isinstance(item, dict) else "VERIFIED"
        if rcond not in _ALLOWED_RELEASE_CONDITIONS:
            raise OrchestrationError(f"Invalid release_condition '{rcond}'.", 422)
        resolved_pred_edges.append((pred_id, dtype, rcond))

    resolved_succ_edges: list[tuple[str, str, str]] = []
    for item in raw_blocks:
        succ_id = _resolve_ref_wo(item)
        dtype = str(item.get("dependency_type") or "SEQUENTIAL").upper() if isinstance(item, dict) else "SEQUENTIAL"
        rcond = str(item.get("release_condition") or "VERIFIED").upper() if isinstance(item, dict) else "VERIFIED"
        if rcond not in _ALLOWED_RELEASE_CONDITIONS:
            raise OrchestrationError(f"Invalid release_condition '{rcond}'.", 422)
        resolved_succ_edges.append((succ_id, dtype, rcond))

    preview_nodes = list(wo_by_id.keys())
    if temp_new_node not in preview_nodes:
        preview_nodes.append(temp_new_node)
    preview_edges = (
        [(d.predecessor_id, d.successor_id) for d in existing_deps]
        + [(pred_id, temp_new_node) for pred_id, _dt, _rc in resolved_pred_edges]
        + [(temp_new_node, succ_id) for succ_id, _dt, _rc in resolved_succ_edges]
    )
    if preview_edges:
        validate_dag(preview_nodes, preview_edges)

    # Persist issue & work order idempotently
    if existing_issue is not None:
        iss_row = existing_issue
    else:
        iss_row, _ = _get_or_create_issue(
            db,
            ticket_id=ticket.ticket_id,
            issue_key=issue_key,
            issue_code=f"ISS-{_next_issue_number(existing_issues):03d}",
            category_id=cat_row.category_id,
            category=canonical,
            description=description,
            source_text=source_text,
            is_sensitive=is_sensitive,
        )

    normal_auto = bool((policy.get("routing") or {}).get("normal_auto_route", True))
    sensitive_gate = bool(is_sensitive or ticket.sensitive or ticket.restricted or ticket.identity_hiding or not normal_auto)
    snap = ticket.analysis_snapshot_json if isinstance(ticket.analysis_snapshot_json, dict) else {}
    collected = dict(snap.get("collected_fields") or {})
    missing = _missing_fields_for_wo(
        issue_category=canonical,
        issue_category_id=cat_row.category_id,
        department_id=dept.department_id,
        required_fields=req_fields,
        collected_fields=collected,
        context_text=f"{iss_row.source_text} {ticket.location or ''}".strip(),
        field_definitions=policy.get("field_definitions") or [],
    )
    init_status = (
        STATUS_PENDING_APPROVAL
        if sensitive_gate
        else (STATUS_AWAITING_INFORMATION if missing else STATUS_READY)
    )
    wo_row, _ = _get_or_create_work_order(
        db,
        ticket=ticket,
        issue=iss_row,
        dept=dept,
        task_type=task_type,
        sla_hours=sla_hours,
        policy_version=policy_version,
        status=init_status,
        routing_approved=not sensitive_gate,
        source_context=iss_row.source_text,
        is_mandatory=is_mandatory,
        notes=(f"Missing required intake fields: {', '.join(missing)}" if (missing and not sensitive_gate) else ""),
    )

    for pred_id, dtype, rcond in resolved_pred_edges:
        _get_or_create_dependency(
            db,
            grievance_id=ticket.ticket_id,
            predecessor_id=pred_id,
            successor_id=wo_row.work_order_id,
            dependency_type=dtype,
            release_condition=rcond,
        )
    for succ_id, dtype, rcond in resolved_succ_edges:
        _get_or_create_dependency(
            db,
            grievance_id=ticket.ticket_id,
            predecessor_id=wo_row.work_order_id,
            successor_id=succ_id,
            dependency_type=dtype,
            release_condition=rcond,
        )

    if is_sensitive:
        ticket.sensitive = True
        ticket.restricted = True
    recalculate_blocked_ready(db, ticket.ticket_id)
    all_wos = db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket.ticket_id).all()
    if len({w.department_id for w in all_wos if w.department_id}) >= 2:
        ticket.grievance_type = "MULTI_DEPARTMENT"
    _sync_parent_status(ticket, all_wos)
    ticket.updated_at = utc_now()

    _append_timeline(
        db,
        ticket=ticket,
        event_type="ISSUE_ADDED",
        actor=_audit_actor_type(actor_role),
        actor_id=actor_id,
        actor_role=actor_role,
        status_to=ticket.orchestration_status,
        reasoning=f"Added issue {iss_row.issue_code} ({canonical}) -> {wo_row.work_order_id} ({dept.department_name}).",
        details={
            "issue_id": iss_row.issue_id,
            "work_order_id": wo_row.work_order_id,
            "department_id": dept.department_id,
            "sensitive": is_sensitive,
        },
    )
    log_human_audit(
        db,
        actor=_audit_actor_type(actor_role),  # type: ignore[arg-type]
        actor_id=actor_id,
        action="ORCHESTRATION_ISSUE_ADDED",
        reasoning=f"Added issue {canonical} and work order {wo_row.work_order_id} to {ticket.ticket_id}.",
        ticket_id=ticket.ticket_id,
        incident_id=ticket.incident_id,
        output_ref=f"work_orders/{wo_row.work_order_id}",
        trace_id=ticket.trace_id,
        commit=False,
    )
    db.commit()
    return get_orchestration_bundle(db, ticket, actor_role=actor_role, actor_dept_id=actor_dept)


def _check_wo_access(actor_role: str, actor_dept: str | None, wo: WorkOrder, *, allow_citizen: bool = False) -> None:
    if actor_role in _STAFF_ROLES:
        return
    if actor_role == "department":
        if not actor_dept or actor_dept != wo.department_id:
            raise OrchestrationError("Department officer cannot modify another department's work order.", 403)
        return
    if allow_citizen and actor_role == "citizen":
        return
    raise OrchestrationError(f"Role '{actor_role}' is not authorized for this work order action.", 403)


def assign_work_order(
    db: Session,
    wo: WorkOrder,
    *,
    actor: User,
    assignee_id: str | None = None,
    department_id: str | None = None,
    note: str = "",
) -> dict[str, Any]:
    """Assign a READY/ASSIGNED/REOPENED work order to a validated department officer."""
    actor_id, actor_role, actor_dept = _actor_info(actor)
    _check_wo_access(actor_role, actor_dept, wo)

    ticket = db.get(Ticket, wo.ticket_id)
    if ticket is None:
        raise OrchestrationError("Parent grievance ticket not found.", 404)
    if not _is_routing_approved(wo) or _norm_status(wo) == STATUS_PENDING_APPROVAL:
        raise OrchestrationError("Cannot assign a work order while routing approval is pending.", 409)
    cur = _norm_status(wo)
    if cur == STATUS_BLOCKED:
        raise OrchestrationError("Cannot assign a BLOCKED work order until prerequisites are satisfied.", 409)
    if cur not in {STATUS_READY, STATUS_ASSIGNED, STATUS_REOPENED}:
        raise OrchestrationError(f"Work order in status '{cur}' cannot be assigned.", 409)

    dept_changed = False
    if department_id and department_id != wo.department_id and work_order_bridge.is_linked(ticket.ticket_id, wo.work_order_id):
        raise OrchestrationError("Move this work with a task transfer, so the other department can accept it.", 409)
    if department_id:
        if actor_role == "department" and department_id != actor_dept:
            raise OrchestrationError("Department officers cannot reassign work orders to another department.", 403)
        dept = _resolve_department(db, department_id)
        if dept is None:
            raise OrchestrationError(f"Unknown or inactive department '{department_id}'.", 422)
        dept_changed = dept.department_id != wo.department_id
        wo.department_id = dept.department_id
        wo.department = dept.department_name

    if assignee_id is not None and not assignee_id.strip():
        wo.assignee_id = None
    elif assignee_id:
        assignee = db.get(User, assignee_id.strip())
        if assignee is None:
            raise OrchestrationError(f"Assignee user '{assignee_id}' not found.", 404)
        if not assignee.is_active:
            raise OrchestrationError("Cannot assign work order to an inactive user.", 422)
        if assignee.role == "department" and assignee.department_id and assignee.department_id != wo.department_id:
            raise OrchestrationError(
                f"User '{assignee_id}' does not belong to department '{wo.department_id}'.",
                422,
            )
        wo.assignee_id = assignee.user_id
    elif dept_changed:
        # Clear stale officer/label from previous department when reassigning to a new queue.
        wo.assignee_id = None

    wo.status = STATUS_ASSIGNED
    wo.notes = _append_note(wo.notes, note or f"Assigned to {wo.assignee_id or wo.department}.")
    wo.updated_at = utc_now()
    db.flush()

    all_wos = db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket.ticket_id).all()
    _sync_parent_status(ticket, all_wos)
    ticket.updated_at = utc_now()

    _append_timeline(
        db,
        ticket=ticket,
        event_type="WORK_ORDER_ASSIGNED",
        actor=_audit_actor_type(actor_role),
        actor_id=actor_id,
        actor_role=actor_role,
        status_from=cur,
        status_to=STATUS_ASSIGNED,
        reasoning=note or f"Work order {wo.work_order_id} assigned to {wo.assignee_id or wo.department}.",
        details={
            "work_order_id": wo.work_order_id,
            "department_id": wo.department_id,
            "assignee_id": wo.assignee_id,
        },
    )
    log_human_audit(
        db,
        actor=_audit_actor_type(actor_role),  # type: ignore[arg-type]
        actor_id=actor_id,
        action="WORK_ORDER_ASSIGNED",
        reasoning=note or f"Assigned {wo.work_order_id} ({wo.department}) to {wo.assignee_id or 'department queue'}.",
        ticket_id=ticket.ticket_id,
        incident_id=ticket.incident_id,
        output_ref=f"work_orders/{wo.work_order_id}",
        trace_id=ticket.trace_id,
        commit=False,
    )
    db.commit()
    return get_orchestration_bundle(db, ticket, actor_role=actor_role, actor_dept_id=actor_dept)


def transition_work_order_status(
    db: Session,
    wo: WorkOrder,
    *,
    status: str,
    actor: User,
    note: str = "",
    waive_reason: str | None = None,
    allow_admin_restore: bool = False,
) -> dict[str, Any]:
    """Enforce DAG, approval, RBAC, and valid state-machine transitions for a work order."""
    actor_id, actor_role, actor_dept = _actor_info(actor)
    _check_wo_access(actor_role, actor_dept, wo)

    target = str(status or "").strip().upper()
    if target not in WO_STATUSES:
        raise OrchestrationError(f"Unsupported work order status '{target}'.", 422)

    ticket = db.get(Ticket, wo.ticket_id)
    if ticket is None:
        raise OrchestrationError("Parent grievance ticket not found.", 404)

    cur = _norm_status(wo)
    if cur == target:
        return get_orchestration_bundle(db, ticket, actor_role=actor_role, actor_dept_id=actor_dept)

    if cur == STATUS_CANCELLED:
        if not (actor_role == "admin" and allow_admin_restore and len((note or "").strip()) >= 5):
            raise OrchestrationError("CANCELLED work orders cannot be moved back without explicit admin action.", 409)
    elif cur == STATUS_VERIFIED and target == STATUS_IN_PROGRESS:
        raise OrchestrationError(
            "VERIFIED work orders cannot jump directly to IN_PROGRESS; use reopen_work_order.",
            409,
        )
    elif cur == STATUS_VERIFIED and target == STATUS_REOPENED:
        if len((note or "").strip()) < 5:
            raise OrchestrationError("Reopening a VERIFIED work order requires a reason of at least 5 characters.", 422)
        return reopen_work_order(db, wo, actor=actor, reason=note)
    elif target not in VALID_WO_TRANSITIONS.get(cur, frozenset()):
        raise OrchestrationError(f"Invalid work order transition from '{cur}' to '{target}'.", 409)

    if not _is_routing_approved(wo) and target not in {STATUS_PENDING_APPROVAL, STATUS_CANCELLED}:
        raise OrchestrationError("Routing approval is required before progressing this work order.", 409)

    if target == STATUS_CANCELLED:
        if actor_role not in _SUPERVISOR_ROLES:
            raise OrchestrationError("Only supervisors or admins can cancel/waive a work order.", 403)
        clean_reason, _ = redact_text((waive_reason or note or "").strip())
        if len(clean_reason) < 5:
            raise OrchestrationError("Cancelling/waiving a work order requires a reason of at least 5 characters.", 422)
        wo.waived_reason = clean_reason[:500]

    if target == STATUS_VERIFIED and actor_role not in _STAFF_ROLES:
        raise OrchestrationError("Field departments cannot self-verify; submit PENDING_VERIFICATION for review.", 403)

    if cur == STATUS_PENDING_APPROVAL and target in {STATUS_READY, STATUS_BLOCKED, STATUS_AWAITING_INFORMATION}:
        if actor_role not in (_SENSITIVE_ROLES if (ticket.sensitive or ticket.restricted or ticket.identity_hiding) else _STAFF_ROLES):
            raise OrchestrationError("Role is not authorized to release routing approval.", 403)
        wo.routing_approved = True

    if target in {STATUS_ASSIGNED, STATUS_IN_PROGRESS, STATUS_PENDING_VERIFICATION, STATUS_VERIFIED}:
        all_wos = db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket.ticket_id).all()
        deps = db.query(WorkOrderDependency).filter(WorkOrderDependency.grievance_id == ticket.ticket_id).all()
        incoming: dict[str, list[WorkOrderDependency]] = defaultdict(list)
        for d in deps:
            incoming[d.successor_id].append(d)
        unmet = _unmet_predecessors(wo.work_order_id, {w.work_order_id: w for w in all_wos}, incoming)
        if unmet:
            raise OrchestrationError(
                "Cannot progress work order; prerequisite dependencies are not yet satisfied.",
                409,
                details={
                    "unmet_dependencies": [
                        {
                            "predecessor_id": d.predecessor_id,
                            "dependency_type": d.dependency_type,
                            "release_condition": d.release_condition,
                        }
                        for d in unmet
                    ]
                },
            )
    if target == STATUS_VERIFIED:
        flow = task_engine.load(ticket.ticket_id) or {}
        linked_task = next((t for t in flow.get("tasks", []) if t.get("work_order_id") == wo.work_order_id), None)
        if linked_task is not None:
            from app.services.field_verification import blocks_task

            blocked_ev = blocks_task(ticket, linked_task["task_id"])
            if blocked_ev:
                raise OrchestrationError(blocked_ev, 409)

    now = utc_now()
    wo.status = target
    wo.notes = _append_note(wo.notes, note)
    wo.updated_at = now
    if target == STATUS_PENDING_VERIFICATION:
        wo.completed_at = now
    elif target == STATUS_VERIFIED:
        wo.completed_at = wo.completed_at or now
        wo.verified_at = now
    elif target == STATUS_REOPENED:
        wo.verified_at = None
        ticket.reopen_count = int(ticket.reopen_count or 0) + 1
    db.flush()

    if target == STATUS_VERIFIED and wo.issue_id:
        iss_wos = [
            w for w in db.query(WorkOrder).filter(WorkOrder.issue_id == wo.issue_id).all()
            if _is_mandatory(w) and _norm_status(w) != STATUS_CANCELLED
        ]
        if iss_wos and all(_norm_status(w) == STATUS_VERIFIED for w in iss_wos):
            iss = db.get(GrievanceIssue, wo.issue_id)
            if iss is not None:
                iss.status = STATUS_VERIFIED
                iss.updated_at = now

    recalculate_blocked_ready(db, ticket.ticket_id)
    all_wos = db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket.ticket_id).all()
    _sync_parent_status(ticket, all_wos)
    ticket.last_actor = "DEPARTMENT" if actor_role == "department" else "HUMAN"
    ticket.updated_at = now

    _append_timeline(
        db,
        ticket=ticket,
        event_type="WORK_ORDER_STATUS_CHANGED",
        actor=_audit_actor_type(actor_role),
        actor_id=actor_id,
        actor_role=actor_role,
        status_from=cur,
        status_to=target,
        reasoning=note or f"Work order {wo.work_order_id} moved {cur} -> {target}.",
        details={"work_order_id": wo.work_order_id, "waived_reason": wo.waived_reason},
    )
    log_human_audit(
        db,
        actor=_audit_actor_type(actor_role),  # type: ignore[arg-type]
        actor_id=actor_id,
        action="WORK_ORDER_STATUS_TRANSITION",
        reasoning=note or f"Work order {wo.work_order_id} transitioned {cur} -> {target}.",
        ticket_id=ticket.ticket_id,
        incident_id=ticket.incident_id,
        output_ref=f"work_orders/{wo.work_order_id}",
        trace_id=ticket.trace_id,
        commit=False,
    )
    db.commit()
    return get_orchestration_bundle(db, ticket, actor_role=actor_role, actor_dept_id=actor_dept)


def upload_work_order_evidence(
    db: Session,
    wo: WorkOrder,
    *,
    evidence_type: str,
    file_url: str,
    notes: str = "",
    actor: User,
) -> dict[str, Any]:
    """Attach validated evidence metadata to a work order with PENDING verification status."""
    actor_id, actor_role, actor_dept = _actor_info(actor)
    _check_wo_access(actor_role, actor_dept, wo)

    ticket = db.get(Ticket, wo.ticket_id)
    if ticket is None:
        raise OrchestrationError("Parent grievance ticket not found.", 404)

    url = str(file_url or "").strip()
    if not url or not any(url.startswith(prefix) for prefix in _ALLOWED_URL_PREFIXES):
        raise OrchestrationError(
            "Evidence file_url must start with 'https://', 'http://', or '/api/media/'.",
            422,
        )
    etype = str(evidence_type or "IMAGE").strip().upper()
    if etype not in _ALLOWED_EVIDENCE_TYPES:
        raise OrchestrationError(f"Unsupported evidence_type '{etype}'.", 422)

    clean_notes, _ = redact_text((notes or "").strip())
    ev = WorkOrderEvidence(
        evidence_id=f"EV-{uuid.uuid4().hex[:12].upper()}",
        work_order_id=wo.work_order_id,
        grievance_id=ticket.ticket_id,
        evidence_type=etype,
        file_url=url,
        notes=clean_notes[:1000],
        verification_status="PENDING",
        uploaded_by=actor_id,
        created_at=utc_now(),
    )
    db.add(ev)
    if etype == "BEFORE_PHOTO" and not wo.before_photo_url:
        wo.before_photo_url = url
    elif etype == "AFTER_PHOTO" and not wo.after_photo_url:
        wo.after_photo_url = url
    wo.updated_at = utc_now()
    db.flush()

    _append_timeline(
        db,
        ticket=ticket,
        event_type="WORK_ORDER_EVIDENCE_UPLOADED",
        actor=_audit_actor_type(actor_role),
        actor_id=actor_id,
        actor_role=actor_role,
        reasoning=clean_notes or f"Uploaded {etype} evidence for {wo.work_order_id}.",
        details={"work_order_id": wo.work_order_id, "evidence_id": ev.evidence_id, "evidence_type": etype},
    )
    log_human_audit(
        db,
        actor=_audit_actor_type(actor_role),  # type: ignore[arg-type]
        actor_id=actor_id,
        action="WORK_ORDER_EVIDENCE_UPLOADED",
        reasoning=clean_notes or f"Evidence {ev.evidence_id} ({etype}) uploaded for {wo.work_order_id}.",
        ticket_id=ticket.ticket_id,
        incident_id=ticket.incident_id,
        output_ref=f"work_order_evidence/{ev.evidence_id}",
        trace_id=ticket.trace_id,
        commit=False,
    )
    db.commit()
    return {
        "evidence": _serialize_evidence(ev),
        "orchestration": get_orchestration_bundle(db, ticket, actor_role=actor_role, actor_dept_id=actor_dept),
    }


def verify_work_order(
    db: Session,
    wo: WorkOrder,
    *,
    actor: User,
    decision: str = "VERIFIED",
    evidence_id: str | None = None,
    notes: str = "",
) -> dict[str, Any]:
    """Verify or reject a work order (and its evidence), releasing downstream DAG tasks on VERIFIED."""
    actor_id, actor_role, actor_dept = _actor_info(actor)
    if actor_role not in _STAFF_ROLES:
        raise OrchestrationError(f"Role '{actor_role}' is not authorized to verify work orders.", 403)

    dec = str(decision or "VERIFIED").strip().upper()
    if dec == "APPROVED":
        dec = STATUS_VERIFIED
    if dec not in {STATUS_VERIFIED, "REJECTED"}:
        raise OrchestrationError("Verification decision must be 'VERIFIED' or 'REJECTED'.", 422)

    ticket = db.get(Ticket, wo.ticket_id)
    if ticket is None:
        raise OrchestrationError("Parent grievance ticket not found.", 404)

    cur = _norm_status(wo)
    if not _is_routing_approved(wo) or cur in {STATUS_PENDING_APPROVAL, STATUS_BLOCKED, STATUS_CANCELLED}:
        raise OrchestrationError(f"Work order in status '{cur}' cannot be verified.", 409)

    if dec == STATUS_VERIFIED:
        all_wos = db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket.ticket_id).all()
        deps = db.query(WorkOrderDependency).filter(WorkOrderDependency.grievance_id == ticket.ticket_id).all()
        incoming: dict[str, list[WorkOrderDependency]] = defaultdict(list)
        for d in deps:
            incoming[d.successor_id].append(d)
        unmet = _unmet_predecessors(wo.work_order_id, {w.work_order_id: w for w in all_wos}, incoming)
        if unmet:
            raise OrchestrationError(
                "Cannot verify work order while mandatory prerequisite dependencies remain unsatisfied.",
                409,
                details={"unmet_dependencies": [d.predecessor_id for d in unmet]},
            )
        flow = task_engine.load(ticket.ticket_id) or {}
        linked_task = next((t for t in flow.get("tasks", []) if t.get("work_order_id") == wo.work_order_id), None)
        if linked_task is not None:
            from app.services.field_verification import blocks_task

            blocked_ev = blocks_task(ticket, linked_task["task_id"])
            if blocked_ev:
                raise OrchestrationError(blocked_ev, 409)

    now = utc_now()
    if evidence_id:
        ev = db.get(WorkOrderEvidence, evidence_id)
        if ev is None or ev.work_order_id != wo.work_order_id:
            raise OrchestrationError(f"Evidence '{evidence_id}' not found on work order '{wo.work_order_id}'.", 404)
        ev.verification_status = STATUS_VERIFIED if dec == STATUS_VERIFIED else "REJECTED"
        ev.verified_by = actor_id
        ev.verified_at = now
    else:
        pending_evs = (
            db.query(WorkOrderEvidence)
            .filter(
                WorkOrderEvidence.work_order_id == wo.work_order_id,
                WorkOrderEvidence.verification_status == "PENDING",
            )
            .all()
        )
        for ev in pending_evs:
            ev.verification_status = STATUS_VERIFIED if dec == STATUS_VERIFIED else "REJECTED"
            ev.verified_by = actor_id
            ev.verified_at = now

    if dec == STATUS_VERIFIED:
        wo.status = STATUS_VERIFIED
        wo.completed_at = wo.completed_at or now
        wo.verified_at = now
        wo.notes = _append_note(wo.notes, notes or "Work order verified.")
        if wo.issue_id:
            db.flush()
            iss_wos = [
                w for w in db.query(WorkOrder).filter(WorkOrder.issue_id == wo.issue_id).all()
                if _is_mandatory(w) and _norm_status(w) != STATUS_CANCELLED
            ]
            if iss_wos and all(_norm_status(w) == STATUS_VERIFIED for w in iss_wos):
                iss = db.get(GrievanceIssue, wo.issue_id)
                if iss is not None:
                    iss.status = STATUS_VERIFIED
                    iss.updated_at = now
        db.flush()
        released = recalculate_blocked_ready(db, ticket.ticket_id)
        released_ids = [w.work_order_id for w in released if _norm_status(w) == STATUS_READY]
    else:
        wo.status = STATUS_REOPENED
        wo.verified_at = None
        wo.notes = _append_note(wo.notes, notes or "Verification rejected; work order reopened.")
        ticket.reopen_count = int(ticket.reopen_count or 0) + 1
        if wo.issue_id:
            iss = db.get(GrievanceIssue, wo.issue_id)
            if iss is not None:
                iss.status = STATUS_REOPENED
                iss.updated_at = now
        released_ids = []

    wo.updated_at = now
    db.flush()
    all_wos = db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket.ticket_id).all()
    _sync_parent_status(ticket, all_wos)
    ticket.last_actor = "HUMAN"
    ticket.updated_at = now

    _append_timeline(
        db,
        ticket=ticket,
        event_type="WORK_ORDER_VERIFIED" if dec == STATUS_VERIFIED else "WORK_ORDER_VERIFICATION_REJECTED",
        actor=_audit_actor_type(actor_role),
        actor_id=actor_id,
        actor_role=actor_role,
        status_from=cur,
        status_to=wo.status,
        reasoning=notes or f"Work order {wo.work_order_id} {dec.lower()}.",
        details={
            "work_order_id": wo.work_order_id,
            "evidence_id": evidence_id,
            "released_work_order_ids": released_ids,
        },
    )
    log_human_audit(
        db,
        actor=_audit_actor_type(actor_role),  # type: ignore[arg-type]
        actor_id=actor_id,
        action="WORK_ORDER_VERIFIED" if dec == STATUS_VERIFIED else "WORK_ORDER_REJECTED",
        reasoning=notes or f"Work order {wo.work_order_id} verification decision: {dec}.",
        ticket_id=ticket.ticket_id,
        incident_id=ticket.incident_id,
        output_ref=f"work_orders/{wo.work_order_id}",
        trace_id=ticket.trace_id,
        commit=False,
    )
    db.commit()
    return get_orchestration_bundle(db, ticket, actor_role=actor_role, actor_dept_id=actor_dept)


def reopen_work_order(db: Session, wo: WorkOrder, *, actor: User, reason: str) -> dict[str, Any]:
    """Selectively reopen only this work order while leaving unrelated verified work orders intact."""
    actor_id, actor_role, actor_dept = _actor_info(actor)
    ticket = db.get(Ticket, wo.ticket_id)
    if ticket is None:
        raise OrchestrationError("Parent grievance ticket not found.", 404)
    if actor_role == "citizen" and ticket.user_id != actor_id:
        raise OrchestrationError("Citizens can only reopen work orders on their own grievances.", 403)
    _check_wo_access(actor_role, actor_dept, wo, allow_citizen=(ticket.user_id == actor_id))

    clean_reason, _ = redact_text((reason or "").strip())
    if len(clean_reason) < 5:
        raise OrchestrationError("Reopening a work order requires a reason of at least 5 characters.", 422)

    cur = _norm_status(wo)
    if cur in {STATUS_CANCELLED, STATUS_DRAFT, STATUS_AWAITING_INFORMATION, STATUS_PENDING_APPROVAL, STATUS_BLOCKED}:
        raise OrchestrationError(f"Cannot reopen a work order in status '{cur}'.", 409)

    now = utc_now()
    wo.status = STATUS_REOPENED
    wo.verified_at = None
    wo.notes = _append_note(wo.notes, f"Reopened: {clean_reason}")
    wo.updated_at = now
    if wo.issue_id:
        iss = db.get(GrievanceIssue, wo.issue_id)
        if iss is not None:
            iss.status = STATUS_REOPENED
            iss.updated_at = now

    downstream_deps = (
        db.query(WorkOrderDependency)
        .filter(WorkOrderDependency.grievance_id == ticket.ticket_id, WorkOrderDependency.predecessor_id == wo.work_order_id)
        .all()
    )
    downstream_ids = [d.successor_id for d in downstream_deps]

    ticket.reopen_count = int(ticket.reopen_count or 0) + 1
    ticket.orchestration_status = STATUS_REOPENED
    if ticket.status in {"CLOSED", "CLOSED_AUTO", "RESOLVED", "RESOLVED_PENDING_CITIZEN"}:
        ticket.status = STATUS_REOPENED
    ticket.last_actor = _audit_actor_type(actor_role)
    ticket.updated_at = now

    _append_timeline(
        db,
        ticket=ticket,
        event_type="WORK_ORDER_REOPENED",
        actor=_audit_actor_type(actor_role),
        actor_id=actor_id,
        actor_role=actor_role,
        status_from=cur,
        status_to=STATUS_REOPENED,
        reasoning=clean_reason,
        details={
            "work_order_id": wo.work_order_id,
            "downstream_work_order_ids": downstream_ids,
            "note": (
                "Only this work order was reopened; unrelated verified tasks remain VERIFIED."
                + (f" Downstream dependents to review: {', '.join(downstream_ids)}." if downstream_ids else "")
            ),
        },
    )
    log_human_audit(
        db,
        actor=_audit_actor_type(actor_role),  # type: ignore[arg-type]
        actor_id=actor_id,
        action="WORK_ORDER_REOPENED",
        reasoning=f"Reopened {wo.work_order_id}: {clean_reason}",
        ticket_id=ticket.ticket_id,
        incident_id=ticket.incident_id,
        output_ref=f"work_orders/{wo.work_order_id}",
        trace_id=ticket.trace_id,
        commit=False,
    )
    db.commit()
    if cur in {STATUS_PENDING_VERIFICATION, STATUS_VERIFIED}:
        try:
            from app.services.accountability import apply_reopen_penalty

            apply_reopen_penalty(
                db,
                ticket=ticket,
                work_order=wo,
                reopen_number=int(ticket.reopen_count or 1),
                actor_id=actor_id,
                reason=clean_reason,
            )
        except Exception as exc:
            logger.warning("Failed to apply reopen penalty for %s / %s: %s", ticket.ticket_id, wo.work_order_id, type(exc).__name__)
    return get_orchestration_bundle(db, ticket, actor_role=actor_role, actor_dept_id=actor_dept)


def close_parent_grievance(
    db: Session,
    ticket: Ticket,
    *,
    actor: User,
    resolution_text: str = "",
    note: str = "",
    waive_work_order_ids: list[str] | None = None,
    waive_reason: str | None = None,
) -> dict[str, Any]:
    """Close parent grievance only when every mandatory non-cancelled WO is VERIFIED (or explicitly waived)."""
    actor_id, actor_role, actor_dept = _actor_info(actor)
    if actor_role not in _SUPERVISOR_ROLES:
        raise OrchestrationError("Only supervisors or admins can close an orchestrated grievance.", 403)

    wos = db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket.ticket_id).all()
    wo_by_id = {w.work_order_id: w for w in wos}
    now = utc_now()

    from app.services.tasks import has_incomplete_tasks
    from app.services.field_verification import blocks_resolution

    blocked_ev = blocks_resolution(ticket)
    if blocked_ev:
        raise OrchestrationError(blocked_ev, 409)

    waived_ids: list[str] = []
    if waive_work_order_ids:
        clean_waive, _ = redact_text((waive_reason or note or "").strip())
        if len(clean_waive) < 5:
            raise OrchestrationError("Waiving work orders during closure requires waive_reason (>= 5 chars).", 422)
        for wid in waive_work_order_ids:
            target_wo = wo_by_id.get(str(wid).strip())
            if target_wo is None:
                raise OrchestrationError(f"Work order '{wid}' does not belong to grievance '{ticket.ticket_id}'.", 404)
            if _norm_status(target_wo) == STATUS_VERIFIED:
                raise OrchestrationError(f"Cannot waive already-VERIFIED work order '{target_wo.work_order_id}'.", 409)
            target_wo.status = STATUS_CANCELLED
            target_wo.waived_reason = clean_waive[:500]
            target_wo.notes = _append_note(target_wo.notes, f"Waived at closure: {clean_waive}")
            target_wo.updated_at = now
            waived_ids.append(target_wo.work_order_id)
        db.flush()

    mandatory_active = [w for w in wos if _is_mandatory(w) and _norm_status(w) != STATUS_CANCELLED]
    blocking = [w for w in mandatory_active if _norm_status(w) != STATUS_VERIFIED]
    if blocking:
        blocking_details = [
            {
                "work_order_id": w.work_order_id,
                "department_id": w.department_id,
                "department": w.department,
                "status": _norm_status(w),
                "routing_approved": _is_routing_approved(w),
            }
            for w in blocking
        ]
        labels = ", ".join(f"{b['work_order_id']} ({b['department']}: {b['status']})" for b in blocking_details)
        raise OrchestrationError(
            f"Cannot close grievance '{ticket.ticket_id}'; unverified mandatory work orders remain: {labels}.",
            409,
            details={"blocking_work_orders": blocking_details},
        )

    work_order_bridge.sync(db, ticket.ticket_id)  # waivers above must reach the tasks first
    if has_incomplete_tasks(ticket.ticket_id):
        raise OrchestrationError(
            f"Cannot close grievance '{ticket.ticket_id}'; incomplete coordinated departmental tasks remain.",
            409,
        )

    clean_res, _ = redact_text((resolution_text or note or "").strip())
    work_order_bridge.approve_on_close(db, ticket, actor=actor, note=clean_res or "All departmental work verified.")
    prev_status = ticket.orchestration_status
    ticket.status = "CLOSED"
    ticket.orchestration_status = "CLOSED"
    ticket.closed_at = now
    ticket.resolved_at = ticket.resolved_at or now
    if clean_res:
        ticket.resolution_text = clean_res[:2000]
    ticket.last_actor = "HUMAN"
    ticket.updated_at = now

    for iss in db.query(GrievanceIssue).filter(GrievanceIssue.grievance_id == ticket.ticket_id).all():
        if iss.status != STATUS_CANCELLED:
            iss.status = STATUS_VERIFIED
            iss.updated_at = now

    _append_timeline(
        db,
        ticket=ticket,
        event_type="GRIEVANCE_CLOSED",
        actor=_audit_actor_type(actor_role),
        actor_id=actor_id,
        actor_role=actor_role,
        status_from=prev_status,
        status_to="CLOSED",
        reasoning=clean_res or f"Closed grievance {ticket.ticket_id} with all mandatory tasks verified.",
        details={"waived_work_order_ids": waived_ids},
    )
    log_human_audit(
        db,
        actor=_audit_actor_type(actor_role),  # type: ignore[arg-type]
        actor_id=actor_id,
        action="ORCHESTRATION_GRIEVANCE_CLOSED",
        reasoning=clean_res or f"Closed grievance {ticket.ticket_id} (waived={waived_ids}).",
        ticket_id=ticket.ticket_id,
        incident_id=ticket.incident_id,
        output_ref=f"tickets/{ticket.ticket_id}",
        trace_id=ticket.trace_id,
        commit=False,
    )
    db.commit()
    return get_orchestration_bundle(db, ticket, actor_role=actor_role, actor_dept_id=actor_dept)


# ---------------------------------------------------------------------------
# SLA & Escalation Calculation
# ---------------------------------------------------------------------------


def compute_wo_sla(
    wo: WorkOrder,
    ticket: Ticket,
    policy: dict[str, Any],
    *,
    now: datetime | None = None,
    pred_map: dict[str, list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Compute SLA timing and escalation level without pausing for blocked WOs unless policy enables it."""
    now_dt = coerce_utc_datetime(now) or utc_now()
    created_dt = coerce_utc_datetime(ticket.created_at) or coerce_utc_datetime(wo.created_at) or now_dt
    sla_hours = int(wo.sla_hours) if wo.sla_hours is not None else max(1, int(ticket.sla_days or 5)) * 24
    due_dt = coerce_utc_datetime(wo.due_at) or (created_dt + timedelta(hours=max(1, sla_hours)))

    norm = _norm_status(wo)
    is_blocked = norm == STATUS_BLOCKED
    blocked_by = list((pred_map or {}).get(wo.work_order_id, []))
    pause_when_blocked = policy.get("pause_sla_when_blocked") is True
    sla_paused = bool(pause_when_blocked and is_blocked)

    if norm in {STATUS_VERIFIED, STATUS_CANCELLED}:
        ref_end = coerce_utc_datetime(wo.verified_at) or coerce_utc_datetime(wo.completed_at) or now_dt
    else:
        ref_end = now_dt

    elapsed_hours = max(0.0, (ref_end - created_dt).total_seconds() / 3600.0)
    remaining_hours = (due_dt - ref_end).total_seconds() / 3600.0
    pct_elapsed = (elapsed_hours / max(1.0, float(sla_hours))) * 100.0

    thresholds = sorted(float(x) for x in (policy.get("escalation_thresholds") or [75, 90, 100]))
    l1_thr = thresholds[0] if len(thresholds) >= 1 else 75.0
    l2_thr = thresholds[1] if len(thresholds) >= 2 else 90.0
    breach_thr = thresholds[2] if len(thresholds) >= 3 else 100.0

    if norm in {STATUS_VERIFIED, STATUS_CANCELLED} or sla_paused:
        escalation_level = "NONE"
    elif pct_elapsed >= breach_thr or remaining_hours <= 0:
        escalation_level = "BREACHED"
    elif pct_elapsed >= l2_thr:
        escalation_level = "L2_90"
    elif pct_elapsed >= l1_thr:
        escalation_level = "L1_75"
    else:
        escalation_level = "NONE"

    return {
        "sla_hours": sla_hours,
        "elapsed_hours": round(elapsed_hours, 2),
        "remaining_hours": round(remaining_hours, 2),
        "pct_elapsed": round(pct_elapsed, 2),
        "due_at": due_dt.isoformat(),
        "escalation_level": escalation_level,
        "is_blocked": is_blocked,
        "blocked_by": blocked_by,
        "sla_paused": sla_paused,
    }


# ---------------------------------------------------------------------------
# Live Policy Preview & Versioned Apply
# ---------------------------------------------------------------------------


def _flatten_snapshot_values(data: Any) -> list[str]:
    values: list[str] = []
    if isinstance(data, str):
        if data.strip():
            values.append(data.strip())
    elif isinstance(data, dict):
        for k, v in data.items():
            if str(k) in {"collected_fields", "location_details"}:
                continue
            values.extend(_flatten_snapshot_values(v))
    elif isinstance(data, list):
        for item in data:
            values.extend(_flatten_snapshot_values(item))
    return values


def _collect_existing_ticket_fields(ticket: Ticket, wo: WorkOrder) -> tuple[dict[str, Any], str]:
    snap = ticket.analysis_snapshot_json if isinstance(ticket.analysis_snapshot_json, dict) else {}
    collected: dict[str, Any] = {}
    if isinstance(snap.get("collected_fields"), dict):
        for k, v in snap["collected_fields"].items():
            if v is not None and v != "":
                collected[str(k)] = v
    loc_details = snap.get("location_details") if isinstance(snap.get("location_details"), dict) else {}
    if loc_details.get("district") and not collected.get("district"):
        collected["district"] = loc_details["district"]
    if loc_details.get("area") and not collected.get("area"):
        collected["area"] = loc_details["area"]
    if loc_details.get("landmark") and not collected.get("nearest_landmark"):
        collected["nearest_landmark"] = loc_details["landmark"]
    if ticket.broad_location_taluka and not collected.get("district"):
        collected["district"] = ticket.broad_location_taluka
    if ticket.broad_location_locality and not collected.get("area"):
        collected["area"] = ticket.broad_location_locality
    if ticket.location and not collected.get("location"):
        collected["location"] = ticket.location

    text_parts = [
        ticket.description_scrubbed or ticket.description or "",
        (wo.source_context if wo is not None else "") or "",
        *_flatten_snapshot_values(snap),
    ]
    return collected, " ".join(p for p in text_parts if p).strip()


def _version_number(version: Any) -> int | None:
    match = re.fullmatch(r"[Vv](\d+)(?:[-.][A-Za-z0-9-]+)?", str(version or "").strip())
    return int(match.group(1)) if match else None


def _version_check(
    new_policy: dict[str, Any], latest: PolicyConfig | None, current: dict[str, Any]
) -> tuple[str | None, bool]:
    """Return ``(ordering error, already applied)``. Versions advance one at a time."""
    active = str(current.get("policy_version") or "V1")
    proposed = str(new_policy.get("policy_version") or "").strip()
    old, new = _version_number(active), _version_number(proposed)
    stored = (latest.config_json or {}).get("orchestration") if latest is not None else None
    if proposed == active and (new_policy == stored or new_policy == current):
        return None, True
    if old is None or new is None or new == old + 1:
        return None, False
    if new == old:
        return (f"{active} is already active with different content. Use V{old + 1} for changes.", False)
    if new < old:
        return (f"{proposed} is older than the active {active}. Apply V{old + 1}, or use rollback.", False)
    return (f"Apply V{old + 1} before {proposed}.", False)


def _plan_policy_changes(db: Session, new_policy: dict[str, Any]) -> dict[str, Any]:
    errors = validate_orchestration_policy(db, new_policy)
    latest_cfg = db.query(PolicyConfig).order_by(desc(PolicyConfig.version)).first()
    cur_policy = get_active_orchestration_policy(db)
    cur_cfg_ver = latest_cfg.version if latest_cfg else 0
    next_cfg_ver = cur_cfg_ver + 1

    conflict, already_applied = (None, False) if errors else _version_check(new_policy, latest_cfg, cur_policy)
    if conflict:
        errors = [conflict]

    if errors or already_applied:
        return {
            "valid": not errors,
            "conflict": bool(conflict),
            "already_applied": already_applied,
            "errors": errors,
            "current_version": cur_policy.get("policy_version", "V1"),
            "next_version": str(new_policy.get("policy_version") or f"V{next_cfg_ver}"),
            "current_config_version": cur_cfg_ver,
            "next_config_version": next_cfg_ver,
            "affected_grievances": 0,
            "affected_work_orders": 0,
            "unchanged_work_orders": 0,
            "changes": [],
            "_ops": [],
            "_dep_ops": [],
        }

    next_policy_version = str(new_policy.get("policy_version") or f"V{next_cfg_ver}").strip()
    open_tickets = [
        t for t in db.query(Ticket).all()
        if str(t.status or "").upper() != "CLOSED" and str(t.orchestration_status or "").upper() != "CLOSED"
    ]

    changes: list[dict[str, Any]] = []
    ops: list[dict[str, Any]] = []
    dep_ops: list[dict[str, Any]] = []
    affected_ticket_ids: set[str] = set()
    unchanged_count = 0

    ticket_ops: list[dict[str, Any]] = []
    task_ops: list[dict[str, Any]] = []

    for ticket in open_tickets:
        wos = db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket.ticket_id).all()
        _plan_task_changes(db, new_policy, ticket, task_ops, changes, affected_ticket_ids)
        if not wos:
            _plan_ticket_change(db, new_policy, ticket, ticket_ops, changes, affected_ticket_ids)
            continue
        issues = db.query(GrievanceIssue).filter(GrievanceIssue.grievance_id == ticket.ticket_id).all()
        issues_by_id = {i.issue_id: i for i in issues}
        existing_deps = db.query(WorkOrderDependency).filter(WorkOrderDependency.grievance_id == ticket.ticket_id).all()
        orig_created = coerce_utc_datetime(ticket.created_at) or utc_now()

        cat_to_wo: dict[str, WorkOrder] = {}
        for wo in wos:
            iss = issues_by_id.get(wo.issue_id or "")
            if iss is not None:
                cat_to_wo.setdefault(iss.category.upper(), wo)

            cur_status = _norm_status(wo)
            if cur_status in {STATUS_VERIFIED, STATUS_CANCELLED}:
                unchanged_count += 1
                continue

            cat_code = iss.category if iss else None
            cat_id = iss.category_id if iss else ticket.category_id
            rule = _find_rule_for_issue(
                new_policy,
                category=cat_code,
                category_id=cat_id,
                department_id=wo.department_id,
            )
            if rule is None:
                unchanged_count += 1
                continue

            target_dept = _resolve_department(db, rule.get("department_id") or rule.get("department"))
            if target_dept is None:
                unchanged_count += 1
                continue

            new_sla_hours = int(rule["sla_hours"])
            new_due_at = orig_created + timedelta(hours=new_sla_hours)
            cur_due_at = coerce_utc_datetime(wo.due_at)
            cur_sla_hours = int(wo.sla_hours) if wo.sla_hours is not None else None

            wo_is_sensitive = bool(
                iss.is_sensitive if iss is not None else (ticket.sensitive or ticket.restricted or ticket.identity_hiding)
            )
            dept_changed = target_dept.department_id != wo.department_id and not wo_is_sensitive
            sla_changed = (
                cur_sla_hours != new_sla_hours
                or cur_due_at is None
                or abs((cur_due_at - new_due_at).total_seconds()) >= 1.0
            )

            req_fields = [str(f).strip() for f in (rule.get("required_fields") or []) if str(f).strip()]
            missing_fields: list[str] = []
            if req_fields or (new_policy.get("field_definitions") or []):
                collected, combined_text = _collect_existing_ticket_fields(ticket, wo)
                missing_fields = _missing_fields_for_wo(
                    issue_category=cat_code or "",
                    issue_category_id=cat_id or "",
                    department_id=target_dept.department_id,
                    required_fields=req_fields,
                    collected_fields=collected,
                    context_text=combined_text,
                    field_definitions=new_policy.get("field_definitions") or [],
                )

            new_status = wo.status
            status_changed = False
            if missing_fields and _is_routing_approved(wo) and cur_status in {STATUS_READY, STATUS_ASSIGNED}:
                new_status = STATUS_AWAITING_INFORMATION
                status_changed = True
            elif (
                not missing_fields and cur_status == STATUS_AWAITING_INFORMATION
                and "requires missing field(s)" in str(wo.notes or "")
            ):
                new_status = STATUS_READY
                status_changed = True

            if not (dept_changed or sla_changed or status_changed):
                unchanged_count += 1
                continue

            diff: dict[str, Any] = {
                "ticket_id": ticket.ticket_id,
                "work_order_id": wo.work_order_id,
                "category": cat_code,
            }
            if dept_changed:
                diff["department"] = {"from": wo.department, "to": target_dept.department_name}
                diff["department_id"] = {"from": wo.department_id, "to": target_dept.department_id}
            if sla_changed:
                diff["sla_hours"] = {"from": cur_sla_hours, "to": new_sla_hours}
                diff["due_at"] = {"from": _iso(cur_due_at), "to": new_due_at.isoformat()}
            if status_changed:
                diff["status"] = {"from": cur_status, "to": new_status}
                diff["missing_required_fields"] = missing_fields
            changes.append(diff)
            affected_ticket_ids.add(ticket.ticket_id)
            ops.append({
                "ticket_id": ticket.ticket_id,
                "work_order_id": wo.work_order_id,
                "department_id": target_dept.department_id if dept_changed else None,
                "department_name": target_dept.department_name if dept_changed else None,
                "sla_hours": new_sla_hours if sla_changed else None,
                "due_at": new_due_at if sla_changed else None,
                "new_status": new_status if status_changed else None,
                "missing_fields": missing_fields if status_changed else [],
                "policy_version": next_policy_version,
            })

        # Evaluate new dependency rules against this ticket's existing WOs safely
        existing_pairs = {(d.predecessor_id, d.successor_id) for d in existing_deps}
        candidate_new_deps: list[tuple[str, str, str, str, bool]] = []
        for dep_rule in new_policy.get("dependency_rules") or []:
            if not isinstance(dep_rule, dict):
                continue
            src_cat, tgt_cat = _dep_endpoints(dep_rule)
            pred_wo = cat_to_wo.get(src_cat)
            succ_wo = cat_to_wo.get(tgt_cat)
            if pred_wo is None or succ_wo is None or pred_wo.work_order_id == succ_wo.work_order_id:
                continue
            pair = (pred_wo.work_order_id, succ_wo.work_order_id)
            if pair not in existing_pairs:
                existing_pairs.add(pair)
                candidate_new_deps.append((
                    pair[0],
                    pair[1],
                    str(dep_rule.get("dependency_type") or "SEQUENTIAL").upper(),
                    str(dep_rule.get("release_condition") or "VERIFIED").upper(),
                    bool(dep_rule.get("is_mandatory", True)),
                ))
        if candidate_new_deps:
            all_nodes = [w.work_order_id for w in wos]
            all_edges = [(d.predecessor_id, d.successor_id) for d in existing_deps] + [
                (s[0], s[1]) for s in candidate_new_deps
            ]
            try:
                validate_dag(all_nodes, all_edges)
                affected_ticket_ids.add(ticket.ticket_id)
                for pred_id, succ_id, dtype, rcond, mandatory in candidate_new_deps:
                    dep_ops.append({
                        "ticket_id": ticket.ticket_id,
                        "predecessor_id": pred_id,
                        "successor_id": succ_id,
                        "dependency_type": dtype,
                        "release_condition": rcond,
                        "is_mandatory": mandatory,
                    })
                    changes.append({
                        "ticket_id": ticket.ticket_id,
                        "dependency_added": {
                            "predecessor_id": pred_id,
                            "successor_id": succ_id,
                            "dependency_type": dtype,
                            "release_condition": rcond,
                        },
                    })
            except OrchestrationError as exc:
                errors.append(f"Ticket {ticket.ticket_id}: {exc.message}")

    if errors:
        return {
            "valid": False,
            "errors": errors,
            "current_version": cur_policy.get("policy_version", "V1"),
            "next_version": next_policy_version,
            "current_config_version": cur_cfg_ver,
            "next_config_version": next_cfg_ver,
            "affected_grievances": 0,
            "affected_work_orders": 0,
            "unchanged_work_orders": unchanged_count,
            "changes": [],
            "_ops": [],
            "_dep_ops": [],
        }

    return {
        "valid": True,
        "errors": [],
        "current_version": cur_policy.get("policy_version", "V1"),
        "next_version": next_policy_version,
        "current_config_version": cur_cfg_ver,
        "next_config_version": next_cfg_ver,
        "affected_grievances": len(affected_ticket_ids),
        "affected_work_orders": len(ops),
        "unchanged_work_orders": unchanged_count,
        "changes": changes,
        "_ticket_ops": ticket_ops,
        "_task_ops": task_ops,
        "_ops": ops,
        "_dep_ops": dep_ops,
    }


def _apply_task_changes(db: Session, ops: list[dict[str, Any]], version: str, actor: User) -> None:
    by_ticket: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for op in ops:
        by_ticket[op["ticket_id"]].append(op)
    for ticket_id, items in by_ticket.items():
        ticket = db.get(Ticket, ticket_id)

        def change(doc: dict[str, Any], events: list[dict], items: list[dict[str, Any]] = items) -> None:
            for op in items:
                task = task_engine.find_task(doc, op["task_id"])
                previous = {k: task[k] for k in ("department_id", "department", "owner_user_id", "owner_label", "deadline")}
                if op["department_id"]:
                    dept = db.get(Department, op["department_id"])
                    owner = task_engine._owner_for(db, dept.department_id)
                    task.update(department_id=dept.department_id, department=dept.department_name,
                                owner_user_id=owner.user_id if owner else None,
                                owner_label=owner.full_name if owner else f"{dept.department_name} - Duty Officer",
                                trail=[*task["trail"], dept.department_id])
                if op["due_at"]:
                    task.update(deadline=op["due_at"].isoformat(), sla_days=None)
                task["updated_at"] = utc_now().isoformat()
                task_engine._event(events, "TASK_ASSIGNED" if op["department_id"] else "TASK_UPDATED", actor,
                                   f"{task['title']}: changed by policy {version}.", task, previous=previous)

        task_engine._mutate(db, ticket, change, actor=actor)


def orchestration_policy_history(db: Session) -> dict[str, Any]:
    """Applied policy versions (newest first) and recently rejected updates."""
    applied = []
    for cfg in db.query(PolicyConfig).order_by(desc(PolicyConfig.version)).all():
        extra = cfg.config_json if isinstance(cfg.config_json, dict) else {}
        meta = extra.get("orchestration_meta") or {}
        orch = extra.get("orchestration")
        if not isinstance(orch, dict) or meta.get("config_version", cfg.version) != cfg.version:
            continue
        applied.append({
            "config_version": cfg.version,
            "policy_version": orch.get("policy_version"),
            "activated_at": _iso(coerce_utc_datetime(cfg.created_at)),
            "author": cfg.updated_by,
            **{k: meta.get(k) for k in ("note", "rollback_of", "affected_grievances", "affected_work_orders")},
        })
    rejected = [
        {"policy_version": d["policy_version"], "errors": d["errors"], "author": d["actor_id"], "at": _iso(coerce_utc_datetime(d["at"]))}
        for d in get_mongo_database()["policy_update_rejections"].find({}).sort("at", -1).limit(20)
    ]
    return {"applied": applied, "rejected": rejected}


def rollback_orchestration_policy(db: Session, *, actor: User, note: str = "") -> dict[str, Any]:
    """Restore the content of the previously active policy as a new, higher version."""
    history = orchestration_policy_history(db)["applied"]
    if not history:
        raise OrchestrationError("There is no applied policy to roll back.", 409)
    active = get_active_orchestration_policy(db)
    previous_cfg = db.get(PolicyConfig, history[1]["config_version"]) if len(history) > 1 else None
    restored = _merged_policy(db, previous_cfg)
    from_version = str(restored["policy_version"])
    restored["policy_version"] = f"V{(_version_number(active['policy_version']) or 1) + 1}"
    return apply_orchestration_policy(
        db, restored, actor=actor, note=note or f"Rollback to {from_version}", rollback_of=from_version
    )


def _rule_target(
    db: Session, new_policy: dict[str, Any], category_id: str | None, department_id: str | None
) -> tuple[Department, int] | None:
    """Department and SLA hours the *uploaded* rules name for this kind of work, if they name it."""
    row = db.get(CategoryMaster, category_id or "")
    rule = _find_rule_for_issue(
        new_policy,
        category=_canonical_code_for_category_row(row) if row else None,
        category_id=category_id,
        department_id=department_id,
    )
    if rule is None:
        return None
    dept = _resolve_department(db, rule.get("department_id") or rule.get("department"))
    return (dept, int(rule["sla_hours"])) if dept else None


def _due(created: datetime, hours: int, current: datetime | None) -> datetime | None:
    """New deadline from the original submission, or None when nothing changes."""
    due = created + timedelta(hours=hours)
    return None if current and abs((current - due).total_seconds()) < 1 else due


def _plan_ticket_change(db, new_policy, ticket, ops, changes, affected) -> None:
    """Open grievances that have no work orders."""
    if str(ticket.status or "").upper() in {"RESOLVED", "RESOLVED_PENDING_CITIZEN", "CLOSED_AUTO", "COMPLETED"}:
        return
    target = _rule_target(db, new_policy, ticket.category_id, ticket.department_id)
    if target is None:
        return
    dept, hours = target
    created = coerce_utc_datetime(ticket.created_at) or utc_now()
    due = _due(created, hours, coerce_utc_datetime(ticket.sla_deadline))
    # a restricted grievance stays with the cell that holds it
    move = dept.department_id != ticket.department_id and not (ticket.sensitive or ticket.restricted or ticket.identity_hiding)
    if not (due or move):
        return
    diff: dict[str, Any] = {"ticket_id": ticket.ticket_id}
    if move:
        diff["department_id"] = {"from": ticket.department_id, "to": dept.department_id}
    if due:
        diff["due_at"] = {"from": _iso(coerce_utc_datetime(ticket.sla_deadline)), "to": due.isoformat()}
    changes.append(diff)
    affected.add(ticket.ticket_id)
    ops.append({"ticket_id": ticket.ticket_id, "department_id": dept.department_id if move else None,
                "due_at": due, "hours": hours, "diff": diff})


def _plan_task_changes(db, new_policy, ticket, ops, changes, affected) -> None:
    """Departmental tasks that are not mirrored from a work order (those follow their work order)."""
    for task in (task_engine.load(ticket.ticket_id) or {}).get("tasks", []):
        if task.get("work_order_id") or task["status"] in {task_engine.COMPLETED, task_engine.CANCELLED}:
            continue
        target = _rule_target(db, new_policy, task.get("category_id"), task["department_id"])
        if target is None:
            continue
        dept, hours = target
        created = datetime.fromisoformat(task["created_at"])
        due = _due(created, hours, datetime.fromisoformat(task["deadline"]))
        move = dept.department_id != task["department_id"] and not (ticket.sensitive or ticket.restricted or ticket.identity_hiding)
        if not (due or move):
            continue
        diff: dict[str, Any] = {"ticket_id": ticket.ticket_id, "task_id": task["task_id"]}
        if move:
            diff["department_id"] = {"from": task["department_id"], "to": dept.department_id}
        if due:
            diff["due_at"] = {"from": task["deadline"], "to": due.isoformat()}
        changes.append(diff)
        affected.add(ticket.ticket_id)
        ops.append({"ticket_id": ticket.ticket_id, "task_id": task["task_id"],
                    "department_id": dept.department_id if move else None, "due_at": due})


def preview_policy_impact(db: Session, new_policy: dict[str, Any]) -> dict[str, Any]:
    """Validate and dry-run impact of a new orchestration policy without mutating the DB."""
    plan = _plan_policy_changes(db, new_policy)
    return {k: v for k, v in plan.items() if not k.startswith("_")}


def apply_orchestration_policy(
    db: Session,
    new_policy: dict[str, Any],
    *,
    actor: User,
    note: str = "",
    rollback_of: str | None = None,
) -> dict[str, Any]:
    """Validate, version, and selectively migrate only affected open work orders under a new policy."""
    actor_id, actor_role, _ = _actor_info(actor)
    if actor_role != "admin":
        raise OrchestrationError("Only admins can apply orchestration policy updates.", 403)

    plan = _plan_policy_changes(db, new_policy)
    if not plan["valid"]:
        # Written outside the request session so that the rejection survives its rollback.
        get_mongo_database()["policy_update_rejections"].insert_one({
            "policy_version": str(new_policy.get("policy_version") or "")[:40],
            "errors": plan["errors"][:20],
            "actor_id": actor_id,
            "at": utc_now(),
        })
        raise OrchestrationError(
            "; ".join(plan["errors"]) or "Invalid orchestration policy.",
            409 if plan.get("conflict") else 422,
            details={"errors": plan["errors"]},
        )
    if plan.get("already_applied"):
        return {**{k: v for k, v in plan.items() if not k.startswith("_")}, "duplicate_work_orders_created": 0}

    latest_cfg = db.query(PolicyConfig).order_by(desc(PolicyConfig.version)).first()
    next_cfg_ver = (latest_cfg.version if latest_cfg else 0) + 1
    stored_orch = copy.deepcopy(new_policy)
    stored_orch["policy_version"] = plan["next_version"]

    base_extra = copy.deepcopy(latest_cfg.config_json) if (latest_cfg and isinstance(latest_cfg.config_json, dict)) else {}
    base_extra["orchestration"] = stored_orch
    base_extra["orchestration_meta"] = {
        "config_version": next_cfg_ver,
        "note": note[:1000],
        "rollback_of": rollback_of,
        "affected_grievances": plan["affected_grievances"],
        "affected_work_orders": plan["affected_work_orders"],
    }

    new_cfg = PolicyConfig(
        version=next_cfg_ver,
        auto_resolve_confidence_min=latest_cfg.auto_resolve_confidence_min if latest_cfg else 0.85,
        human_review_confidence_below=latest_cfg.human_review_confidence_below if latest_cfg else 0.60,
        rag_min_top_similarity=latest_cfg.rag_min_top_similarity if latest_cfg else 0.78,
        rag_min_supporting_cases=latest_cfg.rag_min_supporting_cases if latest_cfg else 2,
        rag_min_resolution_rate=latest_cfg.rag_min_resolution_rate if latest_cfg else 0.70,
        max_urgency_for_auto_resolve=latest_cfg.max_urgency_for_auto_resolve if latest_cfg else "MEDIUM",
        auto_resolve_enabled=latest_cfg.auto_resolve_enabled if latest_cfg else True,
        reopen_sla_days=latest_cfg.reopen_sla_days if latest_cfg else 2,
        config_json=base_extra,
        updated_by=actor_id,
        created_at=utc_now(),
    )
    db.add(new_cfg)
    db.flush()

    now = utc_now()
    affected_tids: set[str] = set()
    for op in plan["_ops"]:
        wo = db.get(WorkOrder, op["work_order_id"])
        if wo is None:
            continue
        if op["department_id"] is not None:
            if wo.department_id != op["department_id"]:
                wo.assignee_id = None
            wo.department_id = op["department_id"]
            wo.department = op["department_name"]
        if op["sla_hours"] is not None:
            wo.sla_hours = int(op["sla_hours"])
            wo.due_at = op["due_at"]
        if op["new_status"] is not None:
            wo.status = op["new_status"]
            missing_txt = ", ".join(op["missing_fields"])
            wo.notes = _append_note(
                wo.notes,
                f"Policy {plan['next_version']} requires missing field(s): {missing_txt}" if missing_txt
                else f"Policy {plan['next_version']} no longer requires more information",
            )
        wo.policy_version = op["policy_version"]
        wo.updated_at = now
        affected_tids.add(op["ticket_id"])

    for dep_op in plan["_dep_ops"]:
        _get_or_create_dependency(
            db,
            grievance_id=dep_op["ticket_id"],
            predecessor_id=dep_op["predecessor_id"],
            successor_id=dep_op["successor_id"],
            dependency_type=dep_op["dependency_type"],
            release_condition=dep_op["release_condition"],
            is_mandatory=dep_op["is_mandatory"],
        )
        affected_tids.add(dep_op["ticket_id"])

    for op in plan["_ticket_ops"]:
        ticket = db.get(Ticket, op["ticket_id"])
        if ticket is None:
            continue
        previous = f"department {ticket.department_id}, deadline {_iso(coerce_utc_datetime(ticket.sla_deadline))}"
        if op["department_id"]:
            dept = db.get(Department, op["department_id"])
            ticket.department_id, ticket.department = dept.department_id, dept.department_name
        if op["due_at"]:
            ticket.sla_deadline = op["due_at"]
            ticket.sla_days = max(1, -(-op["hours"] // 24))
        ticket.policy_version = plan["next_version"]
        ticket.updated_at = now
        _append_timeline(
            db, ticket=ticket, event_type="POLICY_MIGRATED", actor=_audit_actor_type(actor_role),
            actor_id=actor_id, actor_role=actor_role, status_from=ticket.status, status_to=ticket.status,
            reasoning=f"Policy {plan['next_version']} applied. Previously {previous}.", details=op["diff"],
        )

    db.flush()
    for tid in sorted(affected_tids):
        recalculate_blocked_ready(db, tid)
        t = db.get(Ticket, tid)
        if t is None:
            continue
        wos = db.query(WorkOrder).filter(WorkOrder.ticket_id == tid).all()
        if len({w.department_id for w in wos if w.department_id}) >= 2:
            t.grievance_type = "MULTI_DEPARTMENT"
        elif len(wos) == 1 and str(t.grievance_type or "").upper() != "MULTI_DEPARTMENT":
            only_wo = wos[0]
            if only_wo.department_id:
                t.department_id = only_wo.department_id
                t.department = only_wo.department
            if only_wo.due_at is not None:
                t.sla_deadline = only_wo.due_at
            if only_wo.sla_hours is not None:
                t.sla_days = max(1, -(-int(only_wo.sla_hours) // 24))
        t.policy_version = plan["next_version"]
        _sync_parent_status(t, wos)
        t.updated_at = now
        _append_timeline(
            db,
            ticket=t,
            event_type="POLICY_MIGRATED",
            actor="HUMAN",
            actor_id=actor_id,
            actor_role=actor_role,
            status_to=t.orchestration_status,
            reasoning=note or f"Migrated affected work orders to orchestration policy {plan['next_version']}.",
            details={"policy_version": plan["next_version"], "config_version": next_cfg_ver},
        )

    log_human_audit(
        db,
        actor="HUMAN",
        actor_id=actor_id,
        action="ORCHESTRATION_POLICY_APPLIED",
        reasoning=(
            note
            or f"Applied orchestration policy {plan['next_version']} (PolicyConfig v{next_cfg_ver}); "
               f"updated {plan['affected_work_orders']} WO(s), left {plan['unchanged_work_orders']} unchanged."
        ),
        rule_applied=f"orchestration_policy:{plan['next_version']}",
        output_ref=f"policy_config/v{next_cfg_ver}",
        commit=False,
    )
    db.commit()
    _apply_task_changes(db, plan["_task_ops"], plan["next_version"], actor)

    result = {k: v for k, v in plan.items() if not k.startswith("_")}
    result.update({
        "applied": True,
        "policy_config_version": next_cfg_ver,
        "policy_version": plan["next_version"],
        "duplicate_work_orders_created": 0,
    })
    return result


# ---------------------------------------------------------------------------
# Read-only Simulator & Serialization
# ---------------------------------------------------------------------------


def simulate_orchestration(
    db: Session,
    ticket: Ticket,
    completed_work_order_ids: list[str],
) -> dict[str, Any]:
    """Pure in-memory orchestration DAG simulation (zero database writes)."""
    wos = db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket.ticket_id).all()
    deps = db.query(WorkOrderDependency).filter(WorkOrderDependency.grievance_id == ticket.ticket_id).all()
    wo_by_id = {w.work_order_id: w for w in wos}
    incoming: dict[str, list[WorkOrderDependency]] = defaultdict(list)
    for d in deps:
        incoming[d.successor_id].append(d)

    completed_set = {str(x).strip() for x in (completed_work_order_ids or []) if str(x).strip()}
    sim_status: dict[str, str] = {}
    for w in wos:
        cur = _norm_status(w)
        if w.work_order_id in completed_set and cur != STATUS_CANCELLED:
            sim_status[w.work_order_id] = STATUS_VERIFIED
        else:
            sim_status[w.work_order_id] = cur

    for w in wos:
        cur_sim = sim_status[w.work_order_id]
        if cur_sim in {STATUS_BLOCKED, STATUS_READY} and _is_routing_approved(w):
            blocked = False
            for dep in incoming.get(w.work_order_id, []):
                if not _is_mandatory(dep) or dep.predecessor_id not in sim_status:
                    continue
                if not _dependency_satisfied(sim_status[dep.predecessor_id], dep.release_condition):
                    blocked = True
                    break
            sim_status[w.work_order_id] = STATUS_BLOCKED if blocked else STATUS_READY

    sim_items: list[dict[str, Any]] = []
    tasks: list[dict[str, Any]] = []
    for w in wos:
        ss = sim_status[w.work_order_id]
        sim_items.append({
            "work_order_id": w.work_order_id,
            "status": ss,
            "is_mandatory": _is_mandatory(w),
            "routing_approved": _is_routing_approved(w),
        })
        waiting_for: list[dict[str, Any]] = []
        for dep in incoming.get(w.work_order_id, []):
            if not _is_mandatory(dep):
                continue
            pred = wo_by_id.get(dep.predecessor_id)
            if pred is None:
                continue
            if not _dependency_satisfied(sim_status[pred.work_order_id], dep.release_condition):
                waiting_for.append({
                    "work_order_id": pred.work_order_id,
                    "department_id": pred.department_id,
                    "department": pred.department,
                    "dependency_type": dep.dependency_type,
                    "release_condition": dep.release_condition,
                    "simulated_status": sim_status[pred.work_order_id],
                })
        tasks.append({
            "work_order_id": w.work_order_id,
            "issue_id": w.issue_id,
            "department_id": w.department_id,
            "department": w.department,
            "task_type": w.task_type,
            "current_status": _norm_status(w),
            "simulated_status": ss,
            "is_mandatory": _is_mandatory(w),
            "waiting_for": waiting_for,
        })

    required_sim = [i for i in sim_items if i["is_mandatory"] and i["status"] != STATUS_CANCELLED]
    review_req = any(i["status"] == STATUS_PENDING_APPROVAL or not i["routing_approved"] for i in required_sim)
    return {
        "ticket_id": ticket.ticket_id,
        "simulated_only": True,
        "progress_pct": compute_progress_pct(sim_items),
        "parent_status": compute_parent_status(sim_items, review_required=review_req),
        "execution_model": detect_execution_model(
            [w.work_order_id for w in wos],
            [(d.predecessor_id, d.successor_id) for d in deps],
        ),
        "tasks": tasks,
    }


def _serialize_evidence(ev: WorkOrderEvidence, *, masked: bool = False, hide_internal: bool = False) -> dict[str, Any]:
    redact_actor = masked or hide_internal
    return {
        "evidence_id": ev.evidence_id,
        "work_order_id": ev.work_order_id,
        "grievance_id": ev.grievance_id,
        "evidence_type": ev.evidence_type,
        "file_url": _RESTRICTED_PLACEHOLDER if masked else ev.file_url,
        "notes": _RESTRICTED_PLACEHOLDER if masked else ("" if hide_internal else ev.notes),
        "verification_status": ev.verification_status,
        "uploaded_by": None if redact_actor else ev.uploaded_by,
        "verified_by": None if redact_actor else ev.verified_by,
        "verified_at": _iso(ev.verified_at),
        "created_at": _iso(ev.created_at),
    }


def get_orchestration_bundle(
    db: Session,
    ticket: Ticket,
    actor_role: str = "admin",
    actor_dept_id: str | None = None,
) -> dict[str, Any]:
    """Return full orchestration state for REST API & UI with cross-department sensitive masking."""
    role = str(actor_role or "admin").strip().lower()
    policy = get_active_orchestration_policy(db)
    issues = db.query(GrievanceIssue).filter(GrievanceIssue.grievance_id == ticket.ticket_id).all()
    wos = db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket.ticket_id).all()
    deps = db.query(WorkOrderDependency).filter(WorkOrderDependency.grievance_id == ticket.ticket_id).all()
    evs = db.query(WorkOrderEvidence).filter(WorkOrderEvidence.grievance_id == ticket.ticket_id).all()
    timeline_rows = (
        db.query(TicketTimeline)
        .filter(TicketTimeline.ticket_id == ticket.ticket_id)
        .order_by(desc(TicketTimeline.created_at))
        .limit(100)
        .all()
    )

    issues_by_id = {i.issue_id: i for i in issues}
    wo_by_id = {w.work_order_id: w for w in wos}
    incoming: dict[str, list[WorkOrderDependency]] = defaultdict(list)
    outgoing: dict[str, list[WorkOrderDependency]] = defaultdict(list)
    for d in deps:
        incoming[d.successor_id].append(d)
        outgoing[d.predecessor_id].append(d)

    ev_by_wo: dict[str, list[WorkOrderEvidence]] = defaultdict(list)
    for ev in evs:
        ev_by_wo[ev.work_order_id].append(ev)

    # Which issues belong to the calling department officer (for sensitive masking)
    own_dept_issue_ids = {
        w.issue_id for w in wos if actor_dept_id and w.department_id == actor_dept_id and w.issue_id
    }

    is_ticket_restricted = bool(ticket.sensitive or ticket.restricted or ticket.identity_hiding)
    any_issue_sensitive = any(iss.is_sensitive for iss in issues)

    def _mask_wo(w: WorkOrder) -> bool:
        if role != "department":
            return False
        if actor_dept_id and w.department_id == actor_dept_id:
            return False
        iss = issues_by_id.get(w.issue_id or "")
        return bool(is_ticket_restricted or (iss and iss.is_sensitive))

    def _mask_issue(iss: GrievanceIssue) -> bool:
        if role != "department":
            return False
        if iss.issue_id in own_dept_issue_ids:
            return False
        return bool(is_ticket_restricted or iss.is_sensitive)

    pred_map: dict[str, list[dict[str, Any]]] = {}
    for w in wos:
        waiting: list[dict[str, Any]] = []
        for dep in incoming.get(w.work_order_id, []):
            if not _is_mandatory(dep):
                continue
            pred = wo_by_id.get(dep.predecessor_id)
            if pred is not None and not _dependency_satisfied(_norm_status(pred), dep.release_condition):
                pred_masked = _mask_wo(pred)
                waiting.append({
                    "work_order_id": pred.work_order_id,
                    "department_id": pred.department_id,
                    "department": pred.department,
                    "task_type": "RESTRICTED" if pred_masked else pred.task_type,
                    "dependency_type": dep.dependency_type,
                    "release_condition": dep.release_condition,
                    "status": _norm_status(pred),
                })
        pred_map[w.work_order_id] = waiting

    serialized_issues: list[dict[str, Any]] = []
    for iss in issues:
        masked = _mask_issue(iss)
        serialized_issues.append({
            "issue_id": iss.issue_id,
            "issue_code": iss.issue_code,
            "grievance_id": iss.grievance_id,
            "issue_key": _RESTRICTED_PLACEHOLDER if masked else iss.issue_key,
            "category_id": _RESTRICTED_PLACEHOLDER if masked else iss.category_id,
            "category": _RESTRICTED_PLACEHOLDER if masked else iss.category,
            "description": _RESTRICTED_PLACEHOLDER if masked else iss.description,
            "source_text": _RESTRICTED_PLACEHOLDER if masked else iss.source_text,
            "status": iss.status,
            "is_sensitive": bool(iss.is_sensitive),
            "created_at": _iso(iss.created_at),
            "updated_at": _iso(iss.updated_at),
        })

    serialized_wos: list[dict[str, Any]] = []
    serialized_evs: list[dict[str, Any]] = []
    counts = {
        "total_work_orders": len(wos),
        "mandatory_work_orders": 0,
        "verified_work_orders": 0,
        "blocked_work_orders": 0,
        "ready_work_orders": 0,
        "in_progress_work_orders": 0,
        "pending_approval_work_orders": 0,
        "awaiting_info_work_orders": 0,
        "reopened_work_orders": 0,
        "cancelled_work_orders": 0,
    }
    for w in wos:
        norm = _norm_status(w)
        if _is_mandatory(w) and norm != STATUS_CANCELLED:
            counts["mandatory_work_orders"] += 1
        if norm == STATUS_VERIFIED:
            counts["verified_work_orders"] += 1
        elif norm == STATUS_BLOCKED:
            counts["blocked_work_orders"] += 1
        elif norm == STATUS_READY:
            counts["ready_work_orders"] += 1
        elif norm == STATUS_IN_PROGRESS:
            counts["in_progress_work_orders"] += 1
        elif norm == STATUS_PENDING_APPROVAL:
            counts["pending_approval_work_orders"] += 1
        elif norm == STATUS_AWAITING_INFORMATION:
            counts["awaiting_info_work_orders"] += 1
        elif norm == STATUS_REOPENED:
            counts["reopened_work_orders"] += 1
        elif norm == STATUS_CANCELLED:
            counts["cancelled_work_orders"] += 1

        masked = _mask_wo(w)
        iss = issues_by_id.get(w.issue_id or "")
        wo_evs = [_serialize_evidence(e, masked=masked, hide_internal=(role == "citizen")) for e in ev_by_wo.get(w.work_order_id, [])]
        serialized_evs.extend(wo_evs)
        serialized_wos.append({
            "work_order_id": w.work_order_id,
            "ticket_id": w.ticket_id,
            "issue_id": w.issue_id,
            "issue_code": iss.issue_code if iss else None,
            "category": _RESTRICTED_PLACEHOLDER if masked else (iss.category if iss else None),
            "category_id": _RESTRICTED_PLACEHOLDER if masked else (iss.category_id if iss else None),
            "department_id": w.department_id,
            "department": w.department,
            "assignee_id": None if (role == "citizen" or masked) else w.assignee_id,
            "task_type": "RESTRICTED" if masked else w.task_type,
            "status": norm,
            "raw_status": w.status,
            "is_mandatory": _is_mandatory(w),
            "routing_approved": _is_routing_approved(w),
            "source_context": _RESTRICTED_PLACEHOLDER if masked else w.source_context,
            "notes": _RESTRICTED_PLACEHOLDER if masked else ("" if role == "citizen" else w.notes),
            "waived_reason": _RESTRICTED_PLACEHOLDER if masked else (None if role == "citizen" else w.waived_reason),
            "before_photo_url": _RESTRICTED_PLACEHOLDER if masked else w.before_photo_url,
            "after_photo_url": _RESTRICTED_PLACEHOLDER if masked else w.after_photo_url,
            "ai_verification": None if masked else (w.ai_verification_json if isinstance(w.ai_verification_json, dict) else None),
            "policy_version": w.policy_version,
            "sla": compute_wo_sla(w, ticket, policy, pred_map=pred_map),
            "waiting_for": pred_map.get(w.work_order_id, []),
            "dependencies_in": [d.predecessor_id for d in incoming.get(w.work_order_id, [])],
            "dependencies_out": [d.successor_id for d in outgoing.get(w.work_order_id, [])],
            "evidence": wo_evs,
            "completed_at": _iso(w.completed_at),
            "verified_at": _iso(w.verified_at),
            "created_at": _iso(w.created_at),
            "updated_at": _iso(w.updated_at),
        })

    serialized_deps = [
        {
            "dependency_id": d.dependency_id,
            "grievance_id": d.grievance_id,
            "predecessor_id": d.predecessor_id,
            "successor_id": d.successor_id,
            "dependency_type": d.dependency_type,
            "is_mandatory": _is_mandatory(d),
            "release_condition": d.release_condition,
            "created_at": _iso(d.created_at),
        }
        for d in deps
    ]

    from app.core.media import collect_ticket_attachments, resolve_attachment_sources

    ticket_atts = collect_ticket_attachments(db, ticket)
    att_sources = resolve_attachment_sources(db, ticket, ticket_atts)
    wo_after_uris = {str(w.after_photo_url).strip() for w in wos if w.after_photo_url}
    serialized_atts: list[dict[str, Any]] = []
    for att in ticket_atts:
        att_wo = wo_by_id.get(att.work_order_id or "")
        if att_wo is not None:
            att_masked = _mask_wo(att_wo)
        elif role == "department":
            att_masked = bool(is_ticket_restricted and not own_dept_issue_ids)
        else:
            att_masked = False
        is_after = bool(
            str(att.file_uri or "").strip() in wo_after_uris
            or (att.work_order_id and att.uploaded_by != ticket.user_id)
        )
        serialized_atts.append({
            "att_id": att.att_id,
            "work_order_id": att.work_order_id,
            "filename": _RESTRICTED_PLACEHOLDER if att_masked else att.filename,
            "content_type": att.content_type,
            "file_uri": _RESTRICTED_PLACEHOLDER if att_masked else att.file_uri,
            "thumbnail_uri": _RESTRICTED_PLACEHOLDER if att_masked else att.thumbnail_uri,
            "source": att_sources.get(att.att_id, "Citizen upload"),
            "role_kind": "after" if is_after else "before",
            "uploaded_by": None if (att_masked or role == "citizen") else att.uploaded_by,
            "vision_note": None if att_masked else (att.vision_note_json if isinstance(att.vision_note_json, dict) else None),
            "created_at": _iso(att.created_at),
        })

    if wos:
        required_wos = [w for w in wos if _is_mandatory(w) and _norm_status(w) != STATUS_CANCELLED]
        if ticket.status == "CLOSED" and not any(_norm_status(w) == STATUS_REOPENED for w in required_wos):
            parent_status = "CLOSED"
        else:
            review_req = any(
                _norm_status(w) == STATUS_PENDING_APPROVAL or not _is_routing_approved(w)
                for w in required_wos
            )
            parent_status = compute_parent_status(wos, review_required=review_req)
    else:
        parent_status = ticket.orchestration_status or "SINGLE"

    return {
        "ticket_id": ticket.ticket_id,
        "grievance_type": ticket.grievance_type or "SINGLE",
        "status": ticket.status,
        "orchestration_status": parent_status,
        "lead_department_id": ticket.lead_department_id or ticket.department_id,
        "policy_version": ticket.policy_version or policy.get("policy_version", "V1"),
        "execution_model": detect_execution_model(
            [w.work_order_id for w in wos],
            [(d.predecessor_id, d.successor_id) for d in deps],
        ),
        "progress_pct": compute_progress_pct(wos),
        "sensitive": bool(ticket.sensitive),
        "restricted": bool(ticket.restricted),
        "reopen_count": int(ticket.reopen_count or 0),
        "created_at": _iso(ticket.created_at),
        "sla_deadline": _iso(ticket.sla_deadline),
        "closed_at": _iso(ticket.closed_at),
        "issues": serialized_issues,
        "work_orders": serialized_wos,
        "dependencies": serialized_deps,
        "evidence": serialized_evs,
        "attachments": serialized_atts,
        "total_evidence_count": len(serialized_evs) + len(serialized_atts),
        "timeline": [
            {
                "event_id": r.event_id,
                "event_type": r.event_type,
                "status_from": r.status_from,
                "status_to": r.status_to,
                "actor": r.actor,
                "actor_id": None if (role == "citizen" or (role == "department" and (is_ticket_restricted or any_issue_sensitive))) else r.actor_id,
                "actor_role": None if role == "citizen" else r.actor_role,
                "model": r.model,
                "confidence": r.confidence,
                "reasoning": (
                    _RESTRICTED_PLACEHOLDER
                    if (role == "department" and (is_ticket_restricted or any_issue_sensitive))
                    else (str(r.event_type or "").replace("_", " ").title() if role == "citizen" else r.reasoning)
                ),
                "details": {} if (role == "citizen" or (role == "department" and (is_ticket_restricted or any_issue_sensitive))) else (r.details_json or {}),
                "created_at": _iso(r.created_at),
            }
            for r in timeline_rows
        ],
        "summary": counts,
        "policy": {
            "policy_version": policy.get("policy_version", "V1"),
            "multi_department_enabled": bool(policy.get("multi_department_enabled", True)),
            "routing": copy.deepcopy(policy.get("routing") or {}),
            "escalation_thresholds": copy.deepcopy(policy.get("escalation_thresholds") or [75, 90, 100]),
            "pause_sla_when_blocked": bool(policy.get("pause_sla_when_blocked", False)),
            "closure_rule": policy.get("closure_rule", "ALL_MANDATORY_TASKS_VERIFIED"),
        },
    }


__all__ = [
    "OrchestrationError",
    "STATUS_DRAFT",
    "STATUS_AWAITING_INFORMATION",
    "STATUS_PENDING_APPROVAL",
    "STATUS_BLOCKED",
    "STATUS_READY",
    "STATUS_ASSIGNED",
    "STATUS_IN_PROGRESS",
    "STATUS_PENDING_VERIFICATION",
    "STATUS_VERIFIED",
    "STATUS_REOPENED",
    "STATUS_CANCELLED",
    "WO_STATUSES",
    "VALID_WO_TRANSITIONS",
    "compute_parent_status",
    "compute_progress_pct",
    "validate_dag",
    "detect_execution_model",
    "recalculate_blocked_ready",
    "get_active_orchestration_policy",
    "validate_orchestration_policy",
    "build_idempotency_key",
    "create_or_get_orchestrated_grievance",
    "approve_routing",
    "add_issue_to_grievance",
    "assign_work_order",
    "transition_work_order_status",
    "upload_work_order_evidence",
    "verify_work_order",
    "reopen_work_order",
    "close_parent_grievance",
    "compute_wo_sla",
    "preview_policy_impact",
    "apply_orchestration_policy",
    "simulate_orchestration",
    "get_orchestration_bundle",
]
