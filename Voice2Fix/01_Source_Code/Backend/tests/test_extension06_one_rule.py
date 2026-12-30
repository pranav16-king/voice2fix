"""Extension 06: one configurable rule separates a burst of reports from a recurrence."""

from __future__ import annotations

from datetime import date

import pytest

from app.agents.predictive.hotspots import classify_episode_sequence
from app.core.config import Settings, get_settings


def _case(case_id, day):
    return {"case_id": case_id, "category_id": "C003", "submitted_date": day, "status": "OPEN"}


def test_the_configured_windows_change_the_verdict(monkeypatch: pytest.MonkeyPatch):
    cases = [_case("A", date(2026, 1, 1)), _case("B", date(2026, 1, 11))]
    assert classify_episode_sequence(cases)["independent_incidents"] == 2
    monkeypatch.setenv("HOTSPOT_BURST_WINDOW_DAYS", "14")
    get_settings.cache_clear()
    try:
        assert classify_episode_sequence(cases)["pattern_type"] == "SINGLE_INCIDENT_BURST"
    finally:
        get_settings.cache_clear()


def test_the_windows_must_be_in_order():
    with pytest.raises(ValueError):
        Settings(_env_file=None, hotspot_burst_window_days=30, hotspot_distinct_gap_days=7)
