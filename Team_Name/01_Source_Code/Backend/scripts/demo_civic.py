"""Civic Impact demonstration on a throwaway in-memory database, never the configured MongoDB.

    python -m scripts.demo_civic            # serve on http://127.0.0.1:8000
    python -m scripts.demo_civic --walk     # print the ranking and the reasons

The complaints are made up. Their severity, urgency and household figures come from the same
priority engine that real intake uses; no factor or score is typed in by hand.
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone

from scripts.demo_ext04 import PASSWORD, Api, _use_memory_database

PEOPLE = {"officer": ("officer", None), "senior": ("supervisor", None), "cell": ("sensitive_cell", None),
          "road": ("department", "road"), "water": ("department", "water"), "citizen": ("citizen", None)}


def seed() -> None:
    from app.core.database import init_db, session_scope
    from app.core.priority import compute_priority
    from app.core.security import hash_password
    from app.db.models import CategoryMaster, Department, Incident, IncidentMember, Ticket, User
    from app.services.dataset_rag import ensure_reference_sql_seeded

    init_db()
    now = datetime.now(timezone.utc)
    with session_scope() as db:
        ensure_reference_sql_seeded(db)
        depts = {"road": db.get(CategoryMaster, "C001").responsible_department_id,
                 "water": db.get(CategoryMaster, "C003").responsible_department_id}
        for i, (name, (role, dept)) in enumerate(PEOPLE.items()):
            email, mobile = f"{name}@demo.example.com", f"900000003{i}"
            db.add(User(user_id=f"U-{name.upper()}", full_name=name.title(), email=email, normalized_email=email,
                        mobile_number=mobile, normalized_mobile=mobile, pseudonym=f"P-{i}", role=role,
                        department_id=depts.get(dept), password_hash=hash_password(PASSWORD)))

    def ticket(db, ticket_id: str, category_id: str, locality: str, text: str, *, reporter: str = "U-CITIZEN",
               age_days: float = 1, **extra) -> Ticket:
        master = db.get(CategoryMaster, category_id)
        result = compute_priority(master_row=master, urgency=None, text_en=text)
        department = db.get(Department, master.responsible_department_id)
        row = Ticket(
            ticket_id=ticket_id, draft_id=f"DRF-{ticket_id}", user_id=reporter, category_id=category_id,
            category=master.category, subcategory=master.subcategory, department_id=master.responsible_department_id,
            department=department.department_name if department else "", status=extra.pop("status", "ASSIGNED"),
            description=text, description_scrubbed=text, summary_en=text, broad_location_locality=locality,
            broad_location_taluka="Nanded", priority_factors_json=result["factors"], priority_band=result["band"],
            analysis_snapshot_json={"structured_facts": {k: result[k] for k in (
                "affected_households", "affected_people", "affected_scope_tier")}},
            created_at=now - timedelta(days=age_days), sensitive=bool(master.sensitive),
            identity_hiding=bool(master.identity_hiding), **extra)
        db.add(row)
        return row

    def incident(db, incident_id: str, rows: list[Ticket]) -> None:
        head = rows[0]
        db.add(Incident(incident_id=incident_id, root_ticket_id=head.ticket_id, category_id=head.category_id,
                        category=head.category, department_id=head.department_id, department=head.department,
                        location_label=head.broad_location_locality, member_count=len(rows)))
        for row in rows:
            row.incident_id = incident_id
            db.add(IncidentMember(incident_id=incident_id, ticket_id=row.ticket_id, is_active=True))

    with session_scope() as db:
        incident(db, "INC-DEMO-WATER", [ticket(
            db, "GRV-CIV-101", "C003", "Shivaji Nagar", "No water supply for three days. 120 households near the "
            "government hospital are affected and the main pipeline is still leaking continuously.",
            sla_deadline=now + timedelta(hours=6))])
        incident(db, "INC-DEMO-ROAD", [ticket(
            db, f"GRV-CIV-20{n}", "C001", "Vazirabad", "Road surface is damaged with a small pothole.",
            reporter=f"U-REPORTER-{n}") for n in range(1, 6)])
        ticket(db, "GRV-CIV-301", "C006", "Taroda", "Open drain with a collapsed cover beside the school.")
        ticket(db, "GRV-CIV-401", "C009", "Itwara", "Streetlight is not working.", age_days=40,
               status="RESOLVED", resolved_at=now - timedelta(days=30))
        ticket(db, "GRV-CIV-402", "C009", "Itwara", "The streetlight near the school has stopped working again.")
        ticket(db, "GRV-CIV-501", "C005", "Kautha", "Dirty contaminated drinking water from the tap.")


def walk(api: Api, say=print) -> None:
    listed = api.ok("GET", "/api/civic/incidents", "officer")
    for rank, item in enumerate(listed["incidents"], 1):
        say(f"{rank}. {item['incident_id']:<16} {item['score']!s:<5} {item['band']:<8} {item['state']:<12} "
            f"{item['complaint_count']} complaint(s)  {item['category']} / {item['locality']}")
        say(f"     {item['calculation']}")
        for alert in item["alerts"]:
            say(f"     ! {alert['code']}: {alert['reason']}")
    say(f"Overview: {api.ok('GET', '/api/civic/overview', 'officer')}")


def main() -> None:
    os.environ.setdefault("APP_ENV", "development")
    _use_memory_database()
    from fastapi.testclient import TestClient

    from app.main import app

    seed()
    if "--walk" in sys.argv:
        walk(Api(TestClient(app)))
        return
    import uvicorn

    print(f"Sign in as <name>@demo.example.com / {PASSWORD}; names: {', '.join(PEOPLE)}")
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", "8000")))


if __name__ == "__main__":
    main()
