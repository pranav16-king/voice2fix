"""Extension 03 demonstration: the two acceptance scenarios, run through the real API.

Always uses a throwaway in-memory database, never the configured MongoDB.

    python -m scripts.demo_ext03            # serve on http://127.0.0.1:8000 with the two grievances
    python -m scripts.demo_ext03 --walk     # run both scenarios and print each step
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from typing import Any

PASSWORD = "Demo@12345"
PIPE, LOOPED = "GRV-2026-001", "GRV-2026-002"
WATER, POWER, ROAD, WORKS = "D022", "D005", "D021", "D001"
PEOPLE = {  # name: (role, department)
    "citizen": ("citizen", None), "water": ("department", WATER), "power": ("department", POWER),
    "road": ("department", ROAD), "works": ("department", WORKS), "officer": ("officer", None), "senior": ("supervisor", None),
}
CATEGORIES = [  # id, category, subcategory, department, name, SLA days
    ("C003", "Water Supply", "Pipeline leakage", WATER, "Water Supply", 1),
    ("C009", "Street Lighting and Electricity", "Streetlight not working", POWER, "Electricity", 2),
    ("C001", "Roads and Infrastructure", "Potholes / damaged roads", ROAD, "Road Maintenance", 2),
    ("C002", "Roads and Infrastructure", "Footpath / sidewalk damage", WORKS, "Public Works", 3),
]
Call = Callable[..., tuple[int, dict[str, Any]]]  # call(method, path, who, body) -> (status, json)


def seed() -> None:
    from app.core.database import init_db, session_scope
    from app.core.security import hash_password
    from app.db.models import CategoryMaster, Department, Ticket, User

    init_db()
    with session_scope() as db:
        for cid, category, sub, dept, name, days in CATEGORIES:
            if db.get(Department, dept) is None:
                db.add(Department(department_id=dept, department_name=name))
            if db.get(CategoryMaster, cid) is None:
                db.add(CategoryMaster(category_id=cid, category=category, subcategory=sub, responsible_department_id=dept,
                                      responsible_department=name, sla_days=days))
        for i, (name, (role, dept)) in enumerate(PEOPLE.items()):
            email, mobile = f"{name}@demo.example.com", f"900000001{i}"
            db.add(User(user_id=f"U-{name.upper()}", full_name=f"{name.title()} Officer" if role != "citizen" else "Citizen",
                        email=email, normalized_email=email, mobile_number=mobile, normalized_mobile=mobile,
                        pseudonym=f"P-{i}", role=role, department_id=dept, password_hash=hash_password(PASSWORD)))
        for tid, dept, name, cid, text in [
            (PIPE, WATER, "Water Supply", "C003", "Burst pipeline damaged road and streetlight."),
            (LOOPED, WORKS, "Public Works", "C002", "Damaged public infrastructure requiring departmental action."),
        ]:
            db.add(Ticket(ticket_id=tid, draft_id=f"DRF-{tid}", user_id="U-CITIZEN", department_id=dept, department=name,
                          category_id=cid, status="ASSIGNED", description=text, description_scrubbed=text, summary_en=text))


def walk(call: Call, say: Callable[[str], None] = print) -> None:
    def ok(method: str, path: str, who: str, body: dict | None = None, code: int = 200) -> dict[str, Any]:
        status, data = call(method, path, who, body)
        assert status == code, (method, path, who, status, data)
        return data

    def view(tid: str) -> dict[str, Any]:
        return ok("GET", f"/api/grievances/{tid}/tasks", "officer")

    def show(tid: str) -> None:
        v = view(tid)
        say(f"  {tid} {v['overall_status']}: " + " | ".join(f"{t['task_id'][-2:]} {t['department']} {t['status']}" for t in v["tasks"]))

    def finish(who: str, task_id: str) -> None:
        ok("POST", f"/api/tasks/{task_id}/complete", who, {"note": "Work carried out on site"})
        ok("POST", f"/api/tasks/{task_id}/verify", "officer", {"approve": True, "note": "Checked"})

    say("Scenario 1: burst pipeline")
    ok("POST", f"/api/grievances/{PIPE}/tasks", "officer", {"tasks": [
        {"key": "a", "category_id": "C003", "title": "Repair the burst pipeline", "department_id": WATER, "priority": "HIGH"},
        {"key": "b", "category_id": "C009", "title": "Repair the damaged streetlight", "department_id": POWER, "priority": "MEDIUM"},
        {"key": "c", "category_id": "C001", "title": "Repair the damaged road", "department_id": ROAD, "priority": "HIGH",
         "depends_on": ["a"]},
    ]}, 201)
    pipe, light, road = (f"{PIPE}-T{n}" for n in (1, 2, 3))
    show(PIPE)
    refused = ok("POST", f"/api/tasks/{road}/status", "road", {"status": "IN_PROGRESS"}, 409)["detail"]
    say(f"  Road tries to start: {refused}")
    ok("POST", f"/api/tasks/{light}/status", "power", {"status": "IN_PROGRESS"})
    ok("POST", f"/api/tasks/{pipe}/complete", "water", {"note": "Pipe replaced and pressure tested"})
    say("  Water submits its work; Road stays blocked until it is verified")
    assert view(PIPE)["tasks"][2]["status"] == "BLOCKED"
    ok("POST", f"/api/tasks/{pipe}/verify", "officer", {"approve": True, "note": "Verified on site"})
    say("  Verified. Dependency satisfied. Road Maintenance task is now READY.")
    show(PIPE)
    finish("power", light)
    assert view(PIPE)["overall_status"] != "RESOLVED"
    say("  Electricity verified; grievance still open while the road is pending")
    finish("road", road)
    say("  All parts verified; the grievance waits for the Parent Department's consolidated approval")
    ok("POST", f"/api/parent-cases/{PIPE}/approve-closure", "senior",
       {"note": "Pipe, streetlight and road restored"})
    show(PIPE)

    say("Scenario 2: hand-off loop (A = Public Works, B = Road Maintenance)")
    ok("POST", f"/api/grievances/{LOOPED}/tasks", "officer", {"tasks": [
        {"category_id": "C002", "title": "Restore the damaged structure", "department_id": WORKS}]}, 201)
    task = f"{LOOPED}-T1"
    for who, to, receiver, reason in [("works", ROAD, "road", "Requires technical verification"),
                                      ("road", WORKS, "works", "Responsibility clarification required")]:
        record = ok("POST", f"/api/tasks/{task}/transfer", who, {"department_id": to, "reason": reason})["tasks"][0]["transfers"][-1]
        ok("POST", f"/api/transfers/{record['transfer_id']}/accept", receiver, {})
    refused = ok("POST", f"/api/tasks/{task}/transfer", "works", {"department_id": ROAD, "reason": "Sending it back again"}, 423)["detail"]
    locked = view(LOOPED)
    escalation = locked["escalations"][-1]
    say(f"  {refused}")
    say(f"  Pattern: {escalation['pattern']}; accountable: {escalation['accountable_officer']} ({escalation['current_department']})")
    base = f"/api/task-escalations/{escalation['escalation_id']}"
    ok("POST", f"{base}/approve", "officer", {"department_id": WORKS, "remarks": "Not mine to decide"}, 403)
    ok("POST", f"{base}/review", "senior", {})
    ok("POST", f"{base}/approve", "senior", {"department_id": "D999", "remarks": "No such department"}, 422)
    ok("POST", f"{base}/approve", "senior", {"department_id": ROAD, "remarks": "Road Maintenance owns the structure"})
    after = view(LOOPED)["tasks"][0]
    say(f"  Senior approved: now {after['department']}, accountable {after['owner_label']}, history {len(after['transfers'])} transfers")
    show(LOOPED)


def _use_memory_database() -> None:
    os.environ.update(AUTO_SEED_DATASETS="false", REDIS_ENABLED="false", GREEN_API_POLL_ENABLED="false",
                      BREVO_API_KEY="", GROQ_API_KEY="", OPENROUTER_API_KEY="", GEMINI_API_KEY="", QDRANT_URL="")
    os.environ.setdefault("APP_ENV", "development")
    import mongomock

    from app.core.config import Settings
    from app.core.mongo import set_mongo_database_for_tests

    Settings.model_config["env_file"] = None  # a demo must never pick up real keys or services

    set_mongo_database_for_tests(mongomock.MongoClient()["voice2fix_ext03_demo"])


def main() -> None:
    _use_memory_database()
    from app.main import app

    seed()
    if "--walk" in sys.argv:
        from fastapi.testclient import TestClient

        client, tokens = TestClient(app), {}

        def call(method: str, path: str, who: str, body: dict | None = None) -> tuple[int, dict]:
            if who not in tokens:
                login = client.post("/api/auth/login", json={"email": f"{who}@demo.example.com", "password": PASSWORD})
                tokens[who] = {"Authorization": "Bearer " + login.json()["access_token"]}
            res = client.request(method, path, headers=tokens[who], json=body)
            return res.status_code, res.json()

        walk(call)
        return
    import uvicorn

    print(f"Sign in as <name>@demo.example.com / {PASSWORD}; names: {', '.join(PEOPLE)}")
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", "8000")))


if __name__ == "__main__":
    main()
