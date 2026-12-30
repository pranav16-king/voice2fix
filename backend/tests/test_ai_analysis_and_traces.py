"""Regression tests for AI Analysis intake_confidence preservation and trace span compaction."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import mongomock

from app.agents.predictive import agent as pred_agent
from app.api.intelligence import PolicyEvaluateRequest, evaluate_policy_endpoint
from app.api.operations import _build_trace_items
from app.core.mongo import set_mongo_database_for_tests
from app.core.mongo_orm import MongoSession
from app.core.security import hash_password
from app.db.models import CategoryMaster, Department, PolicyDecision, Ticket, TraceSpanRecord, User


def test_policy_evaluate_preserves_intake_confidence_and_traces_compact_repeats():
    mdb = mongomock.MongoClient()["ai_analysis_fix_db"]
    set_mongo_database_for_tests(mdb)

    with MongoSession(mdb) as db:
        db.add(Department(department_id="D003", department_name="Sanitation Department", contact_email="d3@example.invalid"))
        db.add(
            CategoryMaster(
                category_id="C008",
                category="Drainage and Flooding",
                subcategory="Blocked drainage",
                responsible_department_id="D003",
                responsible_department="Sanitation Department",
                sla_days=2,
                sensitive=False,
                identity_hiding=False,
                auto_resolution_allowed=True,
            )
        )
        admin = User(
            user_id="USR-ADMIN-1",
            full_name="Admin User",
            email="admin@example.com",
            password_hash=hash_password("Pass@1234"),
            role="admin",
        )
        db.add(admin)
        t = Ticket(
            ticket_id="GRV-TEST-ANALYSIS",
            user_id="USR-CIT-1",
            citizen_pseudonym="ANON-1",
            category_id="C008",
            category="Drainage and Flooding",
            subcategory="Blocked drainage",
            department_id="D003",
            department="Sanitation Department",
            status="ASSIGNED",
            urgency="HIGH",
            description="Blocked drainage in front of hospital",
            description_scrubbed="Blocked drainage in front of hospital",
            summary_en="Blocked drainage in front of hospital",
            location="Ardhapur Town, Nanded",
            trace_id="trace-analysis-1",
            sla_deadline=datetime.now(timezone.utc) + timedelta(days=2),
        )
        db.add(t)
        db.add(
            PolicyDecision(
                decision_id="POL-PREV-1",
                ticket_id=t.ticket_id,
                decision="AUTO_ROUTE",
                rule_applied="P-ROUTE",
                confidence_json={"intake": 0.9, "category_match": 0.95, "rag": 0.5, "final": 0.45},
                confidence_final=0.45,
                model="policy-rule-engine-v1",
                trace_id=t.trace_id,
            )
        )
        # Seed 5 duplicate predictive spans + 1 intake + 1 policy + 1 sandbox
        for idx, (agent, name, reason) in enumerate(
            [
                ("intake", "intake_extract_draft", "Draft extracted"),
                ("policy", "policy_evaluate", "AUTO_ROUTE (P-ROUTE)"),
                ("sandbox", "sandbox_check", "Clean"),
                ("predictive", "predictive_assess_ticket", "Risk 60% (HIGH), level=L2"),
                ("predictive", "predictive_assess_ticket", "Risk 60% (HIGH), level=L2"),
                ("predictive", "predictive_assess_ticket", "Risk 60% (HIGH), level=L2"),
            ]
        ):
            db.add(
                TraceSpanRecord(
                    span_id=f"SPN-{idx}",
                    trace_id=t.trace_id,
                    ticket_id=t.ticket_id,
                    name=name,
                    agent=agent,
                    reasoning=reason,
                    created_at=datetime.now(timezone.utc) + timedelta(seconds=idx),
                )
            )
        db.commit()

        # 1. evaluate_policy_endpoint preserves real intake confidence (0.9) instead of 0.0
        res = evaluate_policy_endpoint(
            t.ticket_id,
            PolicyEvaluateRequest(config_override={}),
            user=admin,
            db=db,
        )
        assert res["confidence"]["intake"] == 0.9
        assert res["confidence"]["final"] > 0.0

        # 2. _build_trace_items collapses repeated predictive spans while keeping raw_span_count
        items = _build_trace_items(db, ticket_id=t.ticket_id, user_role="admin")
        assert len(items) == 1
        assert items[0]["raw_span_count"] == 6
        spans = items[0]["spans"]
        assert len(spans) == 4
        pred_span = next(s for s in spans if s["agent"] == "predictive")
        assert pred_span["repeat_count"] == 3
        assert any(s["agent"] == "sandbox" for s in spans)

        # 3. assess_ticket_risk does NOT write another duplicate span when risk summary is unchanged
        # Seed matching latest predictive reasoning to verify suppression directly
        pred_agent.assess_ticket_risk(db, t, persist=True, create_alerts=False, trace_id=t.trace_id)
        db.commit()
        count_after_first = (
            db.query(TraceSpanRecord)
            .filter(
                TraceSpanRecord.trace_id == t.trace_id,
                TraceSpanRecord.agent == "predictive",
            )
            .count()
        )
        pred_agent.assess_ticket_risk(db, t, persist=True, create_alerts=False, trace_id=t.trace_id)
        db.commit()
        count_after_second = (
            db.query(TraceSpanRecord)
            .filter(
                TraceSpanRecord.trace_id == t.trace_id,
                TraceSpanRecord.agent == "predictive",
            )
            .count()
        )
        assert count_after_second == count_after_first
