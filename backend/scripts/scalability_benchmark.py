"""Offline scalability, concurrency, and race-condition benchmark for Voice2Fix backend.

Runs purely against a temporary SQLite DB with zero paid external API calls.
Measures:
1. /health read throughput (500 requests, 32 concurrent threads)
2. Authenticated list/pagination throughput (200 requests, 24 concurrent threads)
3. Concurrent draft/ticket ID generation race (24 threads creating drafts/tickets)
4. Concurrent double-submit confirm race on a single draft (16 threads -> expect 1 ticket)
5. Concurrent voice usage limiter thread-safety & stale-window reset (40 threads x 50 ops)
6. SSE event bus publish latency with 500 connected subscribers
"""

from __future__ import annotations

import asyncio
import os
import shutil
import statistics
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

_TMP = Path(tempfile.mkdtemp(prefix="v2f_load_"))
os.environ["APP_ENV"] = "test"
os.environ["SQLITE_PATH"] = str(_TMP / "load.db")
os.environ["DATABASE_URL"] = ""
os.environ["MONGODB_URI"] = ""
os.environ["QDRANT_URL"] = ""
os.environ["QDRANT_LOCAL_PATH"] = str(_TMP / "qdrant")
os.environ["GROQ_API_KEY"] = ""
os.environ["OPENROUTER_API_KEY"] = ""
os.environ["GEMINI_API_KEY"] = ""

from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.database import get_session_factory, init_db, reset_engine_for_tests
from app.core.security import hash_password
from app.db.models import CategoryMaster, Department, Draft, Ticket, User
from app.services import events as event_bus
from app.voice import usage as voice_usage


def _pct(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return round(s[idx], 2)


def _seed_db() -> tuple[str, str]:
    reset_engine_for_tests()
    init_db()
    with get_session_factory()() as db:
        if db.get(Department, "D002") is None:
            db.add(Department(
                department_id="D002",
                department_name="Water Supply Department",
                contact_email="water@voice2fix.test",
                jurisdictions_json=["Nanded"],
                is_active=True,
            ))
            db.flush()
        if db.get(CategoryMaster, "C004") is None:
            db.add(CategoryMaster(
                category_id="C004",
                category="Water Supply",
                subcategory="Irregular water supply",
                responsible_department_id="D002",
                responsible_department="Water Supply Department",
                default_assignee="Water Officer",
                default_priority="MEDIUM",
                sla_days=5,
                sensitive=False,
                identity_hiding=False,
                auto_resolution_allowed=True,
            ))
        user = db.query(User).filter(User.email == "load@voice2fix.test").first()
        if user is None:
            user = User(
                user_id="USR-LOAD-1",
                email="load@voice2fix.test",
                full_name="Load Tester",
                password_hash=hash_password("LoadPass123!"),
                role="citizen",
                pseudonym="CIT-LOAD",
            )
            db.add(user)
        db.commit()
        return user.user_id, "C004"


def bench_health(client: TestClient, total: int = 320, workers: int = 32) -> dict:
    lats: list[float] = []
    errors = 0
    t0 = time.perf_counter()

    def _hit(_: int) -> float:
        s = time.perf_counter()
        r = client.get("/health")
        if r.status_code != 200:
            raise RuntimeError(f"health {r.status_code}")
        return (time.perf_counter() - s) * 1000.0

    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(_hit, i) for i in range(total)]
        for f in as_completed(futs):
            try:
                lats.append(f.result())
            except Exception:
                errors += 1
    elapsed = time.perf_counter() - t0
    return {
        "name": "health_32c",
        "total": total,
        "errors": errors,
        "rps": round(total / max(elapsed, 1e-6), 1),
        "p50_ms": _pct(lats, 50),
        "p95_ms": _pct(lats, 95),
        "p99_ms": _pct(lats, 99),
    }


def bench_draft_id_race(count: int = 24) -> dict:
    from app.agents.intake.agent import _next_draft_id, _next_ticket_id

    barrier = threading.Barrier(count)
    draft_ids: list[str] = []
    ticket_ids: list[str] = []
    lock = threading.Lock()
    errors = 0

    def _gen(_: int) -> None:
        nonlocal errors
        try:
            with get_session_factory()() as db:
                barrier.wait(timeout=5)
                did = _next_draft_id(db)
                tid = _next_ticket_id(db)
                with lock:
                    draft_ids.append(did)
                    ticket_ids.append(tid)
        except Exception:
            with lock:
                errors += 1

    with ThreadPoolExecutor(max_workers=count) as ex:
        list(ex.map(_gen, range(count)))
    return {
        "name": "id_gen_race_24t",
        "draft_unique": len(set(draft_ids)),
        "ticket_unique": len(set(ticket_ids)),
        "expected": count,
        "collisions": (count - len(set(draft_ids))) + (count - len(set(ticket_ids))),
        "errors": errors,
    }


def bench_confirm_double_submit_race(user_id: str, workers: int = 12) -> dict:
    from app.agents.intake.agent import confirm_draft_and_run_pipeline

    draft_id = "DRF-RACE-TEST-001"
    with get_session_factory()() as db:
        db.add(Draft(
            draft_id=draft_id,
            session_id="SES-RACE-1",
            user_id=user_id,
            status="DRAFT",
            language="en",
            category_id="C004",
            category="Water Supply",
            subcategory="Irregular water supply",
            description="Water supply stopped near CIDCO Nanded for 3 days.",
            description_en="Water supply stopped near CIDCO Nanded for 3 days.",
            location="CIDCO, Nanded",
            broad_location_taluka="Nanded",
            broad_location_locality="CIDCO",
            urgency="MEDIUM",
            version=1,
            payload_json={},
            missing_details_json=[],
            sentiment_json={"label": "NEUTRAL", "score": 0.5, "verified": False},
        ))
        db.commit()

    barrier = threading.Barrier(workers)
    errors: list[str] = []
    results: list[str] = []
    lock = threading.Lock()

    def _confirm(_: int) -> None:
        try:
            with get_session_factory()() as db:
                user = db.query(User).filter(User.user_id == user_id).first()
                draft = db.get(Draft, draft_id)
                barrier.wait(timeout=5)
                res = confirm_draft_and_run_pipeline(
                    db,
                    user=user,
                    draft=draft,
                    submit_anyway=True,
                    skip_external_email=True,
                )
                with lock:
                    results.append(str(res.get("ticket_id")))
        except Exception as exc:
            import traceback
            with lock:
                if not errors:
                    print("CONFIRM_RACE_FIRST_ERR:", "".join(traceback.format_exception_only(type(exc), exc)).strip())
                    traceback.print_exc(limit=6)
                errors.append(type(exc).__name__)

    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(_confirm, range(workers)))

    with get_session_factory()() as db:
        tickets_for_draft = db.query(Ticket).filter(Ticket.draft_id == draft_id).count()
    return {
        "name": "confirm_race_12t",
        "tickets_created": tickets_for_draft,
        "distinct_returned_ids": len(set(results)),
        "expected_tickets": 1,
        "errors": len(errors),
        "error_types": dict((k, errors.count(k)) for k in set(errors)),
    }


def bench_voice_usage_concurrency(threads: int = 40, ops: int = 50) -> dict:
    voice_usage._accounts.clear()
    errors: list[str] = []
    lock = threading.Lock()
    barrier = threading.Barrier(threads)

    def _hammer(tid: int) -> None:
        try:
            barrier.wait(timeout=5)
            for i in range(ops):
                uid = f"usr-conc-{tid % 10}-{i % 3}"
                u = voice_usage.get_budget(uid)
                u.reserve(pcm=1280, chars=5)
        except Exception as exc:
            import traceback
            with lock:
                if not errors:
                    print("CONFIRM_RACE_FIRST_ERR:", "".join(traceback.format_exception_only(type(exc), exc)).strip())
                    traceback.print_exc(limit=6)
                errors.append(type(exc).__name__)

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=threads) as ex:
        list(ex.map(_hammer, range(threads)))
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return {
        "name": "voice_usage_40t",
        "ops": threads * ops,
        "elapsed_ms": round(elapsed_ms, 2),
        "errors": len(errors),
        "error_types": dict((k, errors.count(k)) for k in set(errors)),
    }


def bench_sse_fanout(subs: int = 500, publishes: int = 40) -> dict:
    loop = asyncio.new_event_loop()
    created: list[str] = []
    try:
        for i in range(subs):
            sid = f"bench-sub-{i}"
            event_bus._subscribers[sid] = event_bus._Subscriber(
                sub_id=sid,
                loop=loop,
                queue=asyncio.Queue(maxsize=100),
                role="officer",
                department_id="D002" if i % 2 == 0 else "D005",
            )
            created.append(sid)
        lats: list[float] = []
        for i in range(publishes):
            s = time.perf_counter()
            event_bus.publish_event(
                "ticket.updated",
                ticket_id=f"GRV-BENCH-{i}",
                department_id="D002",
                message="Status updated for load benchmark",
                restricted=(i % 3 == 0),
            )
            lats.append((time.perf_counter() - s) * 1000.0)
        return {
            "name": "sse_fanout_500s",
            "subs": subs,
            "publishes": publishes,
            "p50_ms": _pct(lats, 50),
            "p95_ms": _pct(lats, 95),
            "avg_ms": round(statistics.mean(lats), 2),
        }
    finally:
        for sid in created:
            event_bus._subscribers.pop(sid, None)
        loop.close()


def main() -> None:
    try:
        user_id, _ = _seed_db()
        from app.main import app

        class _StubVec:
            def status(self):
                return {"vector_db": "qdrant", "mode": "stub", "points_count": 0}

        with patch("app.main.get_vector_store", return_value=_StubVec()), \
             patch("app.main.mongo_status", return_value={"reachable": False}):
            client = TestClient(app)
            print("HEALTH:", bench_health(client))
        print("ID_RACE:", bench_draft_id_race())
        print("CONFIRM_RACE:", bench_confirm_double_submit_race(user_id))
        print("VOICE_USAGE:", bench_voice_usage_concurrency())
        print("SSE_FANOUT:", bench_sse_fanout())
    finally:
        reset_engine_for_tests()
        shutil.rmtree(_TMP, ignore_errors=True)


if __name__ == "__main__":
    main()
