"""Ask a citizen only for what the active policy needs and they have not already given.

The answers are added to the same grievance. Nothing already answered is asked
again or overwritten, and no new grievance is created.
"""

from __future__ import annotations

from typing import Any

from app.core.audit import log_human_audit
from app.core.mongo_orm import Session
from app.db.models import CategoryMaster, GrievanceIssue, Ticket, User, WorkOrder
from app.services import orchestrator
from app.services.multi_issue_extractor import _FIELD_QUESTIONS, _canonical_field_name
from app.services.policy_schema import applies, check_value
from app.services.tasks import RESOLVED_STATUSES


class MissingInformationError(Exception):
    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _categories(db: Session, ticket: Ticket) -> list[tuple[str, str]]:
    ids = [i.category_id for i in db.query(GrievanceIssue).filter(GrievanceIssue.grievance_id == ticket.ticket_id).all()]
    found = []
    for cid in dict.fromkeys(ids or [ticket.category_id]):
        row = db.get(CategoryMaster, cid or "")
        if row is not None:
            found.append((orchestrator._canonical_code_for_category_row(row), row.category_id))
    return found


def pending_fields(db: Session, ticket: Ticket, policy: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Fields still needed for this grievance, described well enough to render a form."""
    if ticket.status in RESOLVED_STATUSES:
        return []
    policy = policy or orchestrator.get_active_orchestration_policy(db)
    definitions = {d["name"]: d for d in policy.get("field_definitions") or []}
    collected, text = orchestrator._collect_existing_ticket_fields(ticket, None)
    pending: dict[str, dict[str, Any]] = {}
    for category, category_id in _categories(db, ticket):
        rule = orchestrator._find_rule_for_issue(policy, category=category, category_id=category_id) or {}
        wanted = [str(f) for f in rule.get("required_fields") or []]
        wanted += [n for n, d in definitions.items()
                   if d.get("required") and applies(d, category=category, category_id=category_id, values=collected)]
        for name in wanted:
            definition = definitions.get(name)
            if definition is not None:
                if not applies(definition, category=category, category_id=category_id, values=collected):
                    continue
                if name in collected:
                    _clean, error = check_value(definition, collected[name])
                    if error is None:
                        continue
                entry = {"name": name, "type": definition["type"], "label": definition["label"],
                         "question": definition.get("question") or definition.get("description") or f"{definition['label']}?",
                         "allowed_values": definition.get("allowed_values") or []}
            else:
                missing = orchestrator._missing_fields_for_wo(
                    issue_category=category, issue_category_id=category_id, department_id=ticket.department_id,
                    required_fields=[name], collected_fields=collected, context_text=text)
                if not missing:
                    continue
                name = _canonical_field_name(name)
                label = name.replace("_", " ").capitalize()
                entry = {"name": name, "type": "text", "label": label,
                         "question": _FIELD_QUESTIONS.get(name) or f"{label}?", "allowed_values": []}
            pending[entry["name"]] = entry
    return list(pending.values())


def submit_answers(db: Session, ticket: Ticket, answers: dict[str, Any], *, actor: User) -> list[dict[str, Any]]:
    """Store validated answers and release any work that was waiting for them."""
    wanted = {f["name"]: f for f in pending_fields(db, ticket)}
    if not answers:
        raise MissingInformationError("No answers were given.")
    unexpected = sorted(set(answers) - set(wanted))
    if unexpected:
        raise MissingInformationError(f"Not asked for: {', '.join(unexpected)}.", 409)
    definitions = {d["name"]: d for d in orchestrator.get_active_orchestration_policy(db).get("field_definitions") or []}
    clean: dict[str, Any] = {}
    for name, value in answers.items():
        result, error = check_value(definitions.get(name) or {"name": name, "type": "text", "label": wanted[name]["label"]}, value)
        if error:
            raise MissingInformationError(error)
        clean[name] = orchestrator.redact_text(result)[0] if isinstance(result, str) else result

    snapshot = dict(ticket.analysis_snapshot_json or {})
    snapshot["collected_fields"] = {**(snapshot.get("collected_fields") or {}), **clean}
    ticket.analysis_snapshot_json = snapshot
    ticket.updated_at = orchestrator.utc_now()
    db.add(ticket)
    db.flush()

    remaining = pending_fields(db, ticket)
    if not remaining:
        orders = db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket.ticket_id).all()
        for wo in orders:
            if wo.status == orchestrator.STATUS_AWAITING_INFORMATION and orchestrator._is_routing_approved(wo):
                wo.status = orchestrator.STATUS_READY
                wo.notes = orchestrator._append_note(wo.notes, "The citizen supplied the requested information.")
                wo.updated_at = ticket.updated_at
        db.flush()
        orchestrator.recalculate_blocked_ready(db, ticket.ticket_id)
        orchestrator._sync_parent_status(ticket, orders) if orders else None

    note = f"Citizen supplied: {', '.join(clean)}."
    orchestrator._append_timeline(
        db, ticket=ticket, event_type="CITIZEN_INFORMATION_PROVIDED",
        actor=orchestrator._audit_actor_type(actor.role), actor_id=actor.user_id, actor_role=actor.role,
        status_from=ticket.status, status_to=ticket.status, reasoning=note, details={"fields": sorted(clean)})
    log_human_audit(db, actor=orchestrator._audit_actor_type(actor.role), actor_id=actor.user_id,
                    action="CITIZEN_INFORMATION_PROVIDED", reasoning=note, ticket_id=ticket.ticket_id,
                    trace_id=ticket.trace_id, commit=False)
    db.commit()
    return remaining
