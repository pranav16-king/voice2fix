"""Idempotent dataset bootstrap (SQL + Qdrant collections) and vector-RAG taxonomy matcher.

Ensures ALL datasets under docs/datasets/ are represented in Qdrant:
  - departments_v1     (20 rows from department_directory.csv / Department)
  - category_master_v1 (30 rows from grievance_category_master.csv / CategoryMaster)
  - grievances_v1      (800 rows from mock_grievance_history.csv / GrievanceHistory + live tickets)

Provides deterministic multi-collection RAG category/subcategory retrieval so new
grievances match canonical CategoryMaster leaves accurately even when an LLM returns
'Other'/'Needs Review' or omits category_id.
"""

from __future__ import annotations

import logging
import math
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from app.core.mongo_orm import Session

from app.core.audit import compute_input_hash
from app.core.config import get_settings
from app.core.nlp import _CATEGORY_KEYWORDS, match_category_master
from app.core.redact import redact_text
from app.db.models import CategoryMaster, DataAsset, Department, GrievanceHistory
from app.services.vector import get_embedding_version, get_vector_store

logger = logging.getLogger(__name__)

DEPARTMENTS_COLLECTION = "departments_v1"
CATEGORY_MASTER_COLLECTION = "category_master_v1"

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
    return None


def _parse_jurisdictions(mapping: str) -> list[str]:
    if not mapping:
        return []
    body = mapping.split(":", 1)[-1] if ":" in mapping else mapping
    return [part.strip() for part in body.split(";") if part.strip()]


def _load_csv_rows(datasets_dir: Path, *, optional_history: bool = True) -> tuple[list[dict[str, str]], list[dict[str, str]], list[dict[str, str]]]:
    from seed.audit import load_datasets

    return load_datasets(datasets_dir, optional_history=optional_history)


def _department_vector_record(dept: Department) -> dict[str, Any]:
    jurisdictions = list(dept.jurisdictions_json or [])
    canonical = (
        f"{dept.department_id} {dept.department_name} {dept.service_scope} "
        f"{dept.jurisdiction_type} {' '.join(jurisdictions)} {dept.notes or ''}"
    ).strip()
    return {
        "case_id": f"DEPT:{dept.department_id}",
        "source_type": "department_directory",
        "data_origin": "MASTER_TAXONOMY",
        "department_id": dept.department_id,
        "department_name": dept.department_name,
        "category": dept.department_name,
        "subcategory": dept.service_scope,
        "broad_location_taluka": "",
        "canonical_text": canonical,
        "service_scope": dept.service_scope,
        "jurisdiction_type": dept.jurisdiction_type,
        "jurisdictions": jurisdictions,
        "is_active": bool(dept.is_active),
        "embedding_version": get_embedding_version(),
    }


def _category_vector_record(cat: CategoryMaster) -> dict[str, Any]:
    kws = " ".join(_CATEGORY_KEYWORDS.get(cat.category_id, ()))
    canonical = (
        f"{cat.category_id} {cat.category} {cat.subcategory} "
        f"{cat.responsible_department} {cat.policy_note or ''} {kws}"
    ).strip()
    return {
        "case_id": f"CAT:{cat.category_id}",
        "source_type": "category_master",
        "data_origin": "MASTER_TAXONOMY",
        "category_id": cat.category_id,
        "category": cat.category,
        "subcategory": cat.subcategory,
        "department_id": cat.responsible_department_id,
        "responsible_department": cat.responsible_department,
        "default_assignee": cat.default_assignee,
        "sla_days": int(cat.sla_days),
        "default_priority": cat.default_priority,
        "sensitive": False,  # Do not strip category taxonomy metadata from the index payload.
        "policy_sensitive": bool(cat.sensitive),
        "identity_hiding": False,
        "policy_identity_hiding": bool(cat.identity_hiding),
        "auto_resolution_allowed": bool(cat.auto_resolution_allowed),
        "policy_note": cat.policy_note,
        "broad_location_taluka": "",
        "canonical_text": canonical,
        "embedding_version": get_embedding_version(),
    }


def ensure_reference_sql_seeded(db: Session, *, datasets_dir: Path | None = None) -> dict[str, int]:
    """Idempotently populate empty Department, CategoryMaster, and GrievanceHistory tables from CSVs.

    Respects production provenance guard: synthetic mock_grievance_history.csv is NEVER
    auto-seeded into SQL when APP_ENV=production.
    """
    settings = get_settings()
    is_prod = settings.app_env.strip().lower() == "production"
    root = datasets_dir or settings.datasets_dir
    result = {"departments_added": 0, "categories_added": 0, "history_added": 0}

    dept_exists = db.query(Department).count() > 0
    cat_exists = db.query(CategoryMaster).count() > 0
    hist_exists = db.query(GrievanceHistory).count() > 0
    if dept_exists and cat_exists and (hist_exists or is_prod):
        return result

    if not root.is_dir():
        logger.warning("Datasets directory missing at %s; cannot auto-seed SQL reference tables.", root)
        return result

    try:
        rows_dept, rows_cat, rows_hist = _load_csv_rows(root, optional_history=is_prod)
    except Exception as exc:
        logger.warning("Failed to read datasets from %s: %s", root, exc)
        return result

    now = datetime.now(timezone.utc)
    if not dept_exists and rows_dept:
        if is_prod:
            logger.warning("Production Department table is empty; skipping synthetic CSV auto-seed.")
        else:
            for row in rows_dept:
                did = row["department_id"].strip()
                if db.get(Department, did) is not None:
                    continue
                db.add(
                    Department(
                        department_id=did,
                        department_name=row["department_name"].strip(),
                        service_scope=row["service_scope"].strip(),
                        jurisdiction_type=row["jurisdiction_type"].strip(),
                        jurisdiction_mapping=row["jurisdiction_mapping"].strip(),
                        jurisdictions_json=_parse_jurisdictions(row["jurisdiction_mapping"].strip()),
                        contact_email=row["contact_email"].strip().lower(),
                        contact_channel=row["contact_channel"].strip(),
                        mock_webhook_id=row["mock_webhook_id"].strip(),
                        is_real_contact=_parse_bool(row["is_real_contact"]),
                        notes=row["notes"].strip(),
                        supervisor_id=f"SUP-{did}",
                        is_active=True,
                    )
                )
                result["departments_added"] += 1
            db.flush()
            if db.get(DataAsset, "departments") is None:
                db.add(
                    DataAsset(
                        asset_name="departments",
                        filename="department_directory.csv",
                        sha256=compute_input_hash(rows_dept),
                        row_count=len(rows_dept),
                        master_version=1,
                        quality_report_json={"valid": True, "rows": len(rows_dept), "auto_seeded": True},
                        loaded_at=now,
                    )
                )

    if not cat_exists and rows_cat:
        if is_prod:
            logger.warning("Production CategoryMaster table is empty; skipping synthetic CSV auto-seed.")
        else:
            for row in rows_cat:
                cid = row["category_id"].strip()
                if db.get(CategoryMaster, cid) is not None:
                    continue
                db.add(
                    CategoryMaster(
                        category_id=cid,
                        category=row["category"].strip(),
                        subcategory=row["subcategory"].strip(),
                        responsible_department_id=row["responsible_department_id"].strip(),
                        responsible_department=row["responsible_department"].strip(),
                        default_assignee=row["default_assignee"].strip(),
                        sla_days=int(row["sla_days"]),
                        sensitive=_parse_bool(row["sensitive"]),
                        identity_hiding=_parse_bool(row["identity_hiding"]),
                        default_priority=row["default_priority"].strip().upper(),
                        auto_resolution_allowed=_parse_bool(row["auto_resolution_allowed"]),
                        policy_note=row["policy_note"].strip(),
                        master_version=1,
                    )
                )
                result["categories_added"] += 1
            db.flush()
            if db.get(DataAsset, "category_master") is None:
                db.add(
                    DataAsset(
                        asset_name="category_master",
                        filename="grievance_category_master.csv",
                        sha256=compute_input_hash(rows_cat),
                        row_count=len(rows_cat),
                        master_version=1,
                        quality_report_json={"valid": True, "rows": len(rows_cat), "auto_seeded": True},
                        loaded_at=now,
                    )
                )

    if not hist_exists and rows_hist and not is_prod:
        for row in rows_hist:
            gid = row["grievance_id"].strip()
            if db.get(GrievanceHistory, gid) is not None:
                continue
            sub_date = _parse_mdy_date(row["submission_date"])
            res_date = _parse_mdy_date(row["resolution_date"])
            res_days = (res_date - sub_date).days if (sub_date and res_date and res_date >= sub_date) else None
            sla_days = int(row["sla_days"])
            raw_text = row["complaint_text"].strip()
            scrubbed, _ = redact_text(raw_text)
            taluka = row["broad_location_taluka"].strip()
            locality = row["broad_location_locality"].strip()
            db.add(
                GrievanceHistory(
                    grievance_id=gid,
                    complaint_text=raw_text,
                    text_scrubbed=scrubbed,
                    description_en=scrubbed,
                    language="en",
                    category_id=row["category_id"].strip(),
                    category=row["category"].strip(),
                    subcategory=row["subcategory"].strip(),
                    department_id=row["department_id"].strip(),
                    broad_location_taluka=taluka,
                    broad_location_locality=locality,
                    location_id=f"TALUKA-{taluka.upper().replace(' ', '_')}" if taluka else "UNKNOWN",
                    submission_date=sub_date,
                    resolution_date=res_date,
                    resolution_days=res_days,
                    status=row["status"].strip(),
                    resolution_text=row["resolution_text"].strip(),
                    citizen_feedback=row["citizen_feedback"].strip(),
                    priority=row["priority"].strip().upper(),
                    sla_days=sla_days,
                    breached=bool(res_days is not None and res_days > sla_days),
                    sensitive=_parse_bool(row["sensitive"]),
                    identity_hiding=_parse_bool(row["identity_hiding"]),
                    resolution_actor=row["resolution_actor"].strip(),
                    ai_auto_closed=_parse_bool(row["ai_auto_closed"]),
                    data_origin=row["data_origin"].strip(),
                    unmapped=False,
                )
            )
            result["history_added"] += 1
        db.flush()
        if db.get(DataAsset, "grievance_history") is None:
            db.add(
                DataAsset(
                    asset_name="grievance_history",
                    filename="mock_grievance_history.csv",
                    sha256=compute_input_hash([r["grievance_id"] for r in rows_hist]),
                    row_count=len(rows_hist),
                    master_version=1,
                    quality_report_json={"valid": True, "rows": len(rows_hist), "auto_seeded": True},
                    loaded_at=now,
                )
            )

    if any(result.values()):
        db.commit()
        logger.info("Auto-seeded missing SQL reference datasets: %s", result)
    return result


def reconcile_taxonomy_collections(db: Session, *, store: Any | None = None) -> dict[str, Any]:
    """Ensure departments_v1 and category_master_v1 exist and match SQL rows without unnecessary re-writes."""
    active_store = store if store is not None else get_vector_store()
    client = active_store.get_client()
    embed_ver = get_embedding_version()
    out: dict[str, Any] = {
        "mode": active_store.mode,
        "departments_written": 0,
        "departments_unchanged": 0,
        "categories_written": 0,
        "categories_unchanged": 0,
    }

    dept_rows = db.query(Department).filter(Department.is_active.is_(True)).order_by(Department.department_id.asc()).all()
    if dept_rows:
        active_store.ensure_collection(DEPARTMENTS_COLLECTION)
        records = [_department_vector_record(d) for d in dept_rows]
        existing = client.retrieve(
            collection_name=DEPARTMENTS_COLLECTION,
            ids=[active_store.point_id_for_case(r["case_id"]) for r in records],
            with_payload=["index_revision"],
            with_vectors=False,
        )
        revs = {str(p.id): (p.payload or {}).get("index_revision") for p in existing}
        pending = []
        for rec in records:
            rev = compute_input_hash(["dept-v1", embed_ver, rec])
            if revs.get(active_store.point_id_for_case(rec["case_id"])) == rev:
                out["departments_unchanged"] += 1
            else:
                pending.append(dict(rec, index_revision=rev))
        if pending:
            out["departments_written"] = active_store.upsert_grievances(pending, collection_name=DEPARTMENTS_COLLECTION)

    cat_rows = db.query(CategoryMaster).order_by(CategoryMaster.category_id.asc()).all()
    if cat_rows:
        active_store.ensure_collection(CATEGORY_MASTER_COLLECTION)
        records = [_category_vector_record(c) for c in cat_rows]
        existing = client.retrieve(
            collection_name=CATEGORY_MASTER_COLLECTION,
            ids=[active_store.point_id_for_case(r["case_id"]) for r in records],
            with_payload=["index_revision"],
            with_vectors=False,
        )
        revs = {str(p.id): (p.payload or {}).get("index_revision") for p in existing}
        pending = []
        for rec in records:
            rev = compute_input_hash(["cat-v1", embed_ver, rec])
            if revs.get(active_store.point_id_for_case(rec["case_id"])) == rev:
                out["categories_unchanged"] += 1
            else:
                pending.append(dict(rec, index_revision=rev))
        if pending:
            out["categories_written"] = active_store.upsert_grievances(pending, collection_name=CATEGORY_MASTER_COLLECTION)

    return out


def retrieve_category_candidates(
    db: Session,
    query_en: str,
    raw_text: str,
    *,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Fuse Qdrant vector search across category_master_v1, departments_v1, and grievances_v1 with lexical match."""
    query = " ".join(p for p in ((query_en or "").strip(), (raw_text or "").strip()) if p and p.strip())
    if query_en and raw_text and query_en.strip().casefold() == raw_text.strip().casefold():
        query = query_en.strip()
    if not query:
        return []

    rows = db.query(CategoryMaster).order_by(CategoryMaster.category_id.asc()).all()
    if not rows:
        return []
    by_id = {r.category_id: r for r in rows}

    cat_vec_scores: dict[str, float] = {}
    dept_vec_scores: dict[str, float] = {}
    hist_top_scores: dict[str, float] = {}
    hist_hit_counts: dict[str, int] = {}
    hist_origins: dict[str, set[str]] = {}
    total_hist_votes = 0

    try:
        vs = get_vector_store()
        client = vs.get_client()

        if client.collection_exists(CATEGORY_MASTER_COLLECTION):
            for hit in vs.search(query, limit=6, collection_name=CATEGORY_MASTER_COLLECTION):
                cid = str((hit.get("payload") or {}).get("category_id") or "")
                if cid in by_id:
                    score = max(0.0, float(hit.get("score") or 0.0))
                    if score > cat_vec_scores.get(cid, 0.0):
                        cat_vec_scores[cid] = score

        if client.collection_exists(DEPARTMENTS_COLLECTION):
            for hit in vs.search(query, limit=4, collection_name=DEPARTMENTS_COLLECTION):
                did = str((hit.get("payload") or {}).get("department_id") or "")
                if did:
                    score = max(0.0, float(hit.get("score") or 0.0))
                    if score > dept_vec_scores.get(did, 0.0):
                        dept_vec_scores[did] = score

        if client.collection_exists(vs.collection_name):
            hist_hits = vs.search(query, limit=8, collection_name=vs.collection_name)
            for idx, hit in enumerate(hist_hits):
                payload = hit.get("payload") or {}
                cid = str(payload.get("category_id") or "")
                score = max(0.0, float(hit.get("score") or 0.0))
                if cid not in by_id or score < 0.25:
                    continue
                if score > hist_top_scores.get(cid, 0.0):
                    hist_top_scores[cid] = score
                if idx < 5:
                    hist_hit_counts[cid] = hist_hit_counts.get(cid, 0) + 1
                    total_hist_votes += 1
                origin = str(payload.get("data_origin") or "")
                if origin:
                    hist_origins.setdefault(cid, set()).add(origin)
    except Exception as exc:
        logger.warning("Qdrant taxonomy RAG lookup degraded (%s); using lexical matcher.", type(exc).__name__)

    lex_row, lex_conf, _ = match_category_master(db, query_en, raw_text)
    lex_id = lex_row.category_id if lex_row is not None else None
    lex_score_norm = max(0.0, min(1.0, float(lex_conf))) if lex_id else 0.0

    candidate_ids = (
        set(cat_vec_scores)
        | set(hist_top_scores)
        | ({lex_id} if lex_id else set())
    )
    if not candidate_ids:
        return []

    scored: list[dict[str, Any]] = []
    for cid in candidate_ids:
        row = by_id[cid]
        c_vec = cat_vec_scores.get(cid, 0.0)
        h_top = hist_top_scores.get(cid, 0.0)
        h_votes = hist_hit_counts.get(cid, 0)
        h_vote_ratio = (h_votes / total_hist_votes) if total_hist_votes > 0 else 0.0
        d_vec = dept_vec_scores.get(row.responsible_department_id, 0.0)
        l_score = lex_score_norm if cid == lex_id else 0.0

        # Require at least one real evidence threshold so unrelated noise stays UNMAPPED.
        if not (l_score > 0.0 or c_vec >= 0.28 or h_top >= 0.40):
            continue

        fused = min(
            0.97,
            round(0.42 * h_top + 0.18 * h_vote_ratio + 0.25 * c_vec + 0.10 * d_vec + 0.15 * l_score, 4),
        )
        sources: list[str] = []
        if c_vec > 0:
            sources.append("category_master_v1")
        if h_top > 0:
            sources.append("grievances_v1")
        if d_vec > 0:
            sources.append("departments_v1")
        if l_score > 0:
            sources.append("lexical_master")

        scored.append(
            {
                "category_id": row.category_id,
                "category": row.category,
                "subcategory": row.subcategory,
                "department_id": row.responsible_department_id,
                "department": row.responsible_department,
                "sla_days": int(row.sla_days),
                "sensitive": bool(row.sensitive),
                "identity_hiding": bool(row.identity_hiding),
                "fused_score": fused,
                "category_vector_score": round(c_vec, 4),
                "history_vector_score": round(h_top, 4),
                "history_support_count": h_votes,
                "department_vector_score": round(d_vec, 4),
                "lexical_score": round(l_score, 4),
                "sources": sources,
                "data_origins": sorted(hist_origins.get(cid, set())),
            }
        )

    scored.sort(key=lambda item: (item["fused_score"], item["history_vector_score"], item["category_vector_score"]), reverse=True)
    return scored[: max(1, int(limit))]
