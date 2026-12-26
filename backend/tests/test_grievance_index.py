"""Exercise real temporary mongomock and Qdrant stores, isolated from deployed data."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from threading import Event

import mongomock
import pytest

from app.agents.duplicate import agent as duplicate
from app.core.mongo_orm import MongoSession
from app.db.models import GrievanceHistory, Ticket
from app.services import grievance_index as index, vector


class _TestSessionFactory:
    def __init__(self, mdb):
        self._mdb = mdb

    def __call__(self):
        return MongoSession(self._mdb)

    @contextmanager
    def begin(self):
        with MongoSession(self._mdb) as db:
            yield db
            db.commit()


@pytest.fixture
def stores(tmp_path, monkeypatch):
    mdb = mongomock.MongoClient()["projection_test"]
    factory = _TestSessionFactory(mdb)
    settings = vector.get_settings().model_copy(update={
        "qdrant_url": None, "qdrant_api_key": None, "qdrant_local_path": tmp_path / "qdrant",
        "embed_provider": "hashed_384",
    })
    monkeypatch.setattr(vector, "get_settings", lambda: settings)
    store = vector.VectorStore()
    monkeypatch.setattr(index, "get_session_factory", lambda: factory)
    monkeypatch.setattr(index, "get_vector_store", lambda: store)
    monkeypatch.setattr(duplicate, "get_vector_store", lambda: store)
    yield factory, store
    store.close()


def ticket(key, age=0, message="Burst pipe by the school", **changes):
    now = datetime.now(timezone.utc)
    return Ticket(ticket_id=key, category="Water Supply", subcategory="Leak",
                  department="Water", department_id="W", category_id="C", user_id="test",
                  citizen_pseudonym="hidden", description=message, description_scrubbed=message,
                  location="Nanded", created_at=now - timedelta(minutes=age),
                  sla_deadline=now + timedelta(days=1), **changes)


def test_backfill_live_and_archive_and_dedup_outside_latest_40(stores, monkeypatch):
    factory, store = stores
    with factory.begin() as db:
        db.add(GrievanceHistory(grievance_id="archive", category="Water Supply", subcategory="Leak",
               category_id="C", department_id="W", location_id="A", broad_location_taluka="Nanded",
               broad_location_locality="West", complaint_text="original", description_en="private",
               text_scrubbed="Water leak", status="Resolved", sla_days=2))
        db.add_all([ticket("a",90), ticket("b"), ticket("private",restricted=True),
                    ticket("closed",status="CLOSED")])
        db.add_all([ticket(f"other-{i}", i+1, "Unrelated blocked drain") for i in range(43)])
    assert index.reconcile()["written"] == 48
    assert index.reconcile()["unchanged"] == 48
    with factory.begin() as db:
        query = db.get(Ticket,"b")
        matches, ids = duplicate._candidate_tickets(db,query)
        assert "a" in ids
        assert not {"b", "private", "closed", "archive"}.intersection(t.ticket_id for t in matches)
        points = store.get_client().retrieve(store.collection_name, ids=[store.point_id_for_case("private")])
        assert points[0].payload["text_scrubbed"] == ""
        assert "user_id" not in points[0].payload
        db.get(Ticket, "a").status = "CLOSED"
    assert index.reconcile()["written"] == 1
    with factory() as db:
        def offline(*args, **kwargs):
            raise TimeoutError()
        monkeypatch.setattr(store, "search", offline)
        matches, ids = duplicate._candidate_tickets(db,db.get(Ticket,"b"))
        assert len(matches) == 43 and not ids


def test_worker_uses_only_committed_changes(stores, monkeypatch):
    factory, _ = stores
    indexed = Event()
    original = index.reconcile

    def watch(**kwargs):
        result = original(**kwargs)
        if result["written"]:
            indexed.set()
        return result

    monkeypatch.setattr(index, "reconcile", watch)
    worker = index.IndexWorker()
    worker.start()
    try:
        with factory() as db:
            db.add(ticket("aborted"))
            db.flush()
            db.rollback()
        with factory.begin() as db:
            db.add(ticket("accepted"))
        assert indexed.wait(12)
    finally:
        worker.close()
    assert original()["unchanged"] == 2

