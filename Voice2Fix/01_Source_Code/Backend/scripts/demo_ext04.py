"""Extension 04 demonstration: four scenarios through the real API, with synthetic photos.

Always uses a throwaway in-memory database, never the configured MongoDB.

    python -m scripts.demo_ext04            # serve on http://127.0.0.1:8000 with the scenarios already run
    python -m scripts.demo_ext04 --walk     # run the scenarios and print each step
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from datetime import date, datetime, timezone
from typing import Any

from scripts import demo_images as art

PASSWORD = "Demo@12345"
ROAD, LIGHT = "D021", "D005"
STAND, HOSPITAL = (19.1500, 77.3200), (19.1650, 77.3400)
PEOPLE = {"citizen": ("citizen", None), "road": ("department", ROAD), "power": ("department", LIGHT),
          "officer": ("officer", None), "senior": ("supervisor", None)}


def add_ticket(ticket_id: str, kind: str, point: tuple[float, float], text: str) -> None:
    from app.core.database import session_scope
    from app.db.models import Ticket

    category, sub, dept, name = (("C001", "Potholes / damaged roads", ROAD, "Road Maintenance") if kind == "road"
                                 else ("C009", "Streetlight not working", LIGHT, "Electricity"))
    with session_scope() as db:
        db.add(Ticket(ticket_id=ticket_id, draft_id=f"DRF-{ticket_id}", user_id="U-CITIZEN", department_id=dept,
                      department=name, category_id=category, category=name, subcategory=sub, status="ASSIGNED",
                      location="Main Bus Stand, Nanded" if point == STAND else "Government Hospital, Nanded",
                      latitude=point[0], longitude=point[1], description=text, description_scrubbed=text,
                      summary_en=text))


def seed() -> None:
    from app.core.database import init_db, session_scope
    from app.core.security import hash_password
    from app.db.models import Department, User

    init_db()
    with session_scope() as db:
        for dept, name in ((ROAD, "Road Maintenance"), (LIGHT, "Electricity")):
            if db.get(Department, dept) is None:
                db.add(Department(department_id=dept, department_name=name))
        for i, (name, (role, dept)) in enumerate(PEOPLE.items()):
            email, mobile = f"{name}@demo.example.com", f"900000002{i}"
            db.add(User(user_id=f"U-{name.upper()}", full_name=name.title(), email=email, normalized_email=email,
                        mobile_number=mobile, normalized_mobile=mobile, pseudonym=f"P-{i}", role=role,
                        department_id=dept, password_hash=hash_password(PASSWORD)))
    add_ticket("GRV-DEMO-001", "road", STAND, "Large pothole on the road near the main bus stand.")
    add_ticket("GRV-DEMO-002", "light", HOSPITAL, "Broken streetlight near the government hospital.")


class Api:
    def __init__(self, client: Any) -> None:
        self.client, self.tokens = client, {}

    def __call__(self, method: str, path: str, who: str, **kwargs: Any) -> tuple[int, Any]:
        if who not in self.tokens:
            login = self.client.post("/api/auth/login",
                                     json={"email": f"{who}@demo.example.com", "password": PASSWORD})
            self.tokens[who] = {"Authorization": "Bearer " + login.json()["access_token"]}
        res = self.client.request(method, path, headers=self.tokens[who], **kwargs)
        return res.status_code, res.json()

    def ok(self, method: str, path: str, who: str, code: int = 200, **kwargs: Any) -> Any:
        status, data = self(method, path, who, **kwargs)
        assert status == code, (method, path, who, status, data)
        return data


def complain_photo(api: Api, ticket_id: str, raw: bytes) -> None:
    api.ok("POST", f"/api/grievances/{ticket_id}/attachments", "citizen", 201,
           files={"file": ("complaint.jpg", raw, "image/jpeg")})


def submit(api: Api, ticket_id: str, who: str, before: bytes, after: bytes, point: tuple[float, float] | None) -> dict:
    form = {"description": "Repair carried out on site", "completion_date": date.today().isoformat()}
    if point:
        form.update(latitude=str(point[0]), longitude=str(point[1]))
    return api.ok("POST", f"/api/grievances/{ticket_id}/evidence", who, 201, data=form,
                  files={"before": ("before.jpg", before, "image/jpeg"), "after": ("after.jpg", after, "image/jpeg")})


def road_photos(point: tuple[float, float], place: int) -> tuple[bytes, bytes, bytes]:
    now = datetime.now(timezone.utc)
    return (art.jpeg(art.scene(place, shot=2, pothole=True)),
            art.jpeg(art.scene(place, shot=3, pothole=True), captured=now, gps=point),
            art.jpeg(art.scene(place, shot=1, patch=True), captured=now, gps=point))


def show(say: Callable[[str], None], case: dict) -> None:
    say(f"  {case['evidence_id']} -> {case['overall']}, review {case['review_status']}, "
        f"location {case['location']['status']}, time {case['timestamps']['status']}")
    for finding in case["findings"]:
        say(f"    {finding['category']:<10} {finding['message']}")


def walk(api: Api, say: Callable[[str], None] = print) -> None:
    from app.core.database import session_scope
    from app.services import response_requests

    say("Scenario 1: plausible repair (GRV-DEMO-001)")
    citizen, before, after = road_photos(STAND, 7)
    complain_photo(api, "GRV-DEMO-001", citizen)
    first = submit(api, "GRV-DEMO-001", "road", before, after, (19.1502, 77.3201))
    show(say, first)
    refused = api.ok("POST", "/api/grievances/GRV-DEMO-001/status", "officer", 403, json={"status": "RESOLVED"})
    say(f"  Resolving before review is refused: {refused['detail']}")

    say("Scenario 2: reused, cropped photo (GRV-DEMO-002)")
    reused = art.jpeg(art.scene(7, shot=1, patch=True).crop((100, 80, 720, 560)), quality=70)
    second = submit(api, "GRV-DEMO-002", "power", art.jpeg(art.scene(40, shot=1)), reused, None)
    show(say, second)
    api.ok("POST", f"/api/evidence/{second['evidence_id']}/review", "officer",
           json={"action": "request_more", "remarks": "Upload a fresh photo showing the streetlight and surroundings"})
    say("  Reviewer asked for a fresh photograph")

    say("Scenario 3: recurring issue at the main bus stand")
    api.ok("POST", f"/api/evidence/{first['evidence_id']}/review", "officer",
           json={"action": "approve", "remarks": "Compared both photos"})
    api.ok("POST", "/api/grievances/GRV-DEMO-001/status", "officer",
           json={"status": "RESOLVED", "resolution_text": "Pothole filled"})
    add_ticket("GRV-DEMO-003", "road", (19.1501, 77.3201), "The pothole near the bus stand has come back.")
    add_ticket("GRV-DEMO-004", "road", (19.1499, 77.3199), "Road broken again near the main bus stand.")
    issue = api.ok("GET", "/api/recurring-issues", "officer")["issues"][0]
    say(f"  {issue['issue_id']} {issue['kind']}: {issue['grievance_count']} grievances {issue['ticket_ids']}, "
        f"repair attempts {issue['repair_attempts']}, repeat failures {issue['repeat_failures']}")
    say(f"  {issue['observation']} {issue['recommendation']}")

    say("Scenario 4: missing reply")
    asked = api.ok("POST", "/api/response-requests", "officer", 201, json={
        "ticket_id": "GRV-DEMO-003", "assignee_id": "U-ROAD", "note": "Submit field verification"})
    for hours in (25, 32, 39, 46):  # test clock: the same check the worker runs, at later times
        with session_scope() as db:
            response_requests.process_due(db, now=datetime.fromisoformat(asked["created_at"]) + _hours(hours))
    api.ok("POST", f"/api/response-requests/{asked['request_id']}/respond", "road",
           json={"note": "Visited the site, evidence to follow"})
    final = next(r for r in api.ok("GET", "/api/response-requests", "officer")["requests"]
                 if r["request_id"] == asked["request_id"])
    for event in final["history"]:
        say(f"  {event['event']:<20} {event['detail']}")


def _hours(value: int) -> Any:
    from datetime import timedelta

    return timedelta(hours=value)


def _use_memory_database() -> None:
    import tempfile

    os.environ.update(AUTO_SEED_DATASETS="false", REDIS_ENABLED="false", GREEN_API_POLL_ENABLED="false",
                      BREVO_API_KEY="", GROQ_API_KEY="", OPENROUTER_API_KEY="", GEMINI_API_KEY="", QDRANT_URL="",
                      CLOUDINARY_URL="", CLOUDINARY_CLOUD_NAME="", CLOUDINARY_API_KEY="", CLOUDINARY_API_SECRET="")
    os.environ.setdefault("APP_ENV", "development")
    os.environ.setdefault("EVIDENCE_DEMO_ENABLED", "true")
    os.environ.setdefault("UPLOADS_DIR", tempfile.mkdtemp(prefix="v2f-ext04-"))
    import mongomock

    from app.core.config import Settings
    from app.core.mongo import set_mongo_database_for_tests

    Settings.model_config["env_file"] = None  # a demo must never pick up real keys or services

    set_mongo_database_for_tests(mongomock.MongoClient()["voice2fix_ext04_demo"])


def main() -> None:
    _use_memory_database()
    from fastapi.testclient import TestClient

    from app.main import app

    seed()
    walk(Api(TestClient(app)), print if "--walk" in sys.argv else lambda _line: None)
    if "--walk" in sys.argv:
        return
    import uvicorn

    print(f"Sign in as <name>@demo.example.com / {PASSWORD}; names: {', '.join(PEOPLE)}")
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", "8000")))


if __name__ == "__main__":
    main()
