"""Regression tests ensuring MongoQuery pushes sort/skip/limit down to MongoDB."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import mongomock

from app.core.audit import log_human_audit
from app.core.mongo_orm import MongoSession, desc
from app.db.models import AuditLog


class _RecordingCursor:
    def __init__(self, inner, log: dict):
        self._inner = inner
        self._log = log

    def sort(self, spec):
        self._log["sort"] = list(spec)
        self._inner = self._inner.sort(spec)
        return self

    def skip(self, n):
        self._log["skip"] = n
        self._inner = self._inner.skip(n)
        return self

    def limit(self, n):
        self._log["limit"] = n
        self._inner = self._inner.limit(n)
        return self

    def __iter__(self):
        return iter(self._inner)


class _RecordingCollection:
    def __init__(self, inner, log: list):
        self._inner = inner
        self._log = log

    def find(self, *args, **kwargs):
        entry: dict = {"filter": args[0] if args else {}}
        self._log.append(entry)
        return _RecordingCursor(self._inner.find(*args, **kwargs), entry)

    def __getattr__(self, name):
        return getattr(self._inner, name)


class _RecordingDB:
    def __init__(self, inner, log: dict):
        self._inner = inner
        self._log = log

    def __getitem__(self, name):
        return _RecordingCollection(self._inner[name], self._log.setdefault(name, []))


def test_audit_log_first_and_offset_push_down_sort_and_limit():
    raw_db = mongomock.MongoClient()["test_pushdown"]
    base = datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc)
    for i in range(5):
        raw_db["audit_log"].insert_one({
            "_id": f"AUD-{i}",
            "audit_id": f"AUD-{i}",
            "actor": "HUMAN",
            "actor_id": "USR-1",
            "action": "USER_LOGIN",
            "reasoning": f"ev {i}",
            "timestamp": base + timedelta(minutes=i),
            "created_at": base + timedelta(minutes=i),
            "prev_hash": "GENESIS",
            "entry_hash": f"HASH-{i}",
        })

    calls: dict = {}
    sess = MongoSession(_RecordingDB(raw_db, calls))
    latest = sess.query(AuditLog).order_by(desc(AuditLog.created_at), desc(AuditLog.audit_id)).first()
    assert latest is not None and latest.audit_id == "AUD-4"
    assert calls["audit_log"][-1]["sort"] == [("created_at", -1), ("audit_id", -1)]
    assert calls["audit_log"][-1]["limit"] == 1

    # Paginated offset/limit without pending writes pushes both skip and limit
    page = sess.query(AuditLog).order_by(desc(AuditLog.created_at), desc(AuditLog.audit_id)).offset(1).limit(2).all()
    assert [r.audit_id for r in page] == ["AUD-3", "AUD-2"]
    assert calls["audit_log"][-1]["skip"] == 1
    assert calls["audit_log"][-1]["limit"] == 2

    # limit(0) returns empty list instead of Mongo unlimited scan
    assert sess.query(AuditLog).limit(0).all() == []


def test_record_audit_chain_keeps_read_your_writes_with_pushdown():
    raw_db = mongomock.MongoClient()["test_pushdown_chain"]
    calls: dict = {}
    sess = MongoSession(_RecordingDB(raw_db, calls))
    a1 = log_human_audit(sess, actor_id="USR-1", action="STEP_1", reasoning="first", commit=False)
    a2 = log_human_audit(sess, actor_id="USR-1", action="STEP_2", reasoning="second", commit=False)
    assert a1.prev_hash == "GENESIS"
    assert a2.prev_hash == a1.entry_hash
    # Both audit lookups pushed limit=1 instead of scanning all records
    assert all(c.get("limit") == 1 for c in calls["audit_log"])
    sess.commit()

    # Simulate an in-session deleted PK and verify top-1 expands fetch_n to skip it cleanly
    sess._deleted_pks.setdefault("audit_log", set()).add(a2.audit_id)
    top = sess.query(AuditLog).order_by(desc(AuditLog.created_at), desc(AuditLog.audit_id)).first()
    assert top is not None and top.audit_id == a1.audit_id
    assert calls["audit_log"][-1]["limit"] == 2


def test_latest_by_returns_newest_per_ticket_via_aggregation():
    from app.db.models import RiskAssessment

    raw_db = mongomock.MongoClient()["test_latest_by"]
    base = datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc)
    for tid in ("GRV-1", "GRV-2"):
        for i in range(4):
            raw_db["risk_assessments"].insert_one({
                "_id": f"{tid}-{i}",
                "assessment_id": f"{tid}-{i}",
                "ticket_id": tid,
                "sla_breach_prob": 0.1 * (i + 1),
                "created_at": base + timedelta(minutes=i),
            })
    sess = MongoSession(raw_db)
    latest = sess.latest_by(RiskAssessment, "ticket_id", ["GRV-1", "GRV-2"], key_field="assessment_id")
    assert set(latest.keys()) == {"GRV-1", "GRV-2"}
    assert latest["GRV-1"].assessment_id == "GRV-1-3"
    assert latest["GRV-2"].assessment_id == "GRV-2-3"

    # Pending newer insert overlays cleanly
    newer = RiskAssessment(
        assessment_id="GRV-1-9",
        ticket_id="GRV-1",
        sla_breach_prob=0.95,
        created_at=base + timedelta(minutes=20),
    )
    sess.add(newer)
    latest2 = sess.latest_by(RiskAssessment, "ticket_id", ["GRV-1", "GRV-2"], key_field="assessment_id")
    assert latest2["GRV-1"].assessment_id == "GRV-1-9"
    assert latest2["GRV-2"].assessment_id == "GRV-2-3"
