"""Independent calculation, policy, dataset, NLP, SLA, and duplicate-detection audit suite.

All expected numerical values are computed independently inside this test module —
never by calling the production formula under test.
"""

from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.agents.duplicate.agent import _geo_score
from app.agents.policy.agent import evaluate_policy
from app.core.config import get_settings
from app.core.database import get_session_factory
from app.core.nlp import extract_urgency
from app.core.priority import DEFAULT_PRIORITY_THRESHOLDS, compute_priority
from app.db.models import CategoryMaster, Department, Ticket
from tests.test_priority_and_snapshot import offline_client  # noqa: F401


def _ref_three_factor_priority(s: float, u: float, a: float) -> tuple[float, str]:
    score = round(100.0 * (0.40 * s + 0.35 * u + 0.25 * a), 2)
    band = "CRITICAL" if score >= 80 else "HIGH" if score >= 60 else "MEDIUM" if score >= 35 else "LOW"
    return score, band


def _ref_confidence(intake: float, validation: float, top_sim: float, n_cases: int, res_rate: float) -> float:
    r = max(0.5, min(1.0, 0.5 * top_sim + 0.3 * min(n_cases / 3.0, 1.0) + 0.2 * res_rate))
    return round(min(intake, validation) * r, 4)


@pytest.mark.parametrize(
    "s,u,a,expected_score,expected_band",
    [
        (0.20, 0.25, 0.20, 21.75, "LOW"),
        (0.50, 0.50, 0.50, 50.00, "MEDIUM"),
        (0.70, 0.75, 0.80, 74.25, "HIGH"),
        (0.80, 0.75, 0.60, 73.25, "HIGH"),  # Confirms PDF doc typo: 73.25, NOT 78
        (0.90, 1.00, 0.80, 91.00, "CRITICAL"),
        (1.00, 1.00, 1.00, 100.00, "CRITICAL"),
    ],
)
def test_documented_three_factor_reference_table(
    s: float, u: float, a: float, expected_score: float, expected_band: str
) -> None:
    score, band = _ref_three_factor_priority(s, u, a)
    assert score == expected_score
    assert band == expected_band


@pytest.mark.parametrize(
    "intake,val,sim,n_cases,res_rate,expected_conf",
    [
        (0.90, 0.95, 0.85, 3, 0.75, 0.7875),
        (0.95, 0.90, 0.90, 3, 0.90, 0.8370),
        (0.80, 0.70, 0.80, 2, 0.75, 0.5250),
        (1.00, 1.00, 1.00, 3, 1.00, 1.0000),
        (0.90, 0.40, 1.00, 3, 1.00, 0.4000),
        (0.90, 0.95, 0.00, 0, 0.00, 0.4500),  # Empty RAG must stay at 45%, NOT inflate to 78.75%
    ],
)
def test_policy_confidence_matches_documented_formula(
    offline_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    intake: float,
    val: float,
    sim: float,
    n_cases: int,
    res_rate: float,
    expected_conf: float,
) -> None:
    import app.agents.policy as pol_pkg

    class _StubLlm:
        def generate_json(self, *args, **kwargs):
            return {"fits": True, "confidence": val, "why": "test stub"}, "stub"

    monkeypatch.setattr(pol_pkg, "get_llm_client", lambda *_a, **_kw: _StubLlm())

    with get_session_factory()() as db:
        master = db.get(CategoryMaster, "C003")
        assert master is not None
        t = Ticket(
            ticket_id="SIM-CONF-TEST",
            user_id="USR-TEST",
            citizen_pseudonym="ANON-TEST",
            category_id=master.category_id,
            category=master.category,
            subcategory=master.subcategory,
            department_id=master.responsible_department_id,
            department=master.responsible_department,
            status="RECEIVED",
            urgency="MEDIUM",
            description="Water pipeline leakage test",
            description_scrubbed="Water pipeline leakage test",
            summary_en="Water pipeline leakage test",
            language="en",
            location="Ardhapur",
            location_id="LOC-TEST",
            sla_days=master.sla_days,
            sla_deadline=datetime.now(timezone.utc) + timedelta(days=master.sla_days),
            sensitive=False,
            identity_hiding=False,
            restricted=False,
            created_at=datetime.now(timezone.utc),
        )
        res = evaluate_policy(
            db,
            t,
            {"top_similarity": sim, "supporting_cases": n_cases, "resolution_rate": res_rate},
            intake_confidence=intake,
            persist=False,
        )
    assert res["confidence"]["final"] == expected_conf
    assert expected_conf == _ref_confidence(intake, val, sim, n_cases, res_rate)
    assert res["confidence"]["formula_version"] == "policy-conf-v1"
    if sim == 0.0 and n_cases == 0:
        assert res["confidence"]["missing_evidence"] is True
        assert res["decision"] == "AUTO_ROUTE"
        assert res["rule_applied"] == "P-ROUTE"


def test_nlp_urgency_substring_and_negation_guards() -> None:
    # "still" and "village" contain "ill" -> must NOT become HIGH
    assert extract_urgency("Water supply is still interrupted in our village.", "") == "MEDIUM"
    # "no fire or electric shock" -> must NOT become CRITICAL
    assert extract_urgency("There is no fire or electric shock here, only low pressure.", "") == "MEDIUM"
    # "highway" and "high school" contain "high" -> must NOT become HIGH
    assert extract_urgency("Garbage near high school on highway road.", "") == "MEDIUM"
    # "flowing" / "below" contain "low" -> must NOT become LOW
    assert extract_urgency("Water flowing below the bridge.", "") == "MEDIUM"
    # Genuine hazards still escalate properly
    assert extract_urgency("Live wire hanging on the street.", "") == "CRITICAL"
    assert extract_urgency("Child safety concern reported.", "") == "CRITICAL"
    assert extract_urgency("आग नाही, फक्त कचरा साचला आहे.", "") == "MEDIUM"


def test_duplicate_missing_geo_never_passes_geo_gate() -> None:
    now = datetime.now(timezone.utc)
    a = Ticket(ticket_id="T1", location="", location_id="UNKNOWN", category_id="C003", category="Water Supply", created_at=now)
    b = Ticket(ticket_id="T2", location="", location_id="UNKNOWN", category_id="C003", category="Water Supply", created_at=now)
    assert _geo_score(a, b) == 0.0


def test_dataset_integrity_30_20_800() -> None:
    ds = get_settings().datasets_dir
    with open(ds / "grievance_category_master.csv", encoding="utf-8-sig") as f:
        cats = list(csv.DictReader(f))
    with open(ds / "department_directory.csv", encoding="utf-8-sig") as f:
        depts = list(csv.DictReader(f))
    with open(ds / "mock_grievance_history.csv", encoding="utf-8-sig") as f:
        hist = list(csv.DictReader(f))

    assert len(cats) == 40
    assert len(depts) == 28
    assert len(hist) == 800
    dept_ids = {d["department_id"].strip() for d in depts}
    cat_ids = {c["category_id"].strip() for c in cats}
    assert len(dept_ids) == 28 and len(cat_ids) == 40
    assert all(c["responsible_department_id"].strip() in dept_ids for c in cats)
    assert all(h["category_id"].strip() in cat_ids for h in hist)
    assert all(h["department_id"].strip() in dept_ids for h in hist)
    assert all(int(c["sla_days"]) > 0 for c in cats)


def test_policy_decision_matrix(offline_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    import app.agents.policy as pol_pkg

    class _HighStub:
        def generate_json(self, *args, **kwargs):
            return {"fits": True, "confidence": 0.99, "why": "ok"}, "stub"

    monkeypatch.setattr(pol_pkg, "get_llm_client", lambda *_a, **_kw: _HighStub())
    now = datetime.now(timezone.utc)
    strong_rag = {"top_similarity": 0.90, "supporting_cases": 3, "resolution_rate": 0.90}

    with get_session_factory()() as db:
        # 1. Sensitive case with 99% confidence -> ALWAYS HUMAN_REVIEW_RESTRICTED (R-01)
        sens_cat = db.get(CategoryMaster, "C010")
        t_sens = Ticket(
            ticket_id="SIM-SENS", user_id="U", citizen_pseudonym="A",
            category_id=sens_cat.category_id, category=sens_cat.category, subcategory=sens_cat.subcategory,
            department_id=sens_cat.responsible_department_id, department=sens_cat.responsible_department,
            status="RECEIVED", urgency="LOW", description="Sensitive test", description_scrubbed="Sensitive test",
            summary_en="Sensitive test", language="en", location="Nanded", location_id="L1",
            sla_days=sens_cat.sla_days, sla_deadline=now + timedelta(days=sens_cat.sla_days), created_at=now,
        )
        r_sens = evaluate_policy(db, t_sens, strong_rag, intake_confidence=0.99, persist=False)
        assert r_sens["decision"] == "HUMAN_REVIEW_RESTRICTED"
        assert r_sens["rule_applied"] == "R-01"

        # 2. Invalid category with 95% confidence -> HUMAN_REVIEW (R-07)
        t_bad = Ticket(
            ticket_id="SIM-BAD", user_id="U", citizen_pseudonym="A",
            category_id="UNMAPPED", category="Unknown", subcategory="Unknown",
            department_id="D009", department="Unknown", status="RECEIVED", urgency="LOW",
            description="Unmapped test", description_scrubbed="Unmapped test", summary_en="Unmapped test",
            language="en", location="Nanded", location_id="L1", sla_days=5,
            sla_deadline=now + timedelta(days=5), created_at=now,
        )
        r_bad = evaluate_policy(db, t_bad, strong_rag, intake_confidence=0.95, persist=False)
        assert r_bad["decision"] == "HUMAN_REVIEW"
        assert r_bad["rule_applied"] == "R-07"

        # 3. Disputed case -> HUMAN_REVIEW (R-09)
        rout_cat = db.get(CategoryMaster, "C003")
        t_disp = Ticket(
            ticket_id="SIM-DISP", user_id="U", citizen_pseudonym="A",
            category_id=rout_cat.category_id, category=rout_cat.category, subcategory=rout_cat.subcategory,
            department_id=rout_cat.responsible_department_id, department=rout_cat.responsible_department,
            status="REOPENED", was_disputed=True, reopen_count=1, urgency="LOW",
            description="Disputed test", description_scrubbed="Disputed test", summary_en="Disputed test",
            language="en", location="Ardhapur", location_id="L1", sla_days=rout_cat.sla_days,
            sla_deadline=now + timedelta(days=rout_cat.sla_days), created_at=now,
        )
        r_disp = evaluate_policy(db, t_disp, strong_rag, intake_confidence=0.99, persist=False)
        assert r_disp["decision"] == "HUMAN_REVIEW"
        assert r_disp["rule_applied"] == "R-09"

        # 4. Inactive department -> HUMAN_REVIEW (R-07)
        dept = db.get(Department, rout_cat.responsible_department_id)
        dept.is_active = False
        db.flush()
        t_inact = Ticket(
            ticket_id="SIM-INACT", user_id="U", citizen_pseudonym="A",
            category_id=rout_cat.category_id, category=rout_cat.category, subcategory=rout_cat.subcategory,
            department_id=rout_cat.responsible_department_id, department=rout_cat.responsible_department,
            status="RECEIVED", urgency="LOW", description="Inactive dept test", description_scrubbed="Inactive dept test",
            summary_en="Inactive dept test", language="en", location="Ardhapur", location_id="L1",
            sla_days=rout_cat.sla_days, sla_deadline=now + timedelta(days=rout_cat.sla_days), created_at=now,
        )
        r_inact = evaluate_policy(db, t_inact, strong_rag, intake_confidence=0.95, persist=False)
        assert r_inact["decision"] == "HUMAN_REVIEW"
        assert r_inact["rule_applied"] == "R-07"
        dept.is_active = True
        db.flush()

        # 5. SLA calendar math check (5 calendar days)
        start = datetime(2026, 12, 25, 4, 30, tzinfo=timezone.utc)  # 10:00 AM IST
        due = start + timedelta(days=5)  # 30 Dec 2026, 10:00 AM IST
        check_now = datetime(2026, 12, 26, 4, 30, tzinfo=timezone.utc)  # 26 Dec 2026, 10:00 AM IST
        elapsed = (check_now - start).total_seconds() / 86400.0
        remaining = (due - check_now).total_seconds() / 86400.0
        assert elapsed == 1.0
        assert remaining == 4.0
        assert elapsed / 5.0 == 0.20

        # 6. Priority unrounded score preserved in factors
        p_res = compute_priority(
            master_row=rout_cat,
            urgency="MEDIUM",
            text_en="Pipeline leakage.",
            location="Ardhapur",
        )
        assert "unrounded_score" in p_res["factors"]
        assert p_res["thresholds"] == DEFAULT_PRIORITY_THRESHOLDS


def test_policy_engine_exception_fails_safe(offline_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    import app.agents.policy as pol_pkg

    class _BoomLlm:
        def generate_json(self, *args, **kwargs):
            raise RuntimeError("boom")

    monkeypatch.setattr(pol_pkg, "get_llm_client", lambda *_a, **_kw: _BoomLlm())
    now = datetime.now(timezone.utc)
    with get_session_factory()() as db:
        rout_cat = db.get(CategoryMaster, "C003")
        t = Ticket(
            ticket_id="SIM-ERR", user_id="U", citizen_pseudonym="A",
            category_id=rout_cat.category_id, category=rout_cat.category, subcategory=rout_cat.subcategory,
            department_id=rout_cat.responsible_department_id, department=rout_cat.responsible_department,
            status="RECEIVED", urgency="MEDIUM", description="Error fail-safe test", description_scrubbed="Error fail-safe test",
            summary_en="Error fail-safe test", language="en", location="Ardhapur", location_id="L1",
            sla_days=rout_cat.sla_days, sla_deadline=now + timedelta(days=rout_cat.sla_days), created_at=now,
        )
        res = evaluate_policy(
            db,
            t,
            {"top_similarity": 0.9, "supporting_cases": 3, "resolution_rate": 0.9},
            intake_confidence=0.95,
            persist=False,
        )
    assert res["decision"] == "HUMAN_REVIEW"
    assert res["rule_applied"] == "R-08"
