"""Rebuildable Qdrant projection of committed MongoDB Atlas documents. Never reseed or truncate."""
from __future__ import annotations

import logging
import os
from threading import Event, Thread
from typing import Any

from app.agents.rag.agent import ticket_record
from app.core.audit import compute_input_hash
from app.core.database import get_session_factory
from app.core.mongo_orm import register_commit_hook, register_flush_hook, unregister_commit_hook, unregister_flush_hook
from app.db.models import Attachment, GrievanceHistory, Ticket
from app.services.vector import get_embedding_version, get_vector_store

log = logging.getLogger(__name__)


def history_record(row: GrievanceHistory) -> dict[str, Any]:
    # Explicit allowlist. No original complaint, contact details or user objects.
    from app.agents.predictive.stats import normalize_locality

    record = {field: getattr(row, field) for field in (
        "grievance_id", "data_origin", "category_id", "category", "subcategory",
        "department_id", "broad_location_taluka", "broad_location_locality", "location_id",
        "language", "status", "resolution_text", "citizen_feedback", "priority", "sla_days",
        "resolution_days", "breached", "sensitive", "identity_hiding", "resolution_actor",
        "ai_auto_closed", "text_scrubbed",
    )}
    locality = (row.broad_location_locality or "").strip()
    return dict(
        record,
        case_id=row.grievance_id,
        source_type="history",
        taluka=(row.broad_location_taluka or "").strip(),
        locality=locality,
        normalized_locality=normalize_locality(locality),
        resolution_duration_days=row.resolution_days,
        sla_breached=bool(row.breached),
        submission_date=row.submission_date.isoformat() if row.submission_date else None,
        resolution_date=row.resolution_date.isoformat() if row.resolution_date else None,
        restricted=bool(row.sensitive or row.identity_hiding),
        submitted_at=row.submission_date.isoformat() if row.submission_date else None,
        embedding_version=get_embedding_version(),
    )


def reconcile(*, history: bool = True, stop: Event | None = None, seed_missing_sql: bool = False) -> dict[str, Any]:
    """Compare stable point IDs and content revisions in small, restartable batches.

    Reuses the active VectorStore instance so local Qdrant never hits dual-lock errors.
    """
    from app.services.dataset_rag import ensure_reference_sql_seeded, reconcile_taxonomy_collections

    store = get_vector_store()
    if history:
        with get_session_factory()() as seed_db:
            if seed_missing_sql:
                ensure_reference_sql_seeded(seed_db)
            taxonomy = reconcile_taxonomy_collections(seed_db, store=store)
    else:
        taxonomy = {}

    name = store.ensure_collection()
    client = store.get_client()
    result = dict(mode=store.mode, live=0, history=0, written=0, unchanged=0, taxonomy=taxonomy)
    sources = [(Ticket, Ticket.ticket_id, "live")]
    if history:
        sources.append((GrievanceHistory, GrievanceHistory.grievance_id, "history"))
    for model, key, source in sources:
        last = None
        while stop is None or not stop.is_set():
            with get_session_factory()() as db:
                query = db.query(model).order_by(key)
                if last is not None:
                    query = query.filter(key > last)
                rows = query.limit(96).all()
                if not rows:
                    break
                last = getattr(rows[-1], key.key)
                records = [ticket_record(db, row) if source == "live" else history_record(row)
                           for row in rows]
            # End the read transaction before any network I/O.
            result[source] += len(records)
            points = client.retrieve(
                collection_name=name, ids=[store.point_id_for_case(r["case_id"]) for r in records],
                with_payload=["case_id", "index_revision"], with_vectors=False,
            )
            revisions = {str(p.id): (p.payload or {}).get("index_revision") for p in points}
            pending = []
            for record in records:
                revision = compute_input_hash(["grievance-v3", store.embedding_version, record])
                if revisions.get(store.point_id_for_case(record["case_id"])) == revision:
                    result["unchanged"] += 1
                else:
                    pending.append(dict(record, index_revision=revision))
            if pending:
                result["written"] += store.upsert_grievances(pending)
    return result


class IndexWorker:
    """Wake after commit, retry outages, and repair missed writes after a restart."""

    def __init__(self):
        self.stop = Event()
        self.wake = Event()
        self.archive = Event()
        self.thread = Thread(target=self._run, daemon=True, name="grievance-index")

    def _flushed(self, db):
        for item in list(db.new) + list(db.dirty):
            if isinstance(item, GrievanceHistory):
                db.info["archive_changed"] = True
            if isinstance(item, (Ticket, Attachment, GrievanceHistory)):
                db.info["index_changed"] = True

    def _committed(self, db):
        if db.info.pop("archive_changed", False):
            self.archive.set()
        if db.info.pop("index_changed", False):
            self.wake.set()

    def _run(self):
        full = True
        while not self.stop.is_set():
            try:
                auto_seed = os.getenv("AUTO_SEED_DATASETS", "").strip().lower() in ("1", "true", "yes")
                changes = reconcile(history=full, stop=self.stop, seed_missing_sql=auto_seed)
                if changes["written"]:
                    log.info("Grievance index updated %s", changes)
                    # Continuously fold newly committed live/archive grievances into Agent 05 stats
                    try:
                        from app.agents.predictive.stats import (
                            get_historical_profiles,
                            invalidate_prediction_cache,
                        )

                        invalidate_prediction_cache()
                        with get_session_factory()() as db:
                            get_historical_profiles(db, include_live=True, force_refresh=True)
                    except Exception as p_err:
                        log.warning("Prediction cache refresh deferred (%s)", type(p_err).__name__)
                delay = 600
            except Exception as error:
                log.warning("Grievance index retry pending (%s)", type(error).__name__)
                delay = 60
            signalled = self.wake.wait(delay)
            self.wake.clear()
            full = not signalled or self.archive.is_set() or delay == 60
            self.archive.clear()

    def start(self):
        register_flush_hook(self._flushed)
        register_commit_hook(self._committed)
        self.thread.start()

    def close(self):
        self.stop.set()
        self.wake.set()
        unregister_flush_hook(self._flushed)
        unregister_commit_hook(self._committed)
        self.thread.join(timeout=6)


if __name__ == "__main__":
    from app.core.database import init_db

    init_db()
    print(reconcile())

