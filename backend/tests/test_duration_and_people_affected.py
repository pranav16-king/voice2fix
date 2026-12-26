"""Acceptance tests for targeted grievance draft improvements:
1. Issue Duration extraction, normalization, exact start date (IST), vague guard, corrections
2. People Affected extraction, ranges, more-than, self-only, strict household distinction
3. Priority consistency across draft -> submit -> policy snapshot
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.core.database import get_session_factory
from app.core.nlp import (
    extract_duration_and_households,
    extract_issue_duration,
    extract_people_and_households,
    match_category_master,
)
from app.core.priority import compute_priority
from app.db.models import CategoryMaster, Draft, Ticket
from tests.test_priority_and_snapshot import _register_citizen, offline_client  # noqa: F401


def test_duration_conversion_table_and_exact_dates() -> None:
    ref = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)  # 2026-12-25 17:30 IST

    cases = [
        ("Since yesterday", "1 day", 1, "days", False),
        ("दोन दिवसांपासून", "2 days", 2, "days", False),
        ("पिछले तीन दिनों से", "3 days", 3, "days", False),
        ("Last one week", "7 days", 7, "days", False),
        ("एक आठवड्यापासून", "7 days", 7, "days", False),
        ("दो हफ्तों से", "14 days", 14, "days", False),
        ("One month", "Approximately 30 days", 30, "days", True),
        ("दीड महिन्यापासून", "Approximately 45 days", 45, "days", True),
        ("Two months", "Approximately 60 days", 60, "days", True),
        ("Six months", "Approximately 180 days", 180, "days", True),
        ("One year", "Approximately 365 days", 365, "days", True),
        ("Last five hours", "5 hours", round(5 / 24.0, 2), "hours", False),
        ("आज सकाळपासून", "Since this morning", None, None, True),
    ]
    for raw, exp_disp, exp_days, exp_unit, exp_approx in cases:
        res = extract_issue_duration(raw, reference_dt=ref)
        assert res is not None, f"Failed to extract duration from {raw!r}"
        assert res["display"] == exp_disp, f"{raw!r}: got {res['display']!r}"
        assert res["normalized_days"] == exp_days
        assert res["unit"] == exp_unit
        assert res["is_approximate"] is exp_approx
        assert res["source"] == "citizen_reported"

    # Vague statements MUST NOT invent a precise duration
    assert extract_issue_duration("खूप दिवसांपासून", reference_dt=ref) is None
    assert extract_issue_duration("many days", reference_dt=ref) is None

    # Exact start date calculated in Asia/Kolkata timezone
    exact = extract_issue_duration("since 20 Dec 2026", reference_dt=ref)
    assert exact is not None
    assert exact["display"] == "5 days"
    assert exact["normalized_days"] == 5
    assert exact["is_approximate"] is False


def test_people_affected_and_household_distinction_table() -> None:
    p1 = extract_people_and_households("30 people are affected")
    assert p1["affected_people"]["display"] == "30 people"
    assert p1["affected_people"]["count"] == 30
    assert p1["affected_people"]["is_approximate"] is False
    assert p1["affected_households"] is None

    p2 = extract_people_and_households("जवळपास ५० लोकांना त्रास होत आहे")
    assert p2["affected_people"]["count"] == 50
    assert p2["affected_people"]["is_approximate"] is True
    assert p2["affected_people"]["display"] == "Approximately 50 people"
    assert p2["affected_households"] is None

    p3 = extract_people_and_households("करीब 100 लोग प्रभावित हैं")
    assert p3["affected_people"]["count"] == 100
    assert p3["affected_people"]["is_approximate"] is True
    assert p3["affected_people"]["display"] == "Approximately 100 people"

    p4 = extract_people_and_households("200 students are affected")
    assert p4["affected_people"]["count"] == 200
    assert p4["affected_people"]["display"] == "200 people"

    p5 = extract_people_and_households("15 patients are affected")
    assert p5["affected_people"]["count"] == 15
    assert p5["affected_people"]["display"] == "15 people"

    p6 = extract_people_and_households("Only I am affected")
    assert p6["affected_people"]["count"] == 1
    assert p6["affected_people"]["display"] == "1 person"

    p7 = extract_people_and_households("10 families are affected")
    assert p7["affected_people"] is None
    assert p7["affected_households"] == 10
    assert p7["affected_households_unit"] == "families"

    p8 = extract_people_and_households("30 houses have no electricity")
    assert p8["affected_people"] is None
    assert p8["affected_households"] == 30
    assert p8["affected_households_unit"] == "houses"

    p9 = extract_people_and_households("Entire village is affected")
    assert p9["affected_people"] is None
    assert p9["affected_households"] is None
    assert p9["affected_scope"] == "Entire village"

    p10 = extract_people_and_households("Around 20 to 30 people")
    assert p10["affected_people"]["count"] is None
    assert p10["affected_people"]["minimum"] == 20
    assert p10["affected_people"]["maximum"] == 30
    assert p10["affected_people"]["is_approximate"] is True
    assert p10["affected_people"]["display"] == "Approximately 20–30 people"

    p11 = extract_people_and_households("More than 100 people")
    assert p11["affected_people"]["count"] is None
    assert p11["affected_people"]["minimum"] == 100
    assert p11["affected_people"]["qualifier"] == "more_than"
    assert p11["affected_people"]["display"] == "More than 100 people"

    p12 = extract_people_and_households("I don't know")
    assert p12["affected_people"] is None
    assert p12["affected_households"] is None


def test_acceptance_scenarios_1_through_7(offline_client: TestClient) -> None:
    # Test 1: mixed Marathi + English
    t1 = extract_duration_and_households(
        "आमच्या area मध्ये last one week पासून पाणी येत नाही आणि जवळपास 50 लोकांना त्रास होत आहे."
    )
    assert t1["issue_duration"]["display"] == "7 days"
    assert t1["affected_people"]["display"] == "Approximately 50 people"

    # Test 2: Hindi month normalization
    t2 = extract_duration_and_households(
        "हमारे इलाके में पिछले एक महीने से बिजली की समस्या है और 100 लोग प्रभावित हैं।"
    )
    assert t2["issue_duration"]["display"] == "Approximately 30 days"
    assert t2["affected_people"]["display"] == "100 people"

    # Test 3: Household and population distinction
    t3 = extract_duration_and_households(
        "तीन दिवसांपासून पाणी येत नाही आणि 20 families affected आहेत."
    )
    assert t3["issue_duration"]["display"] == "3 days"
    assert t3["affected_people"] is None
    assert t3["affected_households"] == 20
    assert t3["affected_households_unit"] == "families"

    # Test 4: School grievance
    msg4 = "मुखेडच्या सरकारी शाळेतील classroom roof damage आहे. Two weeks पासून 150 students affected आहेत."
    t4 = extract_duration_and_households(msg4)
    assert t4["issue_duration"]["display"] == "14 days"
    assert t4["affected_people"]["display"] == "150 people"
    with get_session_factory()() as db:
        row, _, _ = match_category_master(db, "classroom roof damage in government school in Mukhed", msg4)
        assert row is not None
        assert row.category == "Education"

    # Test 5: Missing info
    t5 = extract_duration_and_households("आमच्या गावात रस्ता खराब आहे.")
    assert t5["issue_duration"] is None
    assert t5["affected_people"] is None
    assert t5["affected_households"] is None

    # Test 6: Correction strips negated old values
    t6 = extract_duration_and_households(
        "Actually three days नाही, one week झाले आणि 50 नाही 30 लोक आहेत."
    )
    assert t6["issue_duration"]["display"] == "7 days"
    assert t6["affected_people"]["display"] == "30 people"

    # Test 7: Approximate population range
    t7 = extract_duration_and_households(
        "Last two weeks पासून drainage problem आहे, around 50 to 70 people affected आहेत."
    )
    assert t7["issue_duration"]["display"] == "14 days"
    assert t7["affected_people"]["display"] == "Approximately 50–70 people"


def test_acceptance_8_priority_and_draft_correction_flow(offline_client: TestClient) -> None:
    hdrs = _register_citizen(offline_client, "draft.fields@test.local")

    # Initial report (3 days, 50 people)
    r1 = offline_client.post(
        "/api/chat/message",
        headers=hdrs,
        json={
            "text": "There is no water supply in CIDCO, Nanded for three days and 50 people affected.",
            "source_mode": "VOICE",
        },
    )
    assert r1.status_code == 200
    d1 = r1.json()["draft"]
    assert d1["issue_duration"]["display"] == "3 days"
    assert d1["affected_people"]["display"] == "50 people"
    draft_id = d1["draft_id"]

    # Correction on same draft ID (7 days, 30 people)
    r2 = offline_client.post(
        f"/api/drafts/{draft_id}/patch",
        headers=hdrs,
        json={"instruction": "Actually three days नाही, one week झाले आणि 50 नाही 30 लोक आहेत."},
    )
    assert r2.status_code == 200
    d2 = r2.json()["draft"]
    assert d2["draft_id"] == draft_id
    assert d2["issue_duration"]["display"] == "7 days"
    assert d2["affected_people"]["display"] == "30 people"
    assert len(d2["history"]) >= 2

    # Confirm draft -> submitted ticket keeps exact same priority
    c_res = offline_client.post(
        f"/api/drafts/{draft_id}/confirm",
        headers=hdrs,
        json={"submit_anyway": True, "expected_version": d2["version"]},
    )
    assert c_res.status_code == 200
    ticket = c_res.json()["ticket"]
    assert ticket["priority"] == d2["priority"]
    assert ticket["priority_score"] == d2["priority_score"]
    assert ticket["issue_duration"]["display"] == "7 days"
    assert ticket["affected_people"]["display"] == "30 people"
    assert ticket["affected_households"] is None
