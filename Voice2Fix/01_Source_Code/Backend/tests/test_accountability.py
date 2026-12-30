"""Comprehensive unit & API tests for Civic Impact & Department Accountability ledger."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import mongomock
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import accountability as acc_api
from app.core.config import get_settings
from app.core.database import get_db
from app.core.mongo import ensure_mongo_indexes, set_mongo_database_for_tests
from app.core.mongo_orm import MongoSession
from app.core.security import create_access_token, hash_password
from app.db.models import (
    CategoryMaster,
    Department,
    DepartmentScoreSnapshot,
    ScoreTransaction,
    Ticket,
    User,
    WorkOrder,
    WorkOrderDependency,
)
from app.services import accountability as svc
from app.services.civic_impact import assess_grievance_impact, format_inr


@pytest.fixture()
def acc_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("APP_ENV", "test")
    get_settings.cache_clear()
    mdb = mongomock.MongoClient()["voice2fix_acc_test"]
    set_mongo_database_for_tests(mdb)
    ensure_mongo_indexes(mdb)
    db = MongoSession(mdb)

    d_water = Department(department_id="D002", department_name="Water Supply Department", contact_email="water@test.invalid", is_active=True)
    d_roads = Department(department_id="D001", department_name="Roads and Infrastructure Department", contact_email="roads@test.invalid", is_active=True)
    d_health = Department(department_id="D007", department_name="Public Health Department", contact_email="health@test.invalid", is_active=True)
    db.add(d_water)
    db.add(d_roads)
    db.add(d_health)
    db.add(CategoryMaster(category_id="C003", category="Water Supply", subcategory="Pipeline Leakage", responsible_department_id="D002", responsible_department="Water Supply Department", sla_days=2, sensitive=False, identity_hiding=False, auto_resolution_allowed=True))
    db.add(CategoryMaster(category_id="C001", category="Roads and Infrastructure", subcategory="Potholes", responsible_department_id="D001", responsible_department="Roads and Infrastructure Department", sla_days=5, sensitive=False, identity_hiding=False, auto_resolution_allowed=True))
    db.add(CategoryMaster(category_id="C011", category="Healthcare", subcategory="PHC disruption", responsible_department_id="D007", responsible_department="Public Health Department", sla_days=1, sensitive=False, identity_hiding=False, auto_resolution_allowed=False))

    admin = User(user_id="USR-ADM-A", full_name="Admin", email="adm@test.invalid", password_hash=hash_password("Pass123!"), role="admin", pseudonym="A-A", is_active=True)
    dept_w = User(user_id="USR-DW", full_name="Water Officer", email="dw@test.invalid", password_hash=hash_password("Pass123!"), role="department", department_id="D002", pseudonym="DW", is_active=True)
    dept_r = User(user_id="USR-DR", full_name="Roads Officer", email="dr@test.invalid", password_hash=hash_password("Pass123!"), role="department", department_id="D001", pseudonym="DR", is_active=True)
    cit = User(user_id="USR-CIT-A", full_name="Citizen", email="cit@test.invalid", password_hash=hash_password("Pass123!"), role="citizen", pseudonym="CA", is_active=True)
    for u in (admin, dept_w, dept_r, cit):
        db.add(u)
    db.commit()

    app = FastAPI()
    app.include_router(acc_api.router)

    def _override_db():
        yield MongoSession(mdb)

    app.dependency_overrides[get_db] = _override_db
    client = TestClient(app)

    def _hdr(u: User) -> dict[str, str]:
        return {"Authorization": f"Bearer {create_access_token(user_id=u.user_id, email=u.email, role=u.role, department_id=u.department_id)}"}

    try:
        yield {
            "db": db,
            "mdb": mdb,
            "client": client,
            "admin": admin,
            "dept_w": dept_w,
            "dept_r": dept_r,
            "cit": cit,
            "adm_h": _hdr(admin),
            "dw_h": _hdr(dept_w),
            "dr_h": _hdr(dept_r),
            "cit_h": _hdr(cit),
        }
    finally:
        set_mongo_database_for_tests(None)
        get_settings.cache_clear()


def _activate_policy(db: MongoSession, actor: str, *, rate: str = "0.01", rounding: str = "ROUND_HALF_UP"):
    pol = svc.create_scoring_policy_draft(
        db,
        {
            "label": "Approved Test Policy",
            "base_score_bp": 10000,
            "min_score_bp": 0,
            "max_score_bp": 10000,
            "rounding_mode": rounding,
            "delay_unit": "HOUR",
            "rates": {"SLA_DELAY": rate},
            "severity_multipliers": {"LOW": "1", "MEDIUM": "1", "HIGH": "1.5", "CRITICAL": "2"},
            "workload_config": {"enabled": False},
            "ranking_config": {"min_evaluated_work_orders": 1, "tie_breakers": ["on_time_rate", "evaluated_wo_count"]},
        },
        actor=actor,
    )
    return svc.activate_scoring_policy(db, pol.version, actor=actor)


def test_empty_state_no_policy_and_missing_values_are_none(acc_env) -> None:
    client, adm_h = acc_env["client"], acc_env["adm_h"]
    summary = client.get("/api/accountability/summary", headers=adm_h).json()
    assert summary["configuration_required"] is True
    assert summary["departments_evaluated"] == 0
    assert summary["average_score_bp"] is None
    assert summary["affected_population_confirmed"] is None
    assert summary["financial_impact_confirmed_paise"] is None

    ranks = client.get("/api/accountability/rankings", headers=adm_h).json()
    assert ranks["configuration_required"] is True
    assert all(r["rank"] is None and r["evaluated"] is False for r in ranks["rankings"])

    mon = client.post("/api/accountability/monitor/run", headers=adm_h).json()
    assert mon["configuration_required"] is True


def test_exact_001_decimal_math_rounding_drift_and_clamping(acc_env) -> None:
    db = acc_env["db"]
    period = svc.ensure_default_period(db)

    # Rounding boundaries
    assert svc.decimal_to_bp(Decimal("0.005"), "ROUND_HALF_UP") == 1
    assert svc.decimal_to_bp(Decimal("0.005"), "ROUND_DOWN") == 0
    assert svc.decimal_to_bp(Decimal("0.005"), "ROUND_HALF_EVEN") == 0
    assert svc.decimal_to_bp(Decimal("0.015"), "ROUND_HALF_EVEN") == 2
    with pytest.raises(svc.AccountabilityError):
        svc.decimal_to_bp(0.01)  # type: ignore[arg-type]  # binary float forbidden

    # Exact 0.01 deduction & reversal
    tx1 = svc.record_score_transaction(
        db, department_id="D002", period_id=period.period_id, event_type="DEDUCTION",
        requested_delta_bp=-1, idempotency_key="k-001", explanation="1h verified delay",
    )
    assert tx1.score_before_bp == 10000
    assert tx1.score_after_bp == 9999
    assert svc.bp_to_str(tx1.score_after_bp) == "99.99"

    # Duplicate idempotency_key creates zero duplicate deductions
    tx1_dup = svc.record_score_transaction(
        db, department_id="D002", period_id=period.period_id, event_type="DEDUCTION",
        requested_delta_bp=-1, idempotency_key="k-001", explanation="retry",
    )
    assert tx1_dup.tx_id == tx1.tx_id

    rev = svc.reverse_score_transaction(db, tx1.tx_id, actor="USR-ADM-A", reason="Verified upstream cause")
    assert rev.effective_delta_bp == 1
    assert rev.score_after_bp == 10000
    assert rev.reverses_tx_id == tx1.tx_id

    # Clamping at 100.00 and 0.00 recording requested vs effective
    tx_cap = svc.record_score_transaction(
        db, department_id="D002", period_id=period.period_id, event_type="REWARD",
        requested_delta_bp=50, idempotency_key="k-cap", explanation="Reward capped",
    )
    assert tx_cap.requested_delta_bp == 50
    assert tx_cap.effective_delta_bp == 0
    assert tx_cap.score_after_bp == 10000

    # 100 exact 0.01 deductions = exact 99.00 (zero drift)
    for i in range(100):
        svc.record_score_transaction(
            db, department_id="D001", period_id=period.period_id, event_type="DEDUCTION",
            requested_delta_bp=-1, idempotency_key=f"drift-{i}", explanation="drift test",
        )
    snap_r = db.query(DepartmentScoreSnapshot).filter(DepartmentScoreSnapshot.department_id == "D001").first()
    assert snap_r.current_score_bp == 9900

    # Clamping at 0.00
    tx_floor = svc.record_score_transaction(
        db, department_id="D001", period_id=period.period_id, event_type="DEDUCTION",
        requested_delta_bp=-15000, idempotency_key="k-floor", explanation="Large deduction floored",
    )
    assert tx_floor.requested_delta_bp == -15000
    assert tx_floor.effective_delta_bp == -9900
    assert tx_floor.score_after_bp == 0


def test_multi_dept_blocked_delay_and_incremental_scheduler(acc_env) -> None:
    db = acc_env["db"]
    _activate_policy(db, "USR-ADM-A", rate="0.01")
    now = datetime.now(timezone.utc)
    t = Ticket(
        ticket_id="GRV-ACC-0001", user_id="USR-CIT-A", category_id="C003", category="Water Supply",
        department_id="D002", department="Water Supply Department", status="IN_PROGRESS", urgency="MEDIUM",
        description="Water pipe burst and road potholes", created_at=now - timedelta(hours=53),
        sla_deadline=now - timedelta(hours=5),
    )
    db.add(t)
    w1 = WorkOrder(work_order_id="WO-ACC-1", ticket_id=t.ticket_id, department_id="D002", department="Water Supply Department", status="IN_PROGRESS", due_at=now - timedelta(hours=5))
    w2 = WorkOrder(work_order_id="WO-ACC-2", ticket_id=t.ticket_id, department_id="D001", department="Roads and Infrastructure Department", status="BLOCKED", due_at=now - timedelta(hours=5))
    db.add(w1)
    db.add(w2)
    db.add(WorkOrderDependency(dependency_id="DEP-ACC-1", grievance_id=t.ticket_id, predecessor_id=w1.work_order_id, successor_id=w2.work_order_id, dependency_type="SEQUENTIAL", is_mandatory=True, release_condition="VERIFIED"))
    db.commit()

    # Downstream blocked dept must NOT be penalized
    attr_blocked = svc.evaluate_delay_attribution(db, t, work_order=w2, now=now)
    assert attr_blocked.attribution_status == "BLOCKED_EXTERNAL"
    assert attr_blocked.attributable_delay_seconds == 0

    # Upstream responsible dept gets exact 5h -> -0.05 pts (-5 bp)
    attr_up = svc.evaluate_delay_attribution(db, t, work_order=w1, now=now)
    assert attr_up.attribution_status == "ATTRIBUTED"
    pol = svc.get_active_scoring_policy(db)
    tx1 = svc.apply_incremental_delay_deduction(db, ticket=t, work_order=w1, attribution=attr_up, policy=pol, now=now)
    assert tx1 is not None and tx1.effective_delta_bp == -5

    # Repeated scheduler run at same time creates ZERO duplicate tx
    tx_repeat = svc.apply_incremental_delay_deduction(db, ticket=t, work_order=w1, attribution=attr_up, policy=pol, now=now)
    assert tx_repeat is None

    # 1 hour later -> ONLY incremental -0.01 (-1 bp) recorded
    attr_later = svc.evaluate_delay_attribution(db, t, work_order=w1, now=now + timedelta(hours=1))
    tx_inc = svc.apply_incremental_delay_deduction(db, ticket=t, work_order=w1, attribution=attr_later, policy=pol, now=now + timedelta(hours=1))
    assert tx_inc is not None and tx_inc.effective_delta_bp == -1


def test_healthcare_non_monetary_and_duplicate_suppression(acc_env) -> None:
    db = acc_env["db"]
    t_health = Ticket(
        ticket_id="GRV-HLT-1", user_id="USR-CIT-A", category_id="C011", category="Healthcare",
        department_id="D007", department="Public Health Department", description="Clinic medicine shortage",
        created_at=datetime.now(timezone.utc) - timedelta(hours=10),
    )
    db.add(t_health)
    db.commit()
    res_h = assess_grievance_impact(db, t_health, persist=True)
    assert res_h["confirmed_loss_paise"] is None
    assert res_h["estimated_impact_paise"] is None
    assert res_h["non_financial_disruption"]

    # Duplicate tickets sharing incident_id suppress double counting
    t1 = Ticket(ticket_id="GRV-DUP-1", incident_id="INC-SAME", user_id="USR-CIT-A", category_id="C003", category="Water Supply", department_id="D002", department="Water Supply Department", description="Pipe leak", created_at=datetime.now(timezone.utc))
    t2 = Ticket(ticket_id="GRV-DUP-2", incident_id="INC-SAME", user_id="USR-CIT-A", category_id="C003", category="Water Supply", department_id="D002", department="Water Supply Department", description="Same pipe leak", created_at=datetime.now(timezone.utc))
    db.add(t1)
    db.add(t2)
    db.commit()
    a1 = assess_grievance_impact(db, t1, verified_inputs={"affected_population_confirmed": 50}, persist=True)
    a2 = assess_grievance_impact(db, t2, verified_inputs={"affected_population_confirmed": 50}, persist=True)
    assert a1["double_count_suppressed"] is False
    assert a2["double_count_suppressed"] is True
    assert format_inr(1234567) == "₹12,345.67"


def test_rbac_review_appeal_invalid_policy_and_reconciliation(acc_env) -> None:
    db, mdb, client = acc_env["db"], acc_env["mdb"], acc_env["client"]
    adm_h, dw_h, dr_h, cit_h = acc_env["adm_h"], acc_env["dw_h"], acc_env["dr_h"], acc_env["cit_h"]

    # Citizen blocked across accountability APIs
    assert client.get("/api/accountability/summary", headers=cit_h).status_code == 403
    assert client.post("/api/accountability/policies", json={"rates": {"SLA_DELAY": "-1"}}, headers=cit_h).status_code == 403

    # Invalid negative policy rejected (422)
    bad = client.post("/api/accountability/policies", json={"label": "Bad", "rates": {"SLA_DELAY": "-0.5"}}, headers=adm_h)
    assert bad.status_code == 422

    # Valid policy created & activated
    good = client.post("/api/accountability/policies", json={"label": "V1", "rates": {"SLA_DELAY": "0.01"}, "severity_multipliers": {"MEDIUM": "1"}}, headers=adm_h)
    assert good.status_code == 201
    ver = good.json()["policy"]["version"]
    act = client.post(f"/api/accountability/policies/{ver}/activate", headers=adm_h)
    assert act.status_code == 200

    # Admin records -0.05 deduction for D002
    tx_resp = client.post(
        "/api/accountability/transactions/manual",
        json={"department_id": "D002", "event_type": "DEDUCTION", "delta_bp": -5, "reason": "Verified delay test", "evidence_refs": ["audit/1"]},
        headers=adm_h,
    )
    assert tx_resp.status_code == 201
    tx_id = tx_resp.json()["transaction"]["tx_id"]

    # Dept D001 cannot view D002 or reverse
    assert client.get("/api/accountability/departments/D002", headers=dr_h).status_code == 403
    assert client.post(f"/api/accountability/transactions/{tx_id}/reverse", json={"reason": "Trying hack"}, headers=dw_h).status_code == 403

    # Dept D002 files appeal; admin approves -> compensating reversal tx created
    rev_req = client.post("/api/accountability/reviews", json={"tx_id": tx_id, "reason": "Upstream delay verified"}, headers=dw_h)
    assert rev_req.status_code == 201
    review_id = rev_req.json()["review"]["review_id"]
    dec = client.post(f"/api/accountability/reviews/{review_id}/decide", json={"decision": "APPROVED", "decision_note": "Confirmed by audit"}, headers=adm_h)
    assert dec.status_code == 200
    assert dec.json()["review"]["compensating_tx_id"]

    # Reconciliation passes initially, then catches raw snapshot corruption without altering history
    assert client.get("/api/accountability/reconcile", headers=adm_h).json()["ok"] is True
    mdb["department_score_snapshots"].update_one({"department_id": "D002"}, {"$set": {"current_score_bp": 8000}})
    rec_bad = client.get("/api/accountability/reconcile", headers=adm_h).json()
    assert rec_bad["ok"] is False
    assert rec_bad["mismatches"][0]["difference_bp"] == -2000
    assert rec_bad["mismatches"][0]["ledger_score_bp"] == 10000
    assert rec_bad["departments_checked"] >= 1
    assert rec_bad["transactions_checked"] >= 2
    # Ledger remains intact
    assert db.query(ScoreTransaction).filter(ScoreTransaction.tx_id == tx_id).first() is not None


def test_reopen_escalation_positive_reward_and_silence_guard(acc_env) -> None:
    db, client, adm_h, dr_h = acc_env["db"], acc_env["client"], acc_env["adm_h"], acc_env["dr_h"]
    now = datetime.now(timezone.utc)

    # Real-shaped tickets BEFORE any scoring policy is activated:
    # - D001 ticket reopened twice & overdue (GRV-20261225-0006 scenario)
    # - D002 ticket RESOLVED_PENDING_CITIZEN on time (silence must NOT auto-reward!)
    # - D007 ticket CLOSED on time with CITIZEN confirmation (eligible for reward!)
    t_reopen = Ticket(
        ticket_id="GRV-REOP-1", user_id="USR-CIT-A", category_id="C001", category="Roads",
        department_id="D001", department="Roads and Infrastructure Department",
        status="RESOLVED_PENDING_CITIZEN", urgency="HIGH", priority_band="HIGH",
        description="Road resurfaced poorly and broke again",
        created_at=now - timedelta(hours=100),
        sla_deadline=now - timedelta(hours=73),
        reopen_count=2, was_disputed=True,
    )
    t_silent = Ticket(
        ticket_id="GRV-SIL-1", user_id="USR-CIT-A", category_id="C003", category="Water Supply",
        department_id="D002", department="Water Supply Department",
        status="RESOLVED_PENDING_CITIZEN", urgency="MEDIUM",
        description="Leak fixed pending citizen reply",
        created_at=now - timedelta(hours=10),
        sla_deadline=now + timedelta(hours=38),
        resolved_at=now - timedelta(hours=2),
        last_actor="DEPARTMENT",
    )
    t_ok = Ticket(
        ticket_id="GRV-OK-1", user_id="USR-CIT-A", category_id="C011", category="Healthcare",
        department_id="D007", department="Public Health Department",
        status="CLOSED", urgency="MEDIUM",
        description="Clinic medicine restocked",
        created_at=now - timedelta(hours=20),
        sla_deadline=now + timedelta(hours=4),
        resolved_at=now - timedelta(hours=4),
        closed_at=now - timedelta(hours=1),
        last_actor="CITIZEN",
    )
    for t in (t_reopen, t_silent, t_ok):
        db.add(t)
    db.commit()

    # Pre-policy: scores stay None, but real DB counts show immediately!
    pre_sum = client.get("/api/accountability/summary", headers=adm_h).json()
    assert pre_sum["configuration_required"] is True
    assert pre_sum["average_score_bp"] is None
    assert pre_sum["tickets_total"] == 3
    assert pre_sum["reopened_grievances"] == 1
    assert pre_sum["overdue_grievances"] == 1

    pre_d1 = client.get("/api/accountability/departments/D001", headers=dr_h).json()
    assert pre_d1["current_score_bp"] is None
    assert pre_d1["tickets_total"] == 1
    assert pre_d1["reopened_grievances"] == 1
    assert pre_d1["overdue_grievances"] == 1

    # Activate policy via REST API (including HALF_UP alias normalization, REOPEN_PENALTY, ON_TIME reward)
    created = client.post(
        "/api/accountability/policies",
        json={
            "label": "Escalation Test Policy",
            "base_score_bp": 10000,
            "floor_score_bp": 0,
            "ceiling_score_bp": 10000,
            "delay_unit": "HOUR",
            "rounding_method": "HALF_UP",
            "rates": {"SLA_DELAY": "0.01", "REOPEN_PENALTY": "1.00"},
            "severity_multipliers": {"LOW": "1", "MEDIUM": "1", "HIGH": "1.5", "CRITICAL": "2"},
            "positive_rules": {"ON_TIME_CITIZEN_CONFIRMED": "0.50"},
            "ranking_config": {"min_evaluated_work_orders": 1},
        },
        headers=adm_h,
    )
    assert created.status_code == 201
    ver = created.json()["policy"]["version_num"]
    assert created.json()["policy"]["rounding_mode"] == "ROUND_HALF_UP"
    assert client.post(f"/api/accountability/policies/{ver}/activate", headers=adm_h).status_code == 200

    # Sweep 1: reopen #1 (-1.50) + reopen #2 (-3.00) + SLA delay (-1.09ish) on D001; D002 gets NO reward (silence!); D007 gets reward capped at 100.00
    mon1 = client.post("/api/accountability/monitor/run", headers=adm_h).json()
    assert mon1["configuration_required"] is False
    assert mon1["evaluated_grievances"] == 3
    tx_d1 = db.query(ScoreTransaction).filter(ScoreTransaction.department_id == "D001", ScoreTransaction.category == "REOPEN_PENALTY").all()
    assert len(tx_d1) == 2
    deltas = sorted(t.effective_delta_bp for t in tx_d1)
    assert deltas == [-300, -150]  # reopen #2 = 2 * 1.00 * 1.5 = -3.00; reopen #1 = 1 * 1.00 * 1.5 = -1.50

    # Silence safety: D002 RESOLVED_PENDING_CITIZEN gets ZERO positive reward
    tx_d2_rew = db.query(ScoreTransaction).filter(ScoreTransaction.department_id == "D002", ScoreTransaction.event_type == "REWARD").all()
    assert len(tx_d2_rew) == 0

    # Citizen-confirmed on-time CLOSED ticket triggers reward tx (requested +50 bp, clamped at 100.00 ceiling -> effective 0 when already at 100.00)
    tx_d7_rew = db.query(ScoreTransaction).filter(ScoreTransaction.department_id == "D007", ScoreTransaction.event_type == "REWARD").all()
    assert len(tx_d7_rew) == 1
    assert tx_d7_rew[0].requested_delta_bp == 50

    # Sweep 2: strictly idempotent — zero duplicate reopen or reward transactions
    svc.run_accountability_monitor(db, now=now)
    tx_d1_after = db.query(ScoreTransaction).filter(ScoreTransaction.department_id == "D001", ScoreTransaction.category == "REOPEN_PENALTY").all()
    assert len(tx_d1_after) == 2

    # Reward boosts score back up when department starts below 100.00
    period = svc.ensure_default_period(db, now=now)
    svc.record_score_transaction(
        db, department_id="D007", period_id=period.period_id, event_type="DEDUCTION",
        requested_delta_bp=-200, idempotency_key="d7-ded-test", explanation="Prior deduction",
    )
    t_ok2 = Ticket(
        ticket_id="GRV-OK-2", user_id="USR-CIT-A", category_id="C011", category="Healthcare",
        department_id="D007", department="Public Health Department",
        status="CLOSED", urgency="MEDIUM", description="Second timely confirmation",
        created_at=now - timedelta(hours=10), sla_deadline=now + timedelta(hours=5),
        resolved_at=now - timedelta(hours=1), last_actor="CITIZEN",
    )
    db.add(t_ok2)
    db.commit()
    rew_tx = svc.apply_positive_reward_if_eligible(db, ticket=t_ok2, actor_id="USR-CIT-A", now=now)
    assert rew_tx is not None and rew_tx.effective_delta_bp == 50 and rew_tx.score_after_bp == 9850

    # API contract checks: grievance accountability, data-sources, ai-insight
    g_acc = client.get("/api/accountability/grievances/GRV-REOP-1", headers=adm_h).json()
    assert len(g_acc["transactions"]) >= 2
    assert g_acc["total_deduction_bp"] <= -450

    ds_create = client.post(
        "/api/accountability/data-sources",
        json={"name": "Municipal Census", "source_type": "OFFICIAL_DATASET", "coverage": "Nanded", "url": "https://example.gov/census"},
        headers=adm_h,
    )
    assert ds_create.status_code == 201
    ds_list = client.get("/api/accountability/data-sources", headers=adm_h).json()
    assert len(ds_list["data_sources"]) == 1

    ai_ins = client.get("/api/accountability/departments/D001/ai-insight", headers=dr_h).json()
    assert ai_ins["summary"]
    assert "key_drivers" in ai_ins and "data_gaps" in ai_ins
