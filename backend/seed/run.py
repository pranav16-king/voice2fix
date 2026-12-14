"""Idempotent dataset and baseline account seeder for Voice2Fix Backend Core.

Usage:
    python -m seed.run --reference-data-only
    APP_ENV=test python -m seed.run --include-test-fixtures
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import logging
import math
import secrets
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from app.core.audit import log_human_audit
from app.core.config import get_settings
from app.core.database import (
    bulk_mirror_to_mongo,
    get_mongo_db,
    get_session_factory,
    init_db,
    mongo_status,
    sync_sqlite_to_mongo,
)
from app.core.redact import redact_text
from app.core.security import hash_password
from app.db.models import (
    CategoryMaster,
    DataAsset,
    Department,
    GrievanceHistory,
    PolicyConfig,
    User,
    WebhookTarget,
)
from app.services.vector import get_vector_store

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("seed.run")

_TRUE_TOKENS = frozenset({"TRUE", "T", "Y", "YES", "1"})


def _parse_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    return str(val or "").strip().upper() in _TRUE_TOKENS


def _parse_mdy_date(val: Any) -> date | None:
    if val is None or (isinstance(val, float) and math.isnan(val)):
        return None
    txt = str(val).strip()
    if not txt or txt.lower() == "nan":
        return None
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(txt, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Unrecognized date format: {txt!r}")


def _read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        return [
            {str(k): (v if v is not None else "") for k, v in row.items() if k is not None}
            for row in reader
        ]


def _parse_jurisdictions(mapping: str) -> list[str]:
    if not mapping:
        return []
    body = mapping.split(":", 1)[-1] if ":" in mapping else mapping
    return [part.strip() for part in body.split(";") if part.strip()]


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _build_department_doc(row: dict[str, str]) -> dict[str, Any]:
    dept_id = row["department_id"].strip()
    jurisdictions = _parse_jurisdictions(row["jurisdiction_mapping"].strip())
    return {
        "department_id": dept_id,
        "department_name": row["department_name"].strip(),
        "service_scope": row["service_scope"].strip(),
        "jurisdiction_type": row["jurisdiction_type"].strip(),
        "jurisdiction_mapping": row["jurisdiction_mapping"].strip(),
        "jurisdictions": jurisdictions,
        "contact_email": row["contact_email"].strip().lower(),
        "contact_channel": row["contact_channel"].strip(),
        "mock_webhook_id": row["mock_webhook_id"].strip(),
        "is_real_contact": _parse_bool(row["is_real_contact"]),
        "notes": row["notes"].strip(),
        "supervisor_id": f"SUP-{dept_id}",
        "working_hours": "09:30-18:00",
        "is_active": True,
    }


def _build_category_doc(row: dict[str, str]) -> dict[str, Any]:
    return {
        "category_id": row["category_id"].strip(),
        "category": row["category"].strip(),
        "subcategory": row["subcategory"].strip(),
        "responsible_department_id": row["responsible_department_id"].strip(),
        "responsible_department": row["responsible_department"].strip(),
        "default_assignee": row["default_assignee"].strip(),
        "sla_days": int(row["sla_days"]),
        "sensitive": _parse_bool(row["sensitive"]),
        "identity_hiding": _parse_bool(row["identity_hiding"]),
        "default_priority": row["default_priority"].strip().upper(),
        "auto_resolution_allowed": _parse_bool(row["auto_resolution_allowed"]),
        "policy_note": row["policy_note"].strip(),
        "master_version": 1,
    }


def _validate_master_csvs(
    rows_dept: list[dict[str, str]],
    rows_cat: list[dict[str, str]],
) -> None:
    dept_ids = {r["department_id"].strip() for r in rows_dept}
    missing_dept_refs = {r["responsible_department_id"].strip() for r in rows_cat} - dept_ids
    if missing_dept_refs:
        raise ValueError(f"Category master references unknown departments: {missing_dept_refs}")

    seen_pairs: set[tuple[str, str]] = set()
    for r in rows_cat:
        pair = (r["category"], r["subcategory"])
        if pair in seen_pairs:
            raise ValueError("Duplicate (category, subcategory) pair found in grievance_category_master.csv")
        seen_pairs.add(pair)
        if int(r["sla_days"]) <= 0:
            raise ValueError("Category master contains non-positive sla_days")


def sync_datasets_to_mongo(*, raise_on_unavailable: bool = True) -> dict[str, Any]:
    """Check MongoDB Atlas status and idempotently upsert departments, category_master, and all 800 CSV grievances."""
    settings = get_settings()
    dept_csv = settings.datasets_dir / "department_directory.csv"
    cat_csv = settings.datasets_dir / "grievance_category_master.csv"
    hist_csv = settings.datasets_dir / "mock_grievance_history.csv"
    for p in (dept_csv, cat_csv):
        if not p.is_file():
            raise FileNotFoundError(f"Required dataset CSV not found: {p}")

    rows_dept = _read_csv_rows(dept_csv)
    rows_cat = _read_csv_rows(cat_csv)
    rows_hist = _read_csv_rows(hist_csv) if hist_csv.is_file() else []
    _validate_master_csvs(rows_dept, rows_cat)

    status_info = mongo_status()
    mdb = get_mongo_db()
    if mdb is None:
        detail = status_info.get("error") or ""
        msg = (
            "MongoDB Atlas is not configured (set MONGODB_URI in backend/.env)."
            if not status_info.get("configured")
            else f"MongoDB Atlas is configured but unreachable ({detail or 'check Network Access IP allowlist, cluster state, or TLS'})."
        )
        if raise_on_unavailable:
            raise RuntimeError(msg)
        return {"synced": False, "reason": msg, "mongo_status": status_info}

    before_counts = {
        "departments": int(mdb["departments"].count_documents({})),
        "category_master": int(mdb["category_master"].count_documents({})),
        "grievance_history": int(mdb["grievance_history"].count_documents({})),
    }

    dept_docs = [_build_department_doc(r) for r in rows_dept]
    cat_docs = [_build_category_doc(r) for r in rows_cat]

    dept_res = bulk_mirror_to_mongo("departments", "department_id", dept_docs)
    cat_res = bulk_mirror_to_mongo("category_master", "category_id", cat_docs)

    hist_res = None
    if rows_hist:
        hist_docs = []
        for r in rows_hist:
            gid = r["grievance_id"].strip()
            taluka = r["broad_location_taluka"].strip()
            hist_docs.append(
                {
                    "grievance_id": gid,
                    "complaint_text": r["complaint_text"].strip(),
                    "category_id": r["category_id"].strip(),
                    "category": r["category"].strip(),
                    "subcategory": r["subcategory"].strip(),
                    "department_id": r["department_id"].strip(),
                    "broad_location_taluka": taluka,
                    "broad_location_locality": r["broad_location_locality"].strip(),
                    "location_id": f"TALUKA-{taluka.upper().replace(' ', '_')}" if taluka else "UNKNOWN",
                    "submission_date": r["submission_date"].strip(),
                    "resolution_date": r["resolution_date"].strip(),
                    "status": r["status"].strip(),
                    "resolution_text": r["resolution_text"].strip(),
                    "citizen_feedback": r["citizen_feedback"].strip(),
                    "priority": r["priority"].strip().upper(),
                    "sla_days": int(r["sla_days"]),
                    "sensitive": _parse_bool(r["sensitive"]),
                    "identity_hiding": _parse_bool(r["identity_hiding"]),
                    "resolution_actor": r["resolution_actor"].strip(),
                    "ai_auto_closed": _parse_bool(r["ai_auto_closed"]),
                    "data_origin": r["data_origin"].strip() or "SYNTHETIC_ARCHIVE",
                }
            )
        hist_res = bulk_mirror_to_mongo("grievance_history", "grievance_id", hist_docs)

    mdb["departments"].create_index("department_id", unique=True)
    mdb["category_master"].create_index("category_id", unique=True)
    mdb["category_master"].create_index("responsible_department_id")
    if rows_hist:
        mdb["grievance_history"].create_index("grievance_id", unique=True)
        mdb["grievance_history"].create_index("category_id")

    # Sync any live SQLite operational records (tickets, drafts, users, incidents) as well.
    db = get_session_factory()()
    try:
        full_sync = sync_sqlite_to_mongo(db)
    finally:
        db.close()

    result = {
        "synced": True,
        "database": settings.mongodb_db_name,
        "before_counts": before_counts,
        "departments": dept_res,
        "category_master": cat_res,
        "grievance_history": hist_res,
        "full_sync": full_sync.get("collections", {}),
    }
    logger.info("MongoDB Atlas complete dataset sync completed: %s", result)
    return result


def run_seed(
    *,
    reset: bool = False,
    skip_vectors: bool = False,
    reference_data_only: bool = False,
    include_test_fixtures: bool = False,
) -> dict[str, Any]:
    """Run idempotent CSV + RBAC user + PolicyConfig + Webhook + Qdrant seeding."""
    settings = get_settings()
    init_db()
    if reference_data_only and settings.app_env.strip().lower() == "production":
        raise RuntimeError("Synthetic reference data may only be imported outside production.")
    if include_test_fixtures and settings.app_env.strip().lower() != "test":
        raise RuntimeError("Fixture users, policies, and mock webhooks are restricted to APP_ENV=test.")

    datasets_dir = settings.datasets_dir
    provenance_note = datasets_dir / "README_dataset_notes.txt"
    if settings.app_env.strip().lower() == "production":
        if not provenance_note.is_file():
            raise RuntimeError(
                "Production dataset import requires a provenance document. Configure an approved real dataset first."
            )
        provenance = provenance_note.read_text(encoding="utf-8-sig").lower()
        if "synthetic" in provenance:
            raise RuntimeError(
                "Refusing to seed a dataset documented as synthetic in production. "
                "Configure an approved real dataset and its provenance documentation first."
            )
        if not any(line.strip() == "source_verified=true" for line in provenance.splitlines()):
            raise RuntimeError(
                "Production dataset import requires SOURCE_VERIFIED=true in the provenance document after source review."
            )
    cat_csv = datasets_dir / "grievance_category_master.csv"
    dept_csv = datasets_dir / "department_directory.csv"
    hist_csv = datasets_dir / "mock_grievance_history.csv"

    for p in (cat_csv, dept_csv, hist_csv):
        if not p.is_file():
            raise FileNotFoundError(f"Required dataset CSV not found: {p}")

    rows_dept = _read_csv_rows(dept_csv)
    rows_cat = _read_csv_rows(cat_csv)
    rows_hist = _read_csv_rows(hist_csv)

    dept_sha = _file_sha256(dept_csv)
    cat_sha = _file_sha256(cat_csv)
    hist_sha = _file_sha256(hist_csv)

    # Cross-asset validation
    dept_ids = {r["department_id"].strip() for r in rows_dept}
    cat_ids = {r["category_id"].strip() for r in rows_cat}
    _validate_master_csvs(rows_dept, rows_cat)

    factory = get_session_factory()
    db = factory()
    try:
        if reset:
            logger.info("Reset flag active: refreshing seeded master, history, and config rows.")
            db.query(GrievanceHistory).delete()
            db.query(CategoryMaster).delete()
            db.query(DataAsset).delete()
            db.commit()

        # 1. Seed Departments (20 rows)
        dept_count = 0
        for row in rows_dept:
            dept_id = row["department_id"].strip()
            jurisdictions = _parse_jurisdictions(row["jurisdiction_mapping"].strip())
            existing = db.get(Department, dept_id)
            if existing is None:
                existing = Department(
                    department_id=dept_id,
                    department_name=row["department_name"].strip(),
                    service_scope=row["service_scope"].strip(),
                    jurisdiction_type=row["jurisdiction_type"].strip(),
                    jurisdiction_mapping=row["jurisdiction_mapping"].strip(),
                    jurisdictions_json=jurisdictions,
                    contact_email=row["contact_email"].strip().lower(),
                    contact_channel=row["contact_channel"].strip(),
                    mock_webhook_id=row["mock_webhook_id"].strip(),
                    is_real_contact=_parse_bool(row["is_real_contact"]),
                    notes=row["notes"].strip(),
                    supervisor_id=f"SUP-{dept_id}",
                    is_active=True,
                )
                db.add(existing)
            else:
                existing.department_name = row["department_name"].strip()
                existing.service_scope = row["service_scope"].strip()
                existing.jurisdiction_type = row["jurisdiction_type"].strip()
                existing.jurisdiction_mapping = row["jurisdiction_mapping"].strip()
                existing.jurisdictions_json = jurisdictions
                existing.contact_channel = row["contact_channel"].strip()
                existing.mock_webhook_id = row["mock_webhook_id"].strip()
                existing.is_real_contact = _parse_bool(row["is_real_contact"])
                existing.notes = row["notes"].strip()
            dept_count += 1
        db.flush()

        # 2. Seed Category Master (30 rows)
        cat_count = 0
        sensitive_violations = 0
        for row in rows_cat:
            cid = row["category_id"].strip()
            sensitive = _parse_bool(row["sensitive"])
            identity_hiding = _parse_bool(row["identity_hiding"])
            auto_allowed = _parse_bool(row["auto_resolution_allowed"])
            if sensitive and auto_allowed:
                sensitive_violations += 1
            sla_days = int(row["sla_days"])
            existing_cat = db.get(CategoryMaster, cid)
            if existing_cat is None:
                existing_cat = CategoryMaster(
                    category_id=cid,
                    category=row["category"].strip(),
                    subcategory=row["subcategory"].strip(),
                    responsible_department_id=row["responsible_department_id"].strip(),
                    responsible_department=row["responsible_department"].strip(),
                    default_assignee=row["default_assignee"].strip(),
                    sla_days=sla_days,
                    sensitive=sensitive,
                    identity_hiding=identity_hiding,
                    default_priority=row["default_priority"].strip().upper(),
                    auto_resolution_allowed=auto_allowed,
                    policy_note=row["policy_note"].strip(),
                    master_version=1,
                )
                db.add(existing_cat)
            else:
                existing_cat.category = row["category"].strip()
                existing_cat.subcategory = row["subcategory"].strip()
                existing_cat.responsible_department_id = row["responsible_department_id"].strip()
                existing_cat.responsible_department = row["responsible_department"].strip()
                existing_cat.default_assignee = row["default_assignee"].strip()
                existing_cat.sla_days = sla_days
                existing_cat.sensitive = sensitive
                existing_cat.identity_hiding = identity_hiding
                existing_cat.default_priority = row["default_priority"].strip().upper()
                existing_cat.auto_resolution_allowed = auto_allowed
                existing_cat.policy_note = row["policy_note"].strip()
            cat_count += 1
        db.flush()

        # 3. Seed Grievance History (800 rows) & collect Qdrant docs
        hist_count = 0
        pii_scrubbed_total = 0
        negative_durations = 0
        unmapped_rows = 0
        per_category_counts: dict[str, int] = {}
        vector_records: list[dict[str, Any]] = []

        existing_history_ids = {
            r[0] for r in db.query(GrievanceHistory.grievance_id).all()
        }

        for row in rows_hist:
            gid = row["grievance_id"].strip()
            cid = row["category_id"].strip()
            did = row["department_id"].strip()
            is_unmapped = cid not in cat_ids or did not in dept_ids
            if is_unmapped:
                unmapped_rows += 1

            sub_date = _parse_mdy_date(row["submission_date"])
            res_date = _parse_mdy_date(row["resolution_date"])
            res_days: int | None = None
            if sub_date and res_date:
                diff = (res_date - sub_date).days
                if diff < 0:
                    negative_durations += 1
                else:
                    res_days = diff

            sla_days = int(row["sla_days"])
            breached = bool(res_days is not None and res_days > sla_days)
            raw_text = row["complaint_text"].strip()
            scrubbed, pii_n = redact_text(raw_text)
            pii_scrubbed_total += pii_n

            taluka = row["broad_location_taluka"].strip()
            locality = row["broad_location_locality"].strip()
            loc_id = f"TALUKA-{taluka.upper().replace(' ', '_')}" if taluka else "UNKNOWN"

            per_category_counts[cid] = per_category_counts.get(cid, 0) + 1

            payload_data = {
                "complaint_text": raw_text,
                "text_scrubbed": scrubbed,
                "description_en": scrubbed,
                "language": "en",
                "category_id": cid,
                "category": row["category"].strip(),
                "subcategory": row["subcategory"].strip(),
                "department_id": did,
                "broad_location_taluka": taluka,
                "broad_location_locality": locality,
                "location_id": loc_id,
                "submission_date": sub_date,
                "resolution_date": res_date,
                "resolution_days": res_days,
                "status": row["status"].strip(),
                "resolution_text": row["resolution_text"].strip(),
                "citizen_feedback": row["citizen_feedback"].strip(),
                "priority": row["priority"].strip().upper(),
                "sla_days": sla_days,
                "breached": breached,
                "sensitive": _parse_bool(row["sensitive"]),
                "identity_hiding": _parse_bool(row["identity_hiding"]),
                "resolution_actor": row["resolution_actor"].strip(),
                "ai_auto_closed": _parse_bool(row["ai_auto_closed"]),
                "data_origin": row["data_origin"].strip() or "SYNTHETIC_ARCHIVE",
                "unmapped": is_unmapped,
            }

            if gid not in existing_history_ids:
                db.add(GrievanceHistory(grievance_id=gid, **payload_data))
                existing_history_ids.add(gid)
            else:
                hist_obj = db.get(GrievanceHistory, gid)
                if hist_obj is not None:
                    for k, v in payload_data.items():
                        setattr(hist_obj, k, v)
            hist_count += 1

            vector_records.append(
                {
                    "case_id": gid,
                    "grievance_id": gid,
                    "source_type": "history",
                    "data_origin": payload_data["data_origin"],
                    "category_id": cid,
                    "category": payload_data["category"],
                    "subcategory": payload_data["subcategory"],
                    "department_id": did,
                    "broad_location_taluka": taluka,
                    "broad_location_locality": locality,
                    "location_id": loc_id,
                    "status": payload_data["status"],
                    "resolution_text": payload_data["resolution_text"],
                    "citizen_feedback": payload_data["citizen_feedback"],
                    "priority": payload_data["priority"],
                    "sla_days": sla_days,
                    "resolution_days": res_days,
                    "breached": breached,
                    "sensitive": payload_data["sensitive"],
                    "identity_hiding": payload_data["identity_hiding"],
                    "resolution_actor": payload_data["resolution_actor"],
                    "ai_auto_closed": payload_data["ai_auto_closed"],
                    "text_scrubbed": scrubbed,
                }
            )

        db.flush()

        # 4. Seed User Accounts (20 Departments + 4 Staff + 1 Sample Citizen)
        created_users = 0

        def _ensure_user(
            *,
            user_id: str,
            full_name: str,
            email: str,
            password: str,
            role: str,
            department_id: str | None = None,
            pseudonym: str,
            preferred_language: str = "en",
        ) -> None:
            nonlocal created_users
            if not include_test_fixtures:
                return
            norm_email = email.strip().lower()
            existing_u = (
                db.query(User)
                .filter((User.user_id == user_id) | (User.email == norm_email))
                .first()
            )
            if existing_u is not None:
                return
            db.add(
                User(
                    user_id=user_id,
                    full_name=full_name,
                    email=norm_email,
                    mobile_number=None,
                    password_hash=hash_password(password),
                    role=role,
                    department_id=department_id,
                    pseudonym=pseudonym,
                    preferred_language=preferred_language,
                    is_active=True,
                    email_verified=True,
                )
            )
            created_users += 1

        for row in rows_dept:
            did = row["department_id"].strip()
            dname = row["department_name"].strip()
            demail = row["contact_email"].strip().lower()
            _ensure_user(
                user_id=f"USR-DEPT-{did}",
                full_name=f"{dname} Desk",
                email=demail,
                password="Dept@1234",
                role="department",
                department_id=did,
                pseudonym=f"DEPT-{did}",
            )

        staff_accounts = [
            ("USR-STAFF-ADMIN", "Voice2Fix Administrator", "admin@voice2fix.gov", "Admin@1234", "admin", None, "STAFF-ADMIN"),
            ("USR-STAFF-OFFICER", "District Duty Officer", "officer@voice2fix.gov", "Officer@1234", "officer", "D001", "STAFF-OFFICER"),
            ("USR-STAFF-SENSITIVE", "Sensitive Cell Officer", "sensitive@voice2fix.gov", "Sensitive@1234", "sensitive_cell", "D017", "STAFF-SENSITIVE"),
            ("USR-STAFF-SUPERVISOR", "Grievance Supervisor", "supervisor@voice2fix.gov", "Supervisor@1234", "supervisor", "D020", "STAFF-SUPERVISOR"),
        ]
        for uid, fname, mail, pwd, role, did, pseudo in staff_accounts:
            _ensure_user(
                user_id=uid,
                full_name=fname,
                email=mail,
                password=pwd,
                role=role,
                department_id=did,
                pseudonym=pseudo,
            )

        _ensure_user(
            user_id="USR-CIT-PRIYA",
            full_name="Priya Deshmukh",
            email="priya@example.com",
            password="Citizen@1234",
            role="citizen",
            department_id=None,
            pseudonym="ANON-PRIYA01",
            preferred_language="mr",
        )

        # 5. Seed PolicyConfig default (v1)
        if include_test_fixtures and db.query(PolicyConfig).filter(PolicyConfig.version == 1).first() is None:
            db.add(
                PolicyConfig(
                    version=1,
                    auto_resolve_confidence_min=0.85,
                    human_review_confidence_below=0.60,
                    rag_min_top_similarity=0.78,
                    rag_min_supporting_cases=2,
                    rag_min_resolution_rate=0.70,
                    max_urgency_for_auto_resolve="MEDIUM",
                    auto_resolve_enabled=True,
                    reopen_sla_days=2,
                    config_json={
                        "sla_nudge_pct": 0.50,
                        "sla_supervisor_pct": 0.75,
                        "sla_escalation_pct": 0.90,
                        "dup_auto_link_threshold": 0.85,
                        "dup_suggest_threshold": 0.65,
                    },
                    updated_by="SYSTEM_SEED",
                )
            )

        # 6. Seed Default Webhook Target (WT-001)
        if include_test_fixtures and db.get(WebhookTarget, "WT-001") is None:
            db.add(
                WebhookTarget(
                    target_id="WT-001",
                    name="District Mock Department Hub",
                    department_id="D001",
                    url=f"{settings.public_base_url.rstrip('/')}/api/mock/dept/public-works",
                    secret=secrets.token_hex(24),
                    events_json=[
                        "workorder.created",
                        "ticket.resolved",
                        "ticket.auto_resolved",
                        "alert.escalated",
                        "ticket.reopened",
                    ],
                    mode="MOCK",
                    active=True,
                )
            )

        # 7. Record DataAsset manifests & quality reports
        now = datetime.now(timezone.utc)
        manifests = [
            (
                "departments",
                dept_csv.name,
                dept_sha,
                dept_count,
                {
                    "valid": True,
                    "rows": dept_count,
                    "distinct_talukas": len(_parse_jurisdictions(rows_dept[0]["jurisdiction_mapping"])) if rows_dept else 0,
                    "missing_emails": sum(1 for r in rows_dept if r["contact_email"].strip() == ""),
                },
            ),
            (
                "category_master",
                cat_csv.name,
                cat_sha,
                cat_count,
                {
                    "valid": sensitive_violations == 0,
                    "rows": cat_count,
                    "sensitive_categories": int(sum(_parse_bool(r["sensitive"]) for r in rows_cat)),
                    "identity_hiding_categories": int(sum(_parse_bool(r["identity_hiding"]) for r in rows_cat)),
                    "sensitive_auto_resolve_violations": sensitive_violations,
                },
            ),
            (
                "grievance_history",
                hist_csv.name,
                hist_sha,
                hist_count,
                {
                    "valid": unmapped_rows == 0 and negative_durations == 0,
                    "rows": hist_count,
                    "unmapped_rows": unmapped_rows,
                    "negative_durations": negative_durations,
                    "pii_scrubbed_matches": pii_scrubbed_total,
                    "per_category_counts": per_category_counts,
                },
            ),
        ]
        for name, fname, sha, rcount, qrep in manifests:
            existing_asset = db.get(DataAsset, name)
            if existing_asset is None:
                db.add(
                    DataAsset(
                        asset_name=name,
                        filename=fname,
                        sha256=sha,
                        row_count=rcount,
                        master_version=1,
                        quality_report_json=qrep,
                        loaded_at=now,
                    )
                )
            else:
                existing_asset.filename = fname
                existing_asset.sha256 = sha
                existing_asset.row_count = rcount
                existing_asset.quality_report_json = qrep
                existing_asset.loaded_at = now

        db.commit()

        # 8. Upsert 800 history rows into Qdrant grievances_v1
        qdrant_upserted = 0
        qdrant_mode = "skipped"
        qdrant_total = 0
        if not skip_vectors:
            vs = get_vector_store()
            qdrant_upserted = vs.upsert_grievances(vector_records, batch_size=128)
            vs_status = vs.status()
            qdrant_mode = str(vs_status["mode"])
            qdrant_total = int(vs_status["points_count"])

        # 8b. Mirror datasets + grievance_history into MongoDB Atlas whenever configured & reachable
        mongo_sync = (
            sync_datasets_to_mongo(raise_on_unavailable=False)
            if settings.mongodb_uri
            else {"synced": False, "reason": "MONGODB_URI not configured."}
        )

        # 9. Append immutable SYSTEM audit entry
        log_human_audit(
            db,
            actor="SYSTEM",
            actor_id="seed.run",
            action="SEED_COMPLETED",
            reasoning=(
                f"Seeded {dept_count} departments, {cat_count} categories, {hist_count} history cases, "
                f"{created_users} new users, Qdrant mode={qdrant_mode} points={qdrant_total}, "
                f"MongoDB synced={mongo_sync.get('synced', False)}."
            ),
            output_ref="data_assets",
            commit=True,
        )

        summary = {
            "departments": dept_count,
            "categories": cat_count,
            "grievance_history": hist_count,
            "users_total": db.query(User).count(),
            "users_created_now": created_users,
            "policy_config_versions": db.query(PolicyConfig).count(),
            "webhook_targets": db.query(WebhookTarget).count(),
            "qdrant_upserted": qdrant_upserted,
            "qdrant_total_points": qdrant_total,
            "qdrant_mode": qdrant_mode,
            "mongodb_synced": bool(mongo_sync.get("synced", False)),
            "mongodb_details": mongo_sync,
        }
        logger.info("Seed summary: %s", summary)
        return summary
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed Voice2Fix database and Qdrant vector store.")
    parser.add_argument("--reset", action="store_true", help="Clear seeded dataset rows before re-seeding.")
    parser.add_argument("--skip-vectors", action="store_true", help="Skip Qdrant vector indexing.")
    parser.add_argument(
        "--reference-data-only",
        action="store_true",
        help="Import documented synthetic catalog/history for non-production evaluation only; skip demo users, policies, webhooks, and MongoDB mirror.",
    )
    parser.add_argument(
        "--include-test-fixtures",
        action="store_true",
        help="Also provision fixture accounts, default test policy, and mock webhook; permitted only when APP_ENV=test.",
    )
    parser.add_argument(
        "--mongo-only",
        action="store_true",
        help="Check and upsert department_directory.csv and grievance_category_master.csv directly into MongoDB Atlas.",
    )
    args = parser.parse_args()
    if args.mongo_only and args.reference_data_only:
        parser.error("--mongo-only cannot be combined with --reference-data-only.")
    if args.mongo_only and args.include_test_fixtures:
        parser.error("--mongo-only cannot be combined with --include-test-fixtures.")
    if args.mongo_only:
        print(sync_datasets_to_mongo(raise_on_unavailable=True))
    else:
        run_seed(
            reset=args.reset,
            skip_vectors=args.skip_vectors,
            reference_data_only=args.reference_data_only,
            include_test_fixtures=args.include_test_fixtures,
        )


if __name__ == "__main__":
    main()
