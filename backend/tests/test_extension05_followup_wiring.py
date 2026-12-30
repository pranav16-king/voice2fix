"""Extension 05: the running worker must create, send and escalate citizen follow-ups."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import mongomock
import pytest

from app.core.config import get_settings
from app.core.database import get_session_factory, init_db, reset_engine_for_tests, session_scope
from app.core.mongo import get_mongo_database, set_mongo_database_for_tests
from app.db.models import Draft, Ticket, User
from app.services import reliability


@pytest.fixture()
def env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setitem(get_settings().model_config, "env_file", None)
    monkeypatch.setenv("MONGODB_URI", "")
    get_settings.cache_clear()
    reset_engine_for_tests()
    set_mongo_database_for_tests(mongomock.MongoClient()["followup_wiring"])
    init_db(force=True)
    old = datetime.now(timezone.utc) - timedelta(hours=2)
    with session_scope() as db:
        db.add(User(user_id="CIT", email="c@example.com", password_hash="x", role="citizen", full_name="Citizen"))
        db.add(Draft(draft_id="DRF-1", user_id="CIT", status="COLLECTING", description="Drain is blocked",
                     urgency="HIGH", updated_at=old, created_at=old))
        db.add(Ticket(ticket_id="GRV-1", user_id="CIT", status="RESOLVED_PENDING_CITIZEN", description="Pipe leak",
                      resolved_at=old, created_at=old))
    yield
    reset_engine_for_tests()
    get_settings.cache_clear()


def _tick(hours: float = 0) -> dict:
    with get_session_factory()() as db:
        return reliability.run_followup_cycle(db, now=datetime.now(timezone.utc) + timedelta(hours=hours))


def _followups() -> dict[str, dict]:
    return {d["question_id"]: d for d in get_mongo_database()["citizen_followups"].find({})}


def test_the_worker_tick_opens_one_followup_per_pending_question(env):
    assert _tick()["followups_created"] == 2
    assert _tick()["followups_created"] == 0
    assert set(_followups()) == {"draft:DRF-1:COLLECTING", "resolution:GRV-1:0"}


def test_silence_sends_bounded_reminders_then_asks_a_person_and_closes_nothing(env):
    _tick()
    sent = _tick(25)["reminders_sent"] + _tick(49)["reminders_sent"]
    assert sent == 4
    assert _tick(49)["reminders_sent"] == 0
    final = _tick(200)
    assert final["escalations_created"] >= 1 and final["auto_closed_tickets"] == 0
    assert {d["status"] for d in _followups().values()} == {"ESCALATED"}
    assert _tick(300)["escalations_created"] == 0
    assert get_mongo_database()["human_escalations"].count_documents({}) == 2
    with session_scope() as db:
        assert db.get(Ticket, "GRV-1").status == "RESOLVED_PENDING_CITIZEN"
        assert db.get(Draft, "DRF-1").status == "COLLECTING"


def test_acting_on_the_grievance_answers_the_followup(env):
    _tick()
    with session_scope() as db:
        db.get(Ticket, "GRV-1").status = "CLOSED"
        db.get(Draft, "DRF-1").status = "SUBMITTED"
    assert _tick(25) | {} and {d["status"] for d in _followups().values()} == {"ANSWERED"}


def test_the_background_worker_runs_the_cycle(env):
    from app.main import _SlaScanWorker

    _SlaScanWorker(interval_minutes=60)._run_once()
    assert len(_followups()) == 2
