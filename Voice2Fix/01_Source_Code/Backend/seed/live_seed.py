"""Idempotent live grievance pipeline seeder (runs 3 realistic civic cases through all 6 agents)."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from app.core.mongo_orm import Session

from app.agents import intake, predictive
from app.core.config import get_settings
from app.core.database import get_session_factory, init_db
from app.core.security import hash_password
from app.db.models import CategoryMaster, Ticket, User

logger = logging.getLogger("seed.live_seed")


def _ensure_demo_citizens(db: Session) -> tuple[User, User]:
    priya = db.query(User).filter(User.user_id == "USR-CIT-PRIYA").first()
    if priya is None:
        priya = User(
            user_id="USR-CIT-PRIYA",
            full_name="Priya Deshmukh",
            email="priya@example.com",
            mobile_number="9876543210",
            password_hash=hash_password("Citizen@1234"),
            role="citizen",
            pseudonym="ANON-PRIYA01",
            preferred_language="mr",
            is_active=True,
            email_verified=True,
        )
        db.add(priya)
        db.flush()

    rahul = db.query(User).filter(User.user_id == "USR-CIT-RAHUL").first()
    if rahul is None:
        rahul = User(
            user_id="USR-CIT-RAHUL",
            full_name="Rahul Jadhav",
            email="rahul@example.invalid",
            mobile_number="9876543211",
            password_hash=hash_password("Citizen@1234"),
            role="citizen",
            pseudonym="ANON-RAHUL02",
            preferred_language="en",
            is_active=True,
            email_verified=True,
        )
        db.add(rahul)
        db.flush()

    return priya, rahul


def seed_live_grievances(db: Session | None = None) -> dict[str, Any]:
    """Populate initial live grievances through the real 6-agent pipeline if tickets table is empty."""
    if get_settings().app_env.strip().lower() != "test":
        raise RuntimeError("This fixture seeder creates fictional people and tickets and is available only in APP_ENV=test.")
    owns_session = db is None
    if db is None:
        init_db()
        db = get_session_factory()()

    try:
        if db.query(Ticket).count() > 0:
            return {"skipped": True, "reason": "tickets table already populated"}

        if db.query(CategoryMaster).count() == 0:
            return {"skipped": True, "reason": "category_master not seeded yet"}

        priya, rahul = _ensure_demo_citizens(db)

        # 1. Routine Pothole C001 (D001 - Public Works) in Marathi
        d1_res = intake.process_intake_message(
            db,
            user=priya,
            text="विष्णुपुरी गेट २ जवळच्या मुख्य रस्त्यावर खूप खोल खड्डे आहेत, रात्री दुचाकी घसरत आहेत.",
            language_hint="mr",
            source_mode="VOICE",
        )
        from app.db.models import Draft

        draft1 = db.get(Draft, d1_res["draft"]["draft_id"])
        assert draft1 is not None
        t1_res = intake.confirm_draft_and_run_pipeline(
            db, user=priya, draft=draft1, submit_anyway=True, skip_external_email=True
        )

        # 2. Sensitive Child Protection Concern C018 (D018 - District Child Protection Unit)
        d2_res = intake.process_intake_message(
            db,
            user=rahul,
            text="Urgent child safety and protection concern near Itwara railway crossing, minor child seen working late hours and distressed.",
            language_hint="en",
            source_mode="TEXT",
        )
        draft2 = db.get(Draft, d2_res["draft"]["draft_id"])
        assert draft2 is not None
        t2_res = intake.confirm_draft_and_run_pipeline(
            db, user=rahul, draft=draft2, submit_anyway=True, skip_external_email=True
        )

        # 3a & 3b. Water Leak Cluster C003 (D002 - Water Supply) in Shivaji Nagar Ward 5
        d3a_res = intake.process_intake_message(
            db,
            user=priya,
            text="Shivaji Nagar Ward 5 main water supply pipeline leaking heavily near market road since morning.",
            language_hint="en",
            source_mode="TEXT",
        )
        draft3a = db.get(Draft, d3a_res["draft"]["draft_id"])
        assert draft3a is not None
        t3a_res = intake.confirm_draft_and_run_pipeline(
            db, user=priya, draft=draft3a, submit_anyway=True, skip_external_email=True
        )

        d3b_res = intake.process_intake_message(
            db,
            user=rahul,
            text="Shivaji Nagar Ward 5 market road pipeline leakage wasting drinking water heavily.",
            language_hint="en",
            source_mode="TEXT",
        )
        draft3b = db.get(Draft, d3b_res["draft"]["draft_id"])
        assert draft3b is not None
        t3b_res = intake.confirm_draft_and_run_pipeline(
            db, user=rahul, draft=draft3b, submit_anyway=True, skip_external_email=True
        )

        # Backdate 3a slightly (~78% of 3-day SLA) so Predictive SLA triggers a realistic pre-breach L2 alert
        t3a = db.get(Ticket, t3a_res["ticket_id"])
        if t3a is not None:
            t3a.created_at = datetime.now(timezone.utc) - timedelta(hours=56)
            t3a.sla_deadline = t3a.created_at + timedelta(days=t3a.sla_days)
            db.flush()

        scan_res = predictive.run_predictive_scan(db)
        insights = predictive.generate_bottleneck_insights(db, persist=True)
        db.commit()

        summary = {
            "skipped": False,
            "tickets_created": [
                t1_res["ticket_id"],
                t2_res["ticket_id"],
                t3a_res["ticket_id"],
                t3b_res["ticket_id"],
            ],
            "cluster_incident_id": t3b_res["incident_id"],
            "alerts_created": scan_res["alerts_created"],
            "insights_generated": len(insights),
        }
        logger.info("Live seed completed: %s", summary)
        return summary
    finally:
        if owns_session:
            db.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(seed_live_grievances())
