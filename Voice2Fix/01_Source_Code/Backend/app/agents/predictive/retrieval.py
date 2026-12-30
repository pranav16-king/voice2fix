"""Hybrid Qdrant + metadata evidence retrieval for Agent 05 Predictive Intelligence.

Reuses Agent 03's existing VectorStore connection (never creates duplicate Qdrant clients).
Features:
- Candidate pool retrieval (configurable, default 40)
- Multi-factor reranking (semantic similarity, category, department, locality, SLA, recency, status)
- Template diversity cap so repeated synthetic templates cannot dominate evidence
- Strict as_of cutoff leakage guard & restricted authorization filter
- Graceful SQL degradation marking degraded=True when Qdrant is unavailable
"""

from __future__ import annotations

import logging
from datetime import date
from typing import Any

from app.core.mongo_orm import Session

from app.core.rbac import SENSITIVE_ROLES
from app.db.models import GrievanceHistory, Ticket
from app.services.vector import deterministic_hashed_embedding, get_vector_store
from .stats import normalize_locality, normalize_taluka

logger = logging.getLogger(__name__)


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    return max(0.0, min(1.0, float(sum(x * y for x, y in zip(a, b)))))


def _parse_iso_date(val: Any) -> date | None:
    if not val:
        return None
    if isinstance(val, date):
        return val
    try:
        return date.fromisoformat(str(val)[:10])
    except ValueError:
        return None


def retrieve_hybrid_evidence(
    db: Session,
    *,
    query_text: str,
    exclude_id: str | None = None,
    category_id: str | None = None,
    category: str = "",
    department_id: str | None = None,
    taluka: str = "",
    locality: str = "",
    sla_days: int | None = None,
    actor_role: str = "officer",
    candidate_limit: int = 40,
    top_k: int = 6,
    max_per_template: int = 2,
    as_of: date | None = None,
) -> dict[str, Any]:
    """Retrieve diverse, authorized, leakage-free historical evidence via Qdrant hybrid search."""
    norm_loc = normalize_locality(locality)
    norm_tal = normalize_taluka(taluka)
    degraded = False
    raw_hits: list[dict[str, Any]] = []

    try:
        vs = get_vector_store()
        search_q = f"{category} {taluka} {locality} {query_text}".strip()
        raw_hits = vs.search(search_q, limit=candidate_limit)
    except Exception as exc:
        logger.warning("Qdrant unavailable for predictive retrieval (%s); falling back to SQL.", exc)
        degraded = True

    if not raw_hits:
        degraded = True
        q_vec = deterministic_hashed_embedding(query_text)
        q = db.query(GrievanceHistory)
        if category_id:
            rows = q.filter(GrievanceHistory.category_id == category_id).limit(80).all()
        elif department_id:
            rows = q.filter(GrievanceHistory.department_id == department_id).limit(80).all()
        else:
            rows = q.limit(120).all()
        for r in rows:
            doc = f"{r.category} {r.subcategory} {r.broad_location_taluka} {r.text_scrubbed}"
            raw_hits.append(
                {
                    "case_id": r.grievance_id,
                    "score": _cosine(q_vec, deterministic_hashed_embedding(doc)),
                    "payload": {
                        "case_id": r.grievance_id,
                        "grievance_id": r.grievance_id,
                        "category_id": r.category_id,
                        "category": r.category,
                        "subcategory": r.subcategory,
                        "department_id": r.department_id,
                        "broad_location_taluka": r.broad_location_taluka,
                        "broad_location_locality": r.broad_location_locality,
                        "normalized_locality": normalize_locality(r.broad_location_locality),
                        "submission_date": r.submission_date.isoformat() if r.submission_date else None,
                        "resolution_date": r.resolution_date.isoformat() if r.resolution_date else None,
                        "resolution_days": r.resolution_days,
                        "sla_days": r.sla_days,
                        "status": r.status,
                        "sensitive": bool(r.sensitive),
                        "identity_hiding": bool(r.identity_hiding),
                        "restricted": bool(r.sensitive or r.identity_hiding),
                        "data_origin": r.data_origin,
                        "text_scrubbed": r.text_scrubbed,
                    },
                }
            )

    reranked: list[dict[str, Any]] = []
    for hit in raw_hits:
        payload = dict(hit.get("payload") or {})
        cid = str(hit.get("case_id") or payload.get("case_id") or payload.get("grievance_id") or "")
        if not cid or (exclude_id and cid == exclude_id):
            continue

        # Authorization gate for sensitive / protected records
        is_restricted = bool(payload.get("restricted") or payload.get("sensitive") or payload.get("identity_hiding"))
        if is_restricted and actor_role not in SENSITIVE_ROLES:
            continue

        # Strict temporal leakage guard
        sub_d = _parse_iso_date(payload.get("submission_date") or payload.get("submitted_at"))
        res_d = _parse_iso_date(payload.get("resolution_date"))
        if as_of is not None:
            if sub_d and sub_d > as_of:
                continue
            outcome_visible = bool(res_d and res_d <= as_of)
        else:
            outcome_visible = True

        sim = float(hit.get("score") or 0.0)
        cat_match = 1.0 if (
            (category_id and payload.get("category_id") == category_id)
            or (category and str(payload.get("category", "")).lower() == category.lower())
        ) else 0.0
        dept_match = 1.0 if (department_id and payload.get("department_id") == department_id) else 0.0

        p_loc = normalize_locality(payload.get("normalized_locality") or payload.get("broad_location_locality"))
        p_tal = normalize_taluka(payload.get("broad_location_taluka"))
        geo_match = 1.0 if (norm_loc and p_loc == norm_loc) else (0.5 if (norm_tal and p_tal == norm_tal) else 0.0)

        p_sla = payload.get("sla_days")
        sla_match = 1.0 if (sla_days and p_sla and abs(int(p_sla) - int(sla_days)) <= 2) else 0.0

        status_low = str(payload.get("status") or "").lower()
        is_resolved = outcome_visible and status_low in {"resolved", "closed", "closed_auto", "completed"}
        res_bonus = 1.0 if is_resolved else 0.3

        recency = 0.8 if str(payload.get("data_origin", "")).upper() == "LIVE_DATABASE" else 0.55

        hybrid_score = round(
            0.40 * sim
            + 0.20 * cat_match
            + 0.12 * dept_match
            + 0.10 * geo_match
            + 0.08 * sla_match
            + 0.05 * res_bonus
            + 0.05 * recency,
            4,
        )

        reranked.append(
            {
                "grievance_id": cid,
                "similarity_score": round(sim, 4),
                "hybrid_score": hybrid_score,
                "category_id": payload.get("category_id"),
                "category": str(payload.get("category") or ""),
                "subcategory": str(payload.get("subcategory") or ""),
                "department_id": payload.get("department_id"),
                "taluka": str(payload.get("broad_location_taluka") or ""),
                "locality": str(payload.get("broad_location_locality") or ""),
                "normalized_locality": p_loc,
                "sla_days": int(p_sla) if p_sla is not None else None,
                "resolution_duration_days": (
                    payload.get("resolution_duration_days", payload.get("resolution_days"))
                    if outcome_visible
                    else None
                ),
                "status": payload.get("status") if outcome_visible else "OPEN_AT_CUTOFF",
                "data_origin": str(payload.get("data_origin") or "UNKNOWN"),
                "text_key": str(payload.get("text_scrubbed") or "")[:64].strip().lower(),
                "excerpt": str(payload.get("text_scrubbed") or "")[:160],
                "matched": {
                    "category": bool(cat_match),
                    "department": bool(dept_match),
                    "geo": geo_match,
                    "sla": bool(sla_match),
                },
            }
        )

    reranked.sort(key=lambda x: (x["hybrid_score"], x["similarity_score"]), reverse=True)

    # Diversity enforcement: cap repeated complaint templates
    selected: list[dict[str, Any]] = []
    template_counts: dict[str, int] = {}
    for item in reranked:
        tkey = item.pop("text_key", "")
        if tkey and template_counts.get(tkey, 0) >= max_per_template:
            continue
        template_counts[tkey] = template_counts.get(tkey, 0) + 1
        selected.append(item)
        if len(selected) >= top_k:
            break

    return {
        "evidence": selected,
        "candidate_count": len(raw_hits),
        "degraded": degraded,
        "retrieval_mode": "sql_fallback" if degraded else "qdrant_hybrid",
    }
