from __future__ import annotations

import mongomock

from app.core.audit import log_human_audit, verify_audit_chain
from app.core.mongo_orm import MongoSession
from app.db.models import Ticket, WorkOrder, WorkOrderDependency
from app.api.operations import _next_action_snapshot


def test_audit_hash_chain_passes_for_untampered_records() -> None:
    mongo = mongomock.MongoClient()["audit_integrity_test"]
    with MongoSession(mongo) as db:
        log_human_audit(db, actor_id="OFF-1", action="CASE_REVIEWED", reasoning="Reviewed evidence.", commit=True)
        log_human_audit(db, actor_id="OFF-2", action="CASE_UPDATED", reasoning="Recorded progress.", commit=True)
        result = verify_audit_chain(db)
    assert result["valid"] is True
    assert result["status"] == "VALID"
    assert result["checked_count"] == 2


def test_audit_hash_chain_detects_record_tampering() -> None:
    mongo = mongomock.MongoClient()["audit_integrity_tamper_test"]
    with MongoSession(mongo) as db:
        log_human_audit(db, actor_id="OFF-1", action="CASE_REVIEWED", reasoning="Original reason.", commit=True)
    mongo["audit_log"].update_one({}, {"$set": {"reasoning": "Changed after append."}})
    with MongoSession(mongo) as db:
        result = verify_audit_chain(db)
    assert result["valid"] is False
    assert result["reason"] == "entry_hash_mismatch"


def test_next_action_snapshot_routes_orphan_to_monitored_department_queue() -> None:
    mongo = mongomock.MongoClient()["next_action_orphan_test"]
    with MongoSession(mongo) as db:
        ticket = Ticket(
            ticket_id="GRV-NEXT-1", user_id="CIT-1", department="Water Supply",
            department_id="D-WATER", status="RECEIVED", assignee_id="Water Duty Officer",
        )
        result = _next_action_snapshot(db, ticket, None)
    assert result["owner_kind"] == "MONITORED_DEPARTMENT_QUEUE"
    assert result["pending_action"].startswith("Assign an accountable officer")


def test_next_action_snapshot_surfaces_blocked_mandatory_department_dependency() -> None:
    mongo = mongomock.MongoClient()["next_action_dependency_test"]
    with MongoSession(mongo) as db:
        ticket = Ticket(
            ticket_id="GRV-NEXT-2", user_id="CIT-1", department="Water Supply",
            department_id="D-WATER", status="IN_PROGRESS", assignee_id="OFF-WATER",
        )
        db.add(ticket)
        db.add(WorkOrder(
            work_order_id="WO-WATER", ticket_id=ticket.ticket_id, department_id="D-WATER",
            department="Water Supply", status="IN_PROGRESS",
        ))
        db.add(WorkOrder(
            work_order_id="WO-ROADS", ticket_id=ticket.ticket_id, department_id="D-ROADS",
            department="Roads", status="ASSIGNED",
        ))
        db.add(WorkOrderDependency(
            dependency_id="DEP-1", grievance_id=ticket.ticket_id,
            predecessor_id="WO-WATER", successor_id="WO-ROADS", is_mandatory=True,
        ))
        db.commit()
        result = _next_action_snapshot(db, ticket, db.get(WorkOrder, "WO-ROADS"))
    assert result["blocked_dependency_count"] == 1
    assert "prerequisite work" in result["pending_action"]
