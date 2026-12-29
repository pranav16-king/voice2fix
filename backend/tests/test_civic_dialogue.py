from datetime import datetime, timezone
from types import ModuleType, SimpleNamespace
import sys

import pytest

from app.whatsapp.civic_dialogue import (
    classify_request, filter_history, format_local_datetime, handle_civic_dialogue, local_day_count,
)


@pytest.mark.parametrize(("message", "kind", "ticket"), [
    ("What is the status of GRV-20261229-0001?", "status", "GRV-20261229-0001"),
    ("Show my overdue complaints", "history", None),
    ("माझ्या तक्रारी दाखवा", "history", None),
    ("GRV-20261229-0001 ची स्थिती काय?", "status", "GRV-20261229-0001"),
    ("Meri shikayat dikhao", "history", None),
    ("Reopen GRV-20261229-0001 because the drain is blocked", "dispute", "GRV-20261229-0001"),
    ("Confirm resolution GRV-20261229-0001", "resolve", "GRV-20261229-0001"),
    ("Rate GRV-20261229-0001 4", "feedback", "GRV-20261229-0001"),
    ("Escalate GRV-20261229-0001", "escalate", "GRV-20261229-0001"),
    ("Find a department for water", "department", None),
    ("Show nearby complaints", "nearby", None),
    ("STOP", "notifications", None),
    ("Change language to Marathi", "language", None),
    ("Track GRV-20261229-0001 and GRV-20261229-0002", "choose_ticket", None),
])
def test_explicit_requests(message, kind, ticket):
    request = classify_request(message)
    assert request is not None
    assert (request.kind, request.ticket_id) == (kind, ticket)


@pytest.mark.parametrize("message", [
    "There is a pothole near the bus stand",
    "कालपासून पाणी येत नाही",
    "No water in my street",
    "The water rate has increased",
    "The rate of leakage is increasing",
    "The feedback sensor on the signal is broken",
    "1",
    "yes",
    "GRV-20261229-0001",
])
def test_existing_intake_and_controls_are_not_intercepted(message):
    assert classify_request(message) is None


def test_overdue_is_distinct_from_age():
    now = datetime(2026, 12, 29, 12, tzinfo=timezone.utc)
    rows = [
        {"ticket_id": "a", "status": "IN_PROGRESS", "created_at": "2026-12-01T00:00:00Z", "sla_deadline": "2027-01-01T00:00:00Z"},
        {"ticket_id": "b", "status": "IN_PROGRESS", "created_at": "2026-12-28T00:00:00Z", "sla_deadline": "2026-12-29T10:00:00Z"},
        {"ticket_id": "c", "status": "CLOSED", "created_at": "2026-12-01T00:00:00Z", "sla_deadline": "2026-12-02T00:00:00Z"},
    ]
    assert [r["ticket_id"] for r in filter_history(rows, "my overdue complaints", now)] == ["b"]
    assert [r["ticket_id"] for r in filter_history(rows, "my open complaints older than 15 days", now)] == ["a"]


def test_local_calendar_day_and_invalid_date():
    now = datetime(2026, 12, 29, 20, tzinfo=timezone.utc)
    assert local_day_count("2026-12-29T19:00:00Z", now) == 0
    assert local_day_count("2026-12-29T10:00:00Z", now) == 1
    assert local_day_count("not a date", now) is None
    assert format_local_datetime("2026-12-29T19:00:00Z").startswith("30 Dec 2026, 12:30")
    assert format_local_datetime(None) == "—"


@pytest.fixture
def civic_env(monkeypatch):
    def module(name, **attributes):
        result = ModuleType(name)
        result.__dict__.update(attributes)
        monkeypatch.setitem(sys.modules, name, result)
        return result

    class Column:
        def __eq__(self, other):
            return other

        def desc(self):
            return self

    class Message:
        session_id = Column()
        sender = Column()
        created_at = Column()

    class Query:
        def filter(self, *args):
            return self

        def order_by(self, *args):
            return self

        def first(self):
            return SimpleNamespace(metadata_json=db.metadata)

    class Db:
        metadata = {}

        def query(self, model):
            return Query()

        def rollback(self):
            pass

    db = Db()
    calls = []
    row = {"ticket_id": "GRV-20261229-0001", "status": "RESOLVED_PENDING_CITIZEN",
           "category": "Water", "department": "Water Supply", "updated_at": "v1",
           "sla_deadline": "2026-12-30T10:00:00Z"}
    for name in ("app.db", "app.core", "app.api"):
        module(name).__path__ = []
    module("app.db.models", ChatSessionMessage=Message)
    module("app.core.multilingual", detect_language_with_confidence=lambda text, hint: ("en", 1.0))
    module("app.api.grievances",
           get_grievance=lambda **kwargs: {"ticket": dict(row)},
           dispute_resolution=lambda **kwargs: calls.append(("dispute", kwargs)) or {"ok": True},
           confirm_resolution=lambda **kwargs: calls.append(("resolve", kwargs)) or {"ok": True},
           DisputeRequest=lambda **kwargs: SimpleNamespace(**kwargs))
    return db, SimpleNamespace(user_id="citizen"), SimpleNamespace(session_id="session"), calls, row


def test_dispute_requires_preview_then_uses_existing_workflow(civic_env):
    db, user, session, calls, row = civic_env
    reply, meta = handle_civic_dialogue(db, user, session, "Reopen GRV-20261229-0001 because water is still off", "en")
    assert "CONFIRM ACTION" in reply
    assert not calls
    db.metadata = meta
    reply, _ = handle_civic_dialogue(db, user, session, "CONFIRM ACTION", "en")
    assert "reopened" in reply
    assert calls[0][0] == "dispute"
    assert calls[0][1]["ticket_id"] == "GRV-20261229-0001"
    assert calls[0][1]["body"].reason


def test_changed_case_requires_fresh_preview(civic_env):
    db, user, session, calls, row = civic_env
    _, db.metadata = handle_civic_dialogue(db, user, session, "Confirm resolution GRV-20261229-0001", "en")
    row["updated_at"] = "v2"
    reply, _ = handle_civic_dialogue(db, user, session, "CONFIRM ACTION", "en")
    assert "changed" in reply
    assert not calls


def test_cancel_does_not_apply_request(civic_env):
    db, user, session, calls, _ = civic_env
    _, db.metadata = handle_civic_dialogue(db, user, session, "Confirm resolution GRV-20261229-0001", "en")
    reply, meta = handle_civic_dialogue(db, user, session, "CANCEL ACTION", "en")
    assert "cancelled" in reply
    assert not meta
    assert not calls

