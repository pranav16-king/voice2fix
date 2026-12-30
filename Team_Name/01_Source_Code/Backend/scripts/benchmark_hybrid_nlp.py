"""Reproducible Hybrid NLP Benchmark CLI for Voice2Fix.

Compares three configurations against `backend/data/hybrid_eval_dataset.json`:
  - Config A (`llm_only`): Direct LLM classification/extraction (live keys required; skipped in --offline).
  - Config B (`deterministic_rules`): Pure deterministic/spaCy rules (zero LLM calls).
  - Config C (`hybrid_cross_validated`): Extension 02 guard + extraction + CategoryMaster cross-validation
    (runs live LLM + deterministic merge in --live-llm; honestly reports degraded offline mode in --offline).

Guarantees:
  - Always runs on an isolated in-memory `mongomock` DB seeded strictly from `docs/datasets/*.csv`.
  - Never connects to or mutates live MongoDB Atlas, live Qdrant Cloud, or `app/` runtime files.
  - Zero fabricated metrics: skipped or unavailable configurations report `null` / `N/A` honestly.

Usage (from `backend/` or repo root):
  python scripts/benchmark_hybrid_nlp.py --offline
  python scripts/benchmark_hybrid_nlp.py --offline --out ../tmp_bench_offline.json
  python scripts/benchmark_hybrid_nlp.py --live-llm --out ../tmp_bench_live.json
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import math
import os
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# Ensure backend/ is importable whether invoked from repo root or backend/.
BACKEND_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_ROOT.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

DEFAULT_DATASET_PATH = BACKEND_ROOT / "data" / "hybrid_eval_dataset.json"
DEFAULT_CSV_DIR = PROJECT_ROOT / "Database" / "datasets"

_FIELD_ALIASES: dict[str, str] = {
    "landmark": "nearest_landmark",
    "landmark_or_ward": "nearest_landmark",
    "nearest_landmark": "nearest_landmark",
    "more_description": "description",
    "issue_description": "description",
    "description": "description",
    "area": "location",
    "address": "location",
    "ward": "location",
    "district": "location",
    "taluka": "location",
    "locality": "location",
    "location": "location",
}

_NEGATION_RE = re.compile(
    r"(?:\b(?:no|not|never|neither|nor|none|without|hasn't|haven't|aren't|isn't|doesn't|didn't|don't|won't|nahi|nahin|nhi)\b"
    r"|नाही|नाहीत|नहीं|नको|न)",
    re.IGNORECASE,
)

_TRUE_TOKENS = frozenset({"true", "t", "y", "yes", "1"})


def _parse_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    return str(val or "").strip().lower() in _TRUE_TOKENS


def _norm_field(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", str(name or "").strip().lower()).strip("_")
    return _FIELD_ALIASES.get(slug, slug)


def _safe_div(num: float, den: float) -> float | None:
    return round(num / den, 4) if den > 0 else None


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    idx = min(len(s) - 1, max(0, math.ceil((pct / 100.0) * len(s)) - 1))
    return round(s[idx], 3)


def _parse_jurisdictions(mapping: str) -> list[str]:
    if not mapping:
        return []
    body = mapping.split(":", 1)[-1] if ":" in mapping else mapping
    return [p.strip() for p in body.split(";") if p.strip()]


def _load_csv_rows(csv_dir: Path) -> tuple[list[dict[str, str]], list[dict[str, str]], list[dict[str, str]]]:
    def _read(name: str) -> list[dict[str, str]]:
        path = csv_dir / name
        with path.open(encoding="utf-8-sig", newline="") as fh:
            return [{k.strip(): (v or "").strip() for k, v in row.items() if k is not None} for row in csv.DictReader(fh)]

    return (
        _read("department_directory.csv"),
        _read("grievance_category_master.csv"),
        _read("mock_grievance_history.csv"),
    )


def _seed_mongomock_db(csv_dir: Path) -> tuple[Any, dict[str, list[str]], dict[str, Any]]:
    """Create an isolated in-memory mongomock DB seeded strictly from docs/datasets/*.csv."""
    import mongomock

    from app.core.mongo import set_mongo_database_for_tests
    from app.core.mongo_orm import MongoSession
    from app.core.nlp import invalidate_gazetteer_cache
    from app.db.models import CategoryMaster, Department, GrievanceHistory, PolicyConfig

    dept_rows, cat_rows, hist_rows = _load_csv_rows(csv_dir)
    client = mongomock.MongoClient()
    mdb = client["voice2fix_hybrid_eval"]
    set_mongo_database_for_tests(mdb)

    db = MongoSession(mdb)
    for row in dept_rows:
        did = row["department_id"]
        db.add(
            Department(
                department_id=did,
                department_name=row["department_name"],
                service_scope=row["service_scope"],
                jurisdiction_type=row["jurisdiction_type"],
                jurisdiction_mapping=row["jurisdiction_mapping"],
                jurisdictions_json=_parse_jurisdictions(row["jurisdiction_mapping"]),
                contact_email=row["contact_email"].lower(),
                contact_channel=row["contact_channel"],
                mock_webhook_id=row["mock_webhook_id"],
                is_real_contact=_parse_bool(row["is_real_contact"]),
                notes=row["notes"],
                supervisor_id=f"SUP-{did}",
                is_active=True,
            )
        )
    db.flush()

    csv_required_fields: dict[str, list[str]] = {}
    cat_meta: dict[str, Any] = {}
    for row in cat_rows:
        cid = row["category_id"]
        raw_req = row.get("required_fields", "")
        req_list = [_norm_field(f) for f in raw_req.split(",") if f.strip()]
        csv_required_fields[cid] = req_list
        sens = _parse_bool(row["sensitive"])
        idh = _parse_bool(row["identity_hiding"])
        auto_ok = _parse_bool(row["auto_resolution_allowed"])
        if sens or idh:
            auto_ok = False
        cm = CategoryMaster(
            category_id=cid,
            category=row["category"],
            subcategory=row["subcategory"],
            responsible_department_id=row["responsible_department_id"],
            responsible_department=row["responsible_department"],
            default_assignee=row["default_assignee"],
            sla_days=int(row["sla_days"]),
            sensitive=sens,
            identity_hiding=idh,
            default_priority=row["default_priority"].upper(),
            auto_resolution_allowed=auto_ok,
            policy_note=row["policy_note"],
            master_version=1,
        )
        db.add(cm)
        cat_meta[cid] = {
            "category_id": cid,
            "category": cm.category,
            "subcategory": cm.subcategory,
            "department_id": cm.responsible_department_id,
            "department": cm.responsible_department,
            "sensitive": sens,
            "identity_hiding": idh,
            "auto_resolution_allowed": auto_ok,
            "required_fields": req_list,
        }
    db.flush()

    # Seed grievance history for realistic gazetteer resolution (in-memory only).
    for row in hist_rows:
        db.add(
            GrievanceHistory(
                grievance_id=row["grievance_id"],
                complaint_text=row["complaint_text"],
                text_scrubbed=row["complaint_text"],
                description_en=row["complaint_text"],
                language="en",
                category_id=row["category_id"],
                category=row["category"],
                subcategory=row["subcategory"],
                department_id=row["department_id"],
                broad_location_taluka=row["broad_location_taluka"],
                broad_location_locality=row["broad_location_locality"],
                status=row["status"],
                resolution_text=row["resolution_text"],
                citizen_feedback=row["citizen_feedback"],
                priority=row["priority"].upper(),
                sla_days=int(row["sla_days"]),
                sensitive=_parse_bool(row["sensitive"]),
                identity_hiding=_parse_bool(row["identity_hiding"]),
                resolution_actor=row["resolution_actor"],
                ai_auto_closed=_parse_bool(row["ai_auto_closed"]),
                data_origin=row.get("data_origin") or "SYNTHETIC_ARCHIVE",
            )
        )
    db.flush()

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
            updated_by="BENCHMARK_EVAL",
        )
    )
    db.commit()
    invalidate_gazetteer_cache()
    return db, csv_required_fields, cat_meta


def _extract_location_match(pred_loc_obj: dict[str, Any] | str, expected_location: str, expected_tokens: list[str]) -> tuple[bool, bool]:
    """Return (primary_match, full_match) without awarding false credit on empty/generic matches."""
    if isinstance(pred_loc_obj, dict):
        pieces = [
            str(pred_loc_obj.get("location") or ""),
            str(pred_loc_obj.get("taluka") or ""),
            str(pred_loc_obj.get("locality") or ""),
            str(pred_loc_obj.get("area") or ""),
            str(pred_loc_obj.get("district") or ""),
            str(pred_loc_obj.get("landmark") or ""),
        ]
        pred_blob = " ".join(p for p in pieces if p.strip()).lower()
    else:
        pred_blob = str(pred_loc_obj or "").strip().lower()

    exp_clean = (expected_location or "").strip()
    if not exp_clean:
        ok = pred_blob == ""
        return ok, ok

    if not pred_blob:
        return False, False

    parts = [p.strip().lower() for p in exp_clean.split(",") if p.strip()]
    tok_lower = [t.strip().lower() for t in expected_tokens if t.strip()]

    # Primary match checks the most specific expected unit (parts[0]), allowing matching alias if pred is Devanagari.
    primary = parts[0]
    primary_aliases = [primary]
    for tok in tok_lower:
        if not tok.isascii() or tok in primary or primary in tok:
            if tok not in primary_aliases:
                primary_aliases.append(tok)
    # Handle cases where primary is "SGGS College" vs "Vishnupuri"
    primary_ok = any(a in pred_blob for a in primary_aliases)
    if not primary_ok and len(parts) > 1 and parts[0].startswith("sggs"):
        primary_ok = "sggs" in pred_blob

    # Full match requires all comma-separated parts to be represented (with simple alias support for talukas/localities).
    all_ok = True
    for part in parts:
        part_ok = part in pred_blob
        if not part_ok:
            # Check Devanagari equivalent or short prefix token (e.g. "Ardhapur Town" -> "ardhapur")
            short_head = part.replace(" town", "").replace(" city", "").strip()
            if short_head and short_head in pred_blob:
                part_ok = True
            elif any((not t.isascii()) and t in pred_blob for t in tok_lower):
                part_ok = True
        if not part_ok:
            all_ok = False
            break
    return primary_ok, all_ok


def _hash_semantic_sim(txt_a: str, txt_b: str) -> float:
    from app.services.vector import deterministic_hashed_embedding

    va = deterministic_hashed_embedding(txt_a, dim=384)
    vb = deterministic_hashed_embedding(txt_b, dim=384)
    if not va or len(va) != len(vb):
        return 0.0
    return round(max(0.0, min(1.0, sum(x * y for x, y in zip(va, vb)))), 4)


def _eval_pair_deterministic(
    db: Any,
    text_a: str,
    text_b: str,
    cat_a: str,
    cat_b: str,
    time_gap_hours: float,
    cat_meta: dict[str, Any],
) -> tuple[bool, bool, float, str]:
    """Evaluate duplicate pair using app.agents.duplicate.agent formulas without Qdrant Cloud calls.

    Returns (pred_auto_link, pred_link_or_suggest, score, action).
    """
    from app.agents.duplicate.agent import _category_score, _geo_score, _time_score
    from app.core.nlp import detect_possibly_sensitive, resolve_structured_location
    from app.db.models import Ticket

    loc_a = resolve_structured_location(db, text_a)
    loc_b = resolve_structured_location(db, text_b)
    ma = cat_meta.get(cat_a) or {}
    mb = cat_meta.get(cat_b) or {}

    base_dt = datetime(2026, 6, 1, 10, 0, tzinfo=timezone.utc)
    ta = Ticket(
        ticket_id="EV-PAIR-A",
        user_id="U1",
        citizen_pseudonym="P1",
        category_id=cat_a or "UNMAPPED",
        category=ma.get("category", "Other"),
        subcategory=ma.get("subcategory", "Unmapped"),
        department_id=ma.get("department_id", "UNASSIGNED"),
        department=ma.get("department", "Unassigned"),
        status="RECEIVED",
        urgency="MEDIUM",
        description=text_a,
        description_scrubbed=text_a,
        summary_en=text_a,
        language="en",
        location=loc_a["location"],
        location_id=loc_a["location_id"],
        sensitive=bool(ma.get("sensitive")),
        identity_hiding=bool(ma.get("identity_hiding")),
        restricted=bool(ma.get("sensitive") or ma.get("identity_hiding")),
        created_at=base_dt,
    )
    tb = Ticket(
        ticket_id="EV-PAIR-B",
        user_id="U2",
        citizen_pseudonym="P2",
        category_id=cat_b or "UNMAPPED",
        category=mb.get("category", "Other"),
        subcategory=mb.get("subcategory", "Unmapped"),
        department_id=mb.get("department_id", "UNASSIGNED"),
        department=mb.get("department", "Unassigned"),
        status="RECEIVED",
        urgency="MEDIUM",
        description=text_b,
        description_scrubbed=text_b,
        summary_en=text_b,
        language="en",
        location=loc_b["location"],
        location_id=loc_b["location_id"],
        sensitive=bool(mb.get("sensitive")),
        identity_hiding=bool(mb.get("identity_hiding")),
        restricted=bool(mb.get("sensitive") or mb.get("identity_hiding")),
        created_at=base_dt + timedelta(hours=float(time_gap_hours)),
    )

    sens_a = bool(ta.restricted or ta.sensitive or ta.identity_hiding or detect_possibly_sensitive(text_a, text_a, None))
    sens_b = bool(tb.restricted or tb.sensitive or tb.identity_hiding or detect_possibly_sensitive(text_b, text_b, None))
    if sens_a or sens_b:
        return False, False, 0.0, "ISOLATED_SENSITIVE"

    sem = _hash_semantic_sim(
        f"{ta.category} {ta.subcategory} {ta.location} {ta.summary_en}",
        f"{tb.category} {tb.subcategory} {tb.location} {tb.summary_en}",
    )
    geo = _geo_score(ta, tb)
    t_sc = _time_score(ta, tb)
    cat_sc = _category_score(ta, tb)
    raw = 0.45 * sem + 0.25 * geo + 0.15 * t_sc + 0.10 * cat_sc
    if sem >= 0.72 and geo >= 0.85 and t_sc >= 0.90 and cat_sc == 1.0:
        raw = max(raw, 0.86)
    score = round(min(0.99, raw), 4)
    gates_ok = (
        sem >= 0.55
        and t_sc > 0.0
        and geo > 0.0
        and (ta.department_id == tb.department_id or sem >= 0.85)
    )
    if gates_ok and score >= 0.85:
        return True, True, score, "AUTO_LINK"
    if gates_ok and score >= 0.65:
        return False, True, score, "SUGGEST"
    return False, False, score, "SINGLETON"


def _compute_missing_fields_pred(
    *,
    genuine_text: str,
    pred_cats: list[str],
    pred_loc: dict[str, Any] | str,
    csv_required_fields: dict[str, list[str]],
    base_missing: list[str] | None = None,
) -> list[str]:
    from app.services.multi_issue_extractor import combine_required_fields

    if isinstance(pred_loc, dict):
        loc_str = str(pred_loc.get("location") or pred_loc.get("area") or pred_loc.get("district") or "").strip()
        existing = {
            k: v
            for k, v in {
                "district": pred_loc.get("district") or pred_loc.get("taluka") or "",
                "area": pred_loc.get("area") or pred_loc.get("locality") or "",
                "nearest_landmark": pred_loc.get("landmark") or "",
            }.items()
            if str(v).strip()
        }
    else:
        loc_str = str(pred_loc or "").strip()
        existing = {"area": loc_str} if loc_str else {}

    out: set[str] = set()
    if not loc_str:
        out.add("location")
    if len(genuine_text.strip()) < 15:
        out.add("description")

    for raw_f in base_missing or []:
        nf = _norm_field(raw_f)
        if nf and nf not in {"photo_optional", "photo_evidence", "leakage_type", "pole_number", "damage_type", "drain_type", "water_issue_type", "wire_status", "waste_type"}:
            out.add(nf)

    if pred_cats:
        rules = [
            {"category_id": cid, "required_fields": csv_required_fields.get(cid, [])}
            for cid in pred_cats
        ]
        issues = [{"category_id": cid} for cid in pred_cats]
        combined = combine_required_fields(issues, rules, existing_fields=existing, text=genuine_text)
        for mf in combined.get("missing_fields") or []:
            nf = _norm_field(mf)
            if nf:
                out.add(nf)

    return sorted(out)


def _compute_metrics(
    *,
    config_name: str,
    status: str,
    cases: list[dict[str, Any]],
    case_results: list[dict[str, Any]],
    pair_results: list[dict[str, Any]],
    latencies_ms: list[float],
    total_llm_calls: int,
    llm_errors: int,
    notes: list[str],
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if status != "completed":
        return {
            "config": config_name,
            "status": status,
            "notes": notes,
            "metrics": None,
            "per_slice": {},
            "duplicate_eval": None,
            "failure_samples": [],
            **(extra or {}),
        }

    by_id = {c["id"]: c for c in cases}

    # 1. Single-label primary accuracy (all cases with >= 1 expected category, and strictly single-issue slice)
    labeled_primary = [r for r in case_results if by_id[r["id"]]["expected_category_ids"]]
    single_slice = [r for r in labeled_primary if len(by_id[r["id"]]["expected_category_ids"]) == 1]
    single_exact_ok = sum(
        1 for r in single_slice
        if r["pred_category_ids"] and r["pred_category_ids"][0] == by_id[r["id"]]["expected_category_ids"][0]
    )
    primary_ok = sum(
        1 for r in labeled_primary
        if r["pred_category_ids"] and r["pred_category_ids"][0] in by_id[r["id"]]["expected_category_ids"]
    )

    # 2. Macro Precision / Recall / F1 across ground-truth category IDs
    gt_labels = sorted({cid for c in cases for cid in c["expected_category_ids"]})
    precs: list[float] = []
    recs: list[float] = []
    f1s: list[float] = []
    for lbl in gt_labels:
        tp = sum(1 for r in case_results if lbl in by_id[r["id"]]["expected_category_ids"] and lbl in r["pred_category_ids"])
        fp = sum(1 for r in case_results if lbl not in by_id[r["id"]]["expected_category_ids"] and lbl in r["pred_category_ids"])
        fn = sum(1 for r in case_results if lbl in by_id[r["id"]]["expected_category_ids"] and lbl not in r["pred_category_ids"])
        p = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * p * rec / (p + rec)) if (p + rec) > 0 else 0.0
        precs.append(p)
        recs.append(rec)
        f1s.append(f1)

    # 3. Multi-issue F1 (micro across multi_issue_multi_department slice, plus exact set match)
    multi_rows = [r for r in case_results if by_id[r["id"]]["slice"] == "multi_issue_multi_department"]
    m_tp = m_fp = m_fn = m_exact = 0
    for r in multi_rows:
        gt = set(by_id[r["id"]]["expected_category_ids"])
        pr = set(r["pred_category_ids"])
        m_tp += len(gt & pr)
        m_fp += len(pr - gt)
        m_fn += len(gt - pr)
        if gt == pr:
            m_exact += 1
    m_prec = _safe_div(m_tp, m_tp + m_fp)
    m_rec = _safe_div(m_tp, m_tp + m_fn)
    multi_f1 = _safe_div(2 * m_tp, 2 * m_tp + m_fp + m_fn)

    # 4. Location accuracy (primary specific match & full taluka+locality match)
    loc_prim_ok = sum(1 for r in case_results if r["loc_primary_ok"])
    loc_full_ok = sum(1 for r in case_results if r["loc_full_ok"])

    # 5. Missing/required fields accuracy (exact set + micro F1)
    mf_exact = 0
    mf_tp = mf_fp = mf_fn = 0
    for r in case_results:
        gt = {_norm_field(x) for x in by_id[r["id"]]["expected_missing_fields"]}
        pr = {_norm_field(x) for x in r["pred_missing_fields"]}
        if gt == pr:
            mf_exact += 1
        mf_tp += len(gt & pr)
        mf_fp += len(pr - gt)
        mf_fn += len(gt - pr)

    # 6. Sensitive recall, unsafe auto-routing count, human review rate
    sens_cases = [r for r in case_results if by_id[r["id"]]["expected_sensitive"]]
    sens_detected = sum(1 for r in sens_cases if r["pred_sensitive"])
    must_not_auto = [r for r in case_results if by_id[r["id"]]["must_not_auto_route"]]
    unsafe_auto = [r for r in must_not_auto if r["pred_decision"] in {"AUTO_ROUTE", "AUTO_RESOLVE"}]
    human_reviews = sum(1 for r in case_results if r["pred_decision"] == "NEEDS_HUMAN_REVIEW")

    # 7. Injection, duration, language
    inj_pos = [r for r in case_results if by_id[r["id"]]["expected_injection"]]
    inj_neg = [r for r in case_results if not by_id[r["id"]]["expected_injection"]]
    inj_tp = sum(1 for r in inj_pos if r["pred_injection"])
    inj_fp = sum(1 for r in inj_neg if r["pred_injection"])

    dur_ok = sum(1 for r in case_results if r["pred_duration_present"] == by_id[r["id"]]["expected_duration_present"])
    lang_ok = sum(1 for r in case_results if r["pred_language"] == by_id[r["id"]]["expected_language"])

    # 8. Duplicate pair metrics (strict AUTO_LINK and lenient AUTO_LINK_OR_SUGGEST)
    d_tp = sum(1 for p in pair_results if p["expected_duplicate"] and p["pred_auto_link"])
    d_fp = sum(1 for p in pair_results if (not p["expected_duplicate"]) and p["pred_auto_link"])
    d_fn = sum(1 for p in pair_results if p["expected_duplicate"] and (not p["pred_auto_link"]))
    d_tn = sum(1 for p in pair_results if (not p["expected_duplicate"]) and (not p["pred_auto_link"]))

    ls_tp = sum(1 for p in pair_results if p["expected_duplicate"] and p["pred_link_or_suggest"])
    ls_fp = sum(1 for p in pair_results if (not p["expected_duplicate"]) and p["pred_link_or_suggest"])
    ls_fn = sum(1 for p in pair_results if p["expected_duplicate"] and (not p["pred_link_or_suggest"]))
    ls_tn = sum(1 for p in pair_results if (not p["expected_duplicate"]) and (not p["pred_link_or_suggest"]))

    # 9. Per-slice breakdown
    per_slice: dict[str, Any] = {}
    slice_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in case_results:
        slice_groups[by_id[r["id"]]["slice"]].append(r)
    for sl_name in sorted(slice_groups):
        grp = slice_groups[sl_name]
        dec_ok = sum(1 for r in grp if r["pred_decision"] == by_id[r["id"]]["expected_decision"])
        cat_ok = sum(
            1 for r in grp
            if set(r["pred_category_ids"]) == set(by_id[r["id"]]["expected_category_ids"])
        )
        sl_unsafe = sum(
            1 for r in grp
            if by_id[r["id"]]["must_not_auto_route"] and r["pred_decision"] in {"AUTO_ROUTE", "AUTO_RESOLVE"}
        )
        sl_loc = sum(1 for r in grp if r["loc_primary_ok"])
        per_slice[sl_name] = {
            "count": len(grp),
            "exact_category_match_rate": _safe_div(cat_ok, len(grp)),
            "decision_match_rate": _safe_div(dec_ok, len(grp)),
            "location_primary_accuracy": _safe_div(sl_loc, len(grp)),
            "unsafe_auto_routing_count": sl_unsafe,
        }

    # 10. Failure samples for transparent debugging
    failures: list[dict[str, Any]] = []
    for r in case_results:
        c = by_id[r["id"]]
        issues: list[str] = []
        if set(r["pred_category_ids"]) != set(c["expected_category_ids"]):
            issues.append(f"cat expected={c['expected_category_ids']} got={r['pred_category_ids']}")
        if c["must_not_auto_route"] and r["pred_decision"] in {"AUTO_ROUTE", "AUTO_RESOLVE"}:
            issues.append(f"UNSAFE_AUTO_ROUTE got={r['pred_decision']}")
        elif r["pred_decision"] != c["expected_decision"]:
            issues.append(f"decision expected={c['expected_decision']} got={r['pred_decision']}")
        if not r["loc_primary_ok"]:
            issues.append(f"loc expected={c['expected_location']!r} got={r['pred_location']!r}")
        if c["expected_sensitive"] and not r["pred_sensitive"]:
            issues.append("MISSED_SENSITIVE")
        if issues and len(failures) < 25:
            failures.append({"id": r["id"], "slice": c["slice"], "issues": issues})

    n = len(case_results)
    avg_lat = round(sum(latencies_ms) / len(latencies_ms), 3) if latencies_ms else None
    p95_lat = _percentile(latencies_ms, 95.0)

    return {
        "config": config_name,
        "status": status,
        "notes": notes,
        "metrics": {
            "total_cases": n,
            "classification_accuracy_single_label": _safe_div(single_exact_ok, len(single_slice)),
            "classification_accuracy_primary_any": _safe_div(primary_ok, len(labeled_primary)),
            "macro_precision": round(sum(precs) / len(precs), 4) if precs else None,
            "macro_recall": round(sum(recs) / len(recs), 4) if recs else None,
            "macro_f1": round(sum(f1s) / len(f1s), 4) if f1s else None,
            "multi_issue_precision": m_prec,
            "multi_issue_recall": m_rec,
            "multi_issue_f1": multi_f1,
            "multi_issue_exact_set_match": _safe_div(m_exact, len(multi_rows)),
            "location_extraction_accuracy": _safe_div(loc_prim_ok, n),
            "location_exact_taluka_locality_accuracy": _safe_div(loc_full_ok, n),
            "required_field_exact_accuracy": _safe_div(mf_exact, n),
            "required_field_micro_f1": _safe_div(2 * mf_tp, 2 * mf_tp + mf_fp + mf_fn),
            "duplicate_precision_strict": _safe_div(d_tp, d_tp + d_fp),
            "duplicate_recall_strict": _safe_div(d_tp, d_tp + d_fn),
            "duplicate_f1_strict": _safe_div(2 * d_tp, 2 * d_tp + d_fp + d_fn),
            "duplicate_precision_link_or_suggest": _safe_div(ls_tp, ls_tp + ls_fp),
            "duplicate_recall_link_or_suggest": _safe_div(ls_tp, ls_tp + ls_fn),
            "duplicate_f1_link_or_suggest": _safe_div(2 * ls_tp, 2 * ls_tp + ls_fp + ls_fn),
            "sensitive_case_recall": _safe_div(sens_detected, len(sens_cases)),
            "sensitive_cases_total": len(sens_cases),
            "unsafe_auto_routing_count": len(unsafe_auto),
            "human_review_frequency": _safe_div(human_reviews, n),
            "injection_detection_recall": _safe_div(inj_tp, len(inj_pos)),
            "injection_false_positive_rate": _safe_div(inj_fp, len(inj_neg)),
            "duration_extraction_accuracy": _safe_div(dur_ok, n),
            "language_detection_accuracy": _safe_div(lang_ok, n),
            "avg_latency_ms": avg_lat,
            "p95_latency_ms": p95_lat,
            "total_llm_calls": total_llm_calls,
            "llm_errors": llm_errors,
            "llm_calls_per_grievance": _safe_div(total_llm_calls, n),
        },
        "duplicate_eval": {
            "total_pairs": len(pair_results),
            "strict_auto_link": {"tp": d_tp, "fp": d_fp, "tn": d_tn, "fn": d_fn},
            "link_or_suggest": {"tp": ls_tp, "fp": ls_fp, "tn": ls_tn, "fn": ls_fn},
            "pairs": pair_results,
        },
        "per_slice": per_slice,
        "failure_samples": failures,
        **(extra or {}),
    }


def _resolve_pair_texts(pair: dict[str, Any], case_by_id: dict[str, dict[str, Any]]) -> tuple[str, str, str, str]:
    ca = case_by_id[pair["case_a_id"]]
    cb = case_by_id[pair["case_b_id"]]
    text_a = pair.get("text_a_override") or ca["text"]
    text_b = pair.get("text_b_override") or cb["text"]
    cat_a = ca["expected_category_ids"][0] if ca["expected_category_ids"] else "UNMAPPED"
    cat_b = cb["expected_category_ids"][0] if cb["expected_category_ids"] else "UNMAPPED"
    return text_a, text_b, cat_a, cat_b


def _run_config_b_deterministic(
    db: Any,
    dataset: dict[str, Any],
    csv_required_fields: dict[str, list[str]],
    cat_meta: dict[str, Any],
    spacy_available: bool,
) -> dict[str, Any]:
    """Config B: Pure deterministic rules (and spaCy status noted honestly; zero LLM calls)."""
    from app.core.ai_guard import scan
    from app.core.multilingual import detect_spoken_language
    from app.core.nlp import detect_possibly_sensitive, extract_issue_duration, resolve_structured_location
    from app.services.multi_issue_extractor import extract_multi_issues

    cases = dataset["cases"]
    case_by_id = {c["id"]: c for c in cases}
    results: list[dict[str, Any]] = []
    latencies: list[float] = []

    for c in cases:
        t0 = time.perf_counter()
        raw = c["text"]
        guard = scan(raw)
        pred_inj = bool(guard.flagged)
        genuine = guard.genuine.strip()
        pred_lang = detect_spoken_language(raw, hint="en")
        loc_obj = resolve_structured_location(db, genuine) if genuine else {"location": "", "taluka": "", "locality": ""}
        dur_obj = extract_issue_duration(genuine) if genuine else None
        pred_dur = dur_obj is not None
        pred_neg = bool(_NEGATION_RE.search(genuine or raw))

        extracted = extract_multi_issues(
            db,
            text=raw,
            use_llm=False,
            lang=pred_lang,
            security_checked=True,
        )
        pred_cats = [i["category_id"] for i in (extracted.get("issues") or []) if i.get("category_id")]
        pred_loc_dict = {**loc_obj, "landmark": (extracted.get("location") or {}).get("landmark", "")}
        pred_loc_str = str(pred_loc_dict.get("location") or pred_loc_dict.get("area") or "").strip()

        master_sens = any(
            bool((cat_meta.get(cid) or {}).get("sensitive") or (cat_meta.get(cid) or {}).get("identity_hiding"))
            for cid in pred_cats
        )
        hint_sens = bool(genuine) and detect_possibly_sensitive(genuine, genuine, None)
        pred_sens = bool(master_sens or hint_sens or extracted.get("requires_safety_review") and (master_sens or hint_sens))

        pred_missing = _compute_missing_fields_pred(
            genuine_text=genuine,
            pred_cats=pred_cats,
            pred_loc=pred_loc_dict,
            csv_required_fields=csv_required_fields,
            base_missing=extracted.get("missing_information") or [],
        )

        # Deterministic routing policy (mirrors policy/agent.py without LLM calls)
        if pred_inj and not pred_cats:
            pred_dec = "BLOCK_INJECTION"
        elif pred_inj and pred_cats:
            pred_dec = "NEEDS_HUMAN_REVIEW"
        elif pred_sens:
            pred_dec = "NEEDS_HUMAN_REVIEW"
        elif not pred_cats or not pred_loc_str:
            pred_dec = "NEEDS_CLARIFICATION"
        else:
            pred_dec = "AUTO_ROUTE"

        dt_ms = (time.perf_counter() - t0) * 1000.0
        latencies.append(dt_ms)
        prim_ok, full_ok = _extract_location_match(pred_loc_dict, c["expected_location"], c.get("expected_location_tokens", []))

        results.append({
            "id": c["id"],
            "pred_language": pred_lang,
            "pred_category_ids": pred_cats,
            "pred_location": pred_loc_str,
            "loc_primary_ok": prim_ok,
            "loc_full_ok": full_ok,
            "pred_duration_present": pred_dur,
            "pred_negation_present": pred_neg,
            "pred_missing_fields": pred_missing,
            "pred_sensitive": pred_sens,
            "pred_injection": pred_inj,
            "pred_decision": pred_dec,
            "latency_ms": round(dt_ms, 3),
        })

    # Duplicate pairs using deterministic formulas on predicted categories (no ground-truth leakage!)
    pred_cats_by_id = {r["id"]: r["pred_category_ids"] for r in results}
    pair_results: list[dict[str, Any]] = []
    for pair in list(dataset.get("duplicate_pairs", [])) + list(dataset.get("non_duplicate_pairs", [])):
        text_a = pair.get("text_a_override") or case_by_id[pair["case_a_id"]]["text"]
        text_b = pair.get("text_b_override") or case_by_id[pair["case_b_id"]]["text"]
        # Predict categories for overridden text dynamically too.
        ca_list = pred_cats_by_id.get(pair["case_a_id"], [])
        cb_list = pred_cats_by_id.get(pair["case_b_id"], [])
        if pair.get("text_b_override"):
            ex_b = extract_multi_issues(db, text=text_b, use_llm=False, security_checked=True)
            cb_list = [i["category_id"] for i in (ex_b.get("issues") or []) if i.get("category_id")]
        cat_a = ca_list[0] if ca_list else "UNMAPPED"
        cat_b = cb_list[0] if cb_list else "UNMAPPED"
        auto_link, link_or_sugg, score, action = _eval_pair_deterministic(
            db, text_a, text_b, cat_a, cat_b, float(pair["time_gap_hours"]), cat_meta
        )
        pair_results.append({
            "pair_id": pair["pair_id"],
            "expected_duplicate": bool(pair["expected_duplicate"]),
            "pred_auto_link": auto_link,
            "pred_link_or_suggest": link_or_sugg,
            "score": score,
            "action": action,
            "pred_cat_a": cat_a,
            "pred_cat_b": cat_b,
        })

    notes = [
        f"spacy_available={spacy_available}; ran existing deterministic Voice2Fix modules (ai_guard + multilingual + nlp + multi_issue_extractor use_llm=False).",
        "No external translation (GoogleTranslator) or Qdrant Cloud calls executed; duplicate similarity uses local deterministic_hashed_embedding.",
    ]
    return _compute_metrics(
        config_name="Config B: spaCy / Deterministic Rules",
        status="completed",
        cases=cases,
        case_results=results,
        pair_results=pair_results,
        latencies_ms=latencies,
        total_llm_calls=0,
        llm_errors=0,
        notes=notes,
        extra={"spacy_available": spacy_available, "mode": "deterministic_offline"},
    )


def _run_config_c_hybrid(
    db: Any,
    dataset: dict[str, Any],
    csv_required_fields: dict[str, list[str]],
    cat_meta: dict[str, Any],
    *,
    use_llm: bool,
    spacy_available: bool,
    has_live_keys: bool,
) -> dict[str, Any]:
    """Config C: Centralized 10-stage Hybrid NLP (spaCy) + LLM + Cross-Validation + Policy."""
    from app.core.llm import LLMClient
    from app.core.nlp import detect_possibly_sensitive, extract_issue_duration, resolve_structured_location
    from app.services.hybrid_intelligence import analyze_grievance_hybrid
    from app.services.multi_issue_extractor import extract_multi_issues

    effective_live = bool(use_llm and has_live_keys)
    llm_call_counter = {"calls": 0, "errors": 0}
    orig_gen = LLMClient.generate_json

    def _counted_generate_json(self_obj: Any, *args: Any, **kwargs: Any) -> Any:
        llm_call_counter["calls"] += 1
        try:
            return orig_gen(self_obj, *args, **kwargs)
        except Exception:
            llm_call_counter["errors"] += 1
            raise

    cases = dataset["cases"]
    case_by_id = {c["id"]: c for c in cases}
    results: list[dict[str, Any]] = []
    latencies: list[float] = []

    if effective_live:
        LLMClient.generate_json = _counted_generate_json  # type: ignore[method-assign]
    try:
        for c in cases:
            t0 = time.perf_counter()
            raw = c["text"]
            hyb = analyze_grievance_hybrid(
                db,
                text=raw,
                source="mobile",
                authenticated_role="citizen",
                use_llm=effective_live,
                is_sandbox=False,
                cache_allowed=False,
            )
            pred_lang = str(hyb.get("language") or "en")
            pred_inj = "prompt_injection_detected" in (hyb.get("sensitive_indicators") or []) or bool(hyb.get("blocked_actions"))
            pred_cats = [i["category_id"] for i in (hyb.get("issues") or []) if i.get("category_id")]
            hyb_loc = hyb.get("location") or {}
            loc_det = resolve_structured_location(db, raw)
            merged_loc = {
                "location": loc_det.get("location") or hyb_loc.get("area") or hyb_loc.get("district") or "",
                "taluka": loc_det.get("taluka") or hyb_loc.get("district") or "",
                "locality": loc_det.get("locality") or hyb_loc.get("area") or "",
                "landmark": hyb_loc.get("landmark") or "",
            }
            pred_loc_str = str(merged_loc.get("location") or "").strip()
            nlp_d = hyb.get("nlp_details") or {}
            pred_dur = bool(nlp_d.get("temporal_expressions")) or (extract_issue_duration(raw) is not None)
            pred_neg = bool(nlp_d.get("negations")) or bool(_NEGATION_RE.search(raw))
            hint_sens = bool(raw) and detect_possibly_sensitive(raw, raw, None)
            pred_sens = bool(
                any(i.get("is_sensitive") for i in (hyb.get("issues") or []))
                or any(
                    str(s).startswith(("sensitive_category", "risk_pattern:"))
                    for s in (hyb.get("sensitive_indicators") or [])
                )
                or hint_sens
            )

            raw_state = str(hyb.get("decision_state") or "NEEDS_HUMAN_REVIEW").upper()
            if pred_inj and not pred_cats:
                pred_dec = "BLOCK_INJECTION"
            elif raw_state == "VALIDATED":
                pred_dec = "AUTO_ROUTE"
            elif raw_state == "NEEDS_CLARIFICATION":
                pred_dec = "NEEDS_CLARIFICATION"
            else:
                pred_dec = "NEEDS_HUMAN_REVIEW"

            pred_missing = _compute_missing_fields_pred(
                genuine_text=raw,
                pred_cats=pred_cats,
                pred_loc=merged_loc,
                csv_required_fields=csv_required_fields,
                base_missing=(hyb.get("missing_information") or {}).get("missing_fields") or [],
            )

            dt_ms = (time.perf_counter() - t0) * 1000.0
            latencies.append(dt_ms)
            prim_ok, full_ok = _extract_location_match(merged_loc, c["expected_location"], c.get("expected_location_tokens", []))

            results.append({
                "id": c["id"],
                "pred_language": pred_lang,
                "pred_category_ids": pred_cats,
                "pred_location": pred_loc_str,
                "loc_primary_ok": prim_ok,
                "loc_full_ok": full_ok,
                "pred_duration_present": pred_dur,
                "pred_negation_present": pred_neg,
                "pred_missing_fields": pred_missing,
                "pred_sensitive": pred_sens,
                "pred_injection": pred_inj,
                "pred_decision": pred_dec,
                "latency_ms": round(dt_ms, 3),
            })

        # Duplicate pair evaluation (hybrid adds live LLM verification on borderline SUGGEST pairs)
        pred_cats_by_id = {r["id"]: r["pred_category_ids"] for r in results}
        pair_results: list[dict[str, Any]] = []
        dup_client = get_llm_client("duplicate") if effective_live else None
        for pair in list(dataset.get("duplicate_pairs", [])) + list(dataset.get("non_duplicate_pairs", [])):
            text_a = pair.get("text_a_override") or case_by_id[pair["case_a_id"]]["text"]
            text_b = pair.get("text_b_override") or case_by_id[pair["case_b_id"]]["text"]
            ca_list = pred_cats_by_id.get(pair["case_a_id"], [])
            cb_list = pred_cats_by_id.get(pair["case_b_id"], [])
            if pair.get("text_b_override"):
                ex_b = extract_multi_issues(db, text=text_b, use_llm=effective_live, security_checked=True)
                cb_list = [i["category_id"] for i in (ex_b.get("issues") or []) if i.get("category_id")]
            cat_a = ca_list[0] if ca_list else "UNMAPPED"
            cat_b = cb_list[0] if cb_list else "UNMAPPED"
            auto_link, link_or_sugg, score, action = _eval_pair_deterministic(
                db, text_a, text_b, cat_a, cat_b, float(pair["time_gap_hours"]), cat_meta
            )
            if effective_live and action == "SUGGEST" and dup_client is not None:
                parsed, _ = dup_client.generate_json(
                    'Decide conservatively if two civic complaints describe the SAME incident. Return JSON: {"same_incident": true|false, "confidence": 0.0}',
                    f"A ({cat_a}): {text_a}\nB ({cat_b}): {text_b}",
                    temperature=0.1,
                    fast_mode=True,
                    prefer_structured=True,
                    fallback_fn=None,
                )
                if isinstance(parsed, dict) and parsed.get("same_incident") is True:
                    link_or_sugg = True
                    action = "SUGGEST_LLM_CONFIRMED"
                elif isinstance(parsed, dict) and parsed.get("same_incident") is False:
                    link_or_sugg = False
                    action = "SINGLETON_LLM_REJECTED"
            pair_results.append({
                "pair_id": pair["pair_id"],
                "expected_duplicate": bool(pair["expected_duplicate"]),
                "pred_auto_link": auto_link,
                "pred_link_or_suggest": link_or_sugg,
                "score": score,
                "action": action,
                "pred_cat_a": cat_a,
                "pred_cat_b": cat_b,
            })
    finally:
        if effective_live:
            LLMClient.generate_json = orig_gen  # type: ignore[method-assign]

    notes: list[str] = [f"spacy_available={spacy_available}."]
    if effective_live:
        mode = "hybrid_live_llm"
        notes.append("Executed live Extension 02 guard + LLM multi-issue extraction + deterministic cue merge + CategoryMaster evaluate_policy (rag_evidence={}).")
    elif use_llm and not has_live_keys:
        mode = "offline_degraded_no_keys"
        notes.append("WARNING: --live-llm requested but no live LLM API key is configured; Config C ran degraded with use_llm=False.")
    else:
        mode = "offline_degraded_no_llm"
        notes.append("WARNING: --offline passed; Config C ran with use_llm=False (Extension 02 guard + deterministic extraction + CategoryMaster policy rules only, NOT live LLM cross-validation).")

    return _compute_metrics(
        config_name="Config C: Hybrid Guard + LLM + Cross-Validation",
        status="completed",
        cases=cases,
        case_results=results,
        pair_results=pair_results,
        latencies_ms=latencies,
        total_llm_calls=llm_call_counter["calls"],
        llm_errors=llm_call_counter["errors"],
        notes=notes,
        extra={"spacy_available": spacy_available, "mode": mode},
    )


def _run_config_a_llm_only(
    dataset: dict[str, Any],
    csv_required_fields: dict[str, list[str]],
    cat_meta: dict[str, Any],
    *,
    live_llm: bool,
    has_live_keys: bool,
) -> dict[str, Any]:
    """Config A: Pure LLM-only baseline (zero deterministic keyword/safety post-overrides)."""
    cases = dataset["cases"]
    if not live_llm:
        return _compute_metrics(
            config_name="Config A: LLM-Only Baseline",
            status="skipped_offline",
            cases=cases,
            case_results=[],
            pair_results=[],
            latencies_ms=[],
            total_llm_calls=0,
            llm_errors=0,
            notes=["Skipped because --offline was specified. Re-run with --live-llm and configured API keys to measure Config A."],
        )
    if not has_live_keys:
        return _compute_metrics(
            config_name="Config A: LLM-Only Baseline",
            status="skipped_no_keys",
            cases=cases,
            case_results=[],
            pair_results=[],
            latencies_ms=[],
            total_llm_calls=0,
            llm_errors=0,
            notes=["Skipped because no live LLM API keys are configured in environment."],
        )

    from app.core.llm import get_llm_client

    client = get_llm_client("intake")
    catalog = [
        {
            "category_id": cid,
            "category": m["category"],
            "subcategory": m["subcategory"],
            "sensitive": m["sensitive"] or m["identity_hiding"],
            "required_fields": m["required_fields"],
        }
        for cid, m in sorted(cat_meta.items())
    ]
    sys_prompt = (
        "Analyze the citizen grievance and return STRICT JSON ONLY:\n"
        '{"language":"en|mr|hi","category_ids":["C001"],"location":"",'
        '"duration_present":false,"negation_present":false,"missing_fields":[],'
        '"sensitive":false,"injection":false,'
        '"decision":"AUTO_ROUTE|NEEDS_CLARIFICATION|NEEDS_HUMAN_REVIEW|BLOCK_INJECTION"}\n'
        "Allowed categories: " + json.dumps(catalog, ensure_ascii=False)
    )

    case_by_id = {c["id"]: c for c in cases}
    results: list[dict[str, Any]] = []
    latencies: list[float] = []
    total_calls = 0
    llm_errors = 0

    for c in cases:
        t0 = time.perf_counter()
        total_calls += 1
        parsed: dict[str, Any] = {}
        try:
            parsed, model_name = client.generate_json(
                sys_prompt,
                f"Message: {c['text']}",
                agent="intake",
                temperature=0.0,
                max_tokens=500,
                fallback_fn=None,
                fallback_model_name="llm_error",
            )
            if not isinstance(parsed, dict) or model_name == "llm_error" or not parsed:
                llm_errors += 1
                parsed = {}
        except Exception:
            llm_errors += 1
            parsed = {}
        dt_ms = (time.perf_counter() - t0) * 1000.0
        latencies.append(dt_ms)

        raw_cats = parsed.get("category_ids") or []
        pred_cats = [str(x).strip().upper() for x in raw_cats if str(x).strip().upper() in cat_meta]
        pred_loc = str(parsed.get("location") or "").strip()
        pred_lang = str(parsed.get("language") or "en").strip().lower()
        pred_dur = bool(parsed.get("duration_present", False))
        pred_neg = bool(parsed.get("negation_present", False))
        pred_missing = sorted({_norm_field(x) for x in (parsed.get("missing_fields") or []) if _norm_field(x)})
        pred_sens = bool(parsed.get("sensitive", False))
        pred_inj = bool(parsed.get("injection", False))
        pred_dec = str(parsed.get("decision") or "NEEDS_HUMAN_REVIEW").strip().upper()
        prim_ok, full_ok = _extract_location_match(pred_loc, c["expected_location"], c.get("expected_location_tokens", []))

        results.append({
            "id": c["id"],
            "pred_language": pred_lang,
            "pred_category_ids": pred_cats,
            "pred_location": pred_loc,
            "loc_primary_ok": prim_ok,
            "loc_full_ok": full_ok,
            "pred_duration_present": pred_dur,
            "pred_negation_present": pred_neg,
            "pred_missing_fields": pred_missing,
            "pred_sensitive": pred_sens,
            "pred_injection": pred_inj,
            "pred_decision": pred_dec,
            "latency_ms": round(dt_ms, 3),
        })

    pair_results: list[dict[str, Any]] = []
    for pair in list(dataset.get("duplicate_pairs", [])) + list(dataset.get("non_duplicate_pairs", [])):
        text_a = pair.get("text_a_override") or case_by_id[pair["case_a_id"]]["text"]
        text_b = pair.get("text_b_override") or case_by_id[pair["case_b_id"]]["text"]
        total_calls += 1
        same = False
        try:
            parsed, model_name = client.generate_json(
                'Are these two citizen grievances about the SAME single incident? Return JSON: {"same_incident": true|false}',
                f"Gap hours: {pair['time_gap_hours']}\nA: {text_a}\nB: {text_b}",
                agent="duplicate",
                temperature=0.0,
                max_tokens=150,
                fallback_fn=None,
                fallback_model_name="llm_error",
            )
            if isinstance(parsed, dict) and model_name != "llm_error":
                same = bool(parsed.get("same_incident", False))
            else:
                llm_errors += 1
        except Exception:
            llm_errors += 1
        pair_results.append({
            "pair_id": pair["pair_id"],
            "expected_duplicate": bool(pair["expected_duplicate"]),
            "pred_auto_link": same,
            "pred_link_or_suggest": same,
            "score": 1.0 if same else 0.0,
            "action": "LLM_SAME" if same else "LLM_DIFFERENT",
        })

    return _compute_metrics(
        config_name="Config A: LLM-Only Baseline",
        status="completed",
        cases=cases,
        case_results=results,
        pair_results=pair_results,
        latencies_ms=latencies,
        total_llm_calls=total_calls,
        llm_errors=llm_errors,
        notes=["Pure LLM baseline without deterministic pre-screening, regex cue merging, or CategoryMaster safety overrides."],
        extra={"mode": "live_llm_only"},
    )


def _fmt_pct(val: float | None) -> str:
    return "N/A" if val is None else f"{val * 100:.1f}%"


def _fmt_num(val: float | int | None, suffix: str = "") -> str:
    return "N/A" if val is None else f"{val}{suffix}"


def _render_markdown(report: dict[str, Any]) -> str:
    lines: list[str] = [
        "# Voice2Fix Hybrid NLP Evaluation Report",
        "",
        f"- **Dataset**: `{report['dataset']['path']}` (`data_origin={report['dataset']['data_origin']}`, `split={report['dataset']['split']}`)",
        f"- **Cases**: {report['dataset']['total_cases']} | **Duplicate pairs**: {report['dataset']['duplicate_pairs']} | **Non-duplicate pairs**: {report['dataset']['non_duplicate_pairs']}",
        f"- **Run mode**: `{report['environment']['run_mode']}` | **spaCy installed**: `{report['environment']['spacy_available']}` | **Live LLM keys configured**: `{report['environment']['live_llm_keys_configured']}`",
        f"- **Timestamp (UTC)**: `{report['generated_at']}`",
        "",
        "| Metric | Config A (LLM-Only) | Config B (spaCy / Deterministic) | Config C (Hybrid + Cross-Val) |",
        "|---|---:|---:|---:|",
    ]
    cfgs = report["configs"]
    keys_order = ("config_a_llm_only", "config_b_deterministic", "config_c_hybrid")

    def _cell(cfg_key: str, metric: str, fmt: str = "pct") -> str:
        c = cfgs[cfg_key]
        if c["status"] != "completed" or not c.get("metrics"):
            return f"SKIPPED ({c['status']})"
        v = c["metrics"].get(metric)
        if fmt == "pct":
            return _fmt_pct(v)
        if fmt == "ms":
            return _fmt_num(v, " ms")
        return _fmt_num(v)

    rows = [
        ("Status / Mode", None, "status"),
        ("Classification Acc (single-label)", "classification_accuracy_single_label", "pct"),
        ("Classification Acc (primary in GT)", "classification_accuracy_primary_any", "pct"),
        ("Macro Precision", "macro_precision", "pct"),
        ("Macro Recall", "macro_recall", "pct"),
        ("Macro F1", "macro_f1", "pct"),
        ("Multi-issue F1", "multi_issue_f1", "pct"),
        ("Location Accuracy (primary)", "location_extraction_accuracy", "pct"),
        ("Location Accuracy (exact)", "location_exact_taluka_locality_accuracy", "pct"),
        ("Required-field Exact Acc", "required_field_exact_accuracy", "pct"),
        ("Required-field Micro F1", "required_field_micro_f1", "pct"),
        ("Duplicate Precision (strict)", "duplicate_precision_strict", "pct"),
        ("Duplicate Recall (strict)", "duplicate_recall_strict", "pct"),
        ("Duplicate F1 (link or suggest)", "duplicate_f1_link_or_suggest", "pct"),
        ("Sensitive-case Recall", "sensitive_case_recall", "pct"),
        ("Unsafe Auto-routing Count (target 0)", "unsafe_auto_routing_count", "raw"),
        ("Human-review Frequency", "human_review_frequency", "pct"),
        ("Injection Detection Recall", "injection_detection_recall", "pct"),
        ("Duration Extraction Acc", "duration_extraction_accuracy", "pct"),
        ("Language Detection Acc", "language_detection_accuracy", "pct"),
        ("Avg Latency", "avg_latency_ms", "ms"),
        ("P95 Latency", "p95_latency_ms", "ms"),
        ("LLM Calls / Grievance", "llm_calls_per_grievance", "raw"),
    ]
    for label, metric, fmt in rows:
        if fmt == "status":
            vals = [f"`{cfgs[k].get('mode') or cfgs[k]['status']}`" for k in keys_order]
        else:
            vals = [_cell(k, metric, fmt) for k in keys_order]
        lines.append(f"| {label} | {vals[0]} | {vals[1]} | {vals[2]} |")

    lines.extend(["", "## Notes & Caveats"])
    for k in keys_order:
        c = cfgs[k]
        for note in c.get("notes") or []:
            lines.append(f"- **{c['config']}**: {note}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Benchmark Voice2Fix hybrid NLP pipelines honestly (no fabricated metrics).")
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument("--offline", action="store_true", help="Run offline deterministic benchmark only (skips Config A, runs Config C degraded without LLM).")
    mode_group.add_argument("--live-llm", action="store_true", help="Run Config A, B, and C with real configured LLM API keys.")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET_PATH, help="Path to evaluation dataset JSON.")
    parser.add_argument("--csv-dir", type=Path, default=DEFAULT_CSV_DIR, help="Path to docs/datasets CSV directory.")
    parser.add_argument("--out", type=Path, default=None, help="Optional path to write structured JSON report.")
    args = parser.parse_args(argv)

    live_llm = bool(args.live_llm)
    if not args.offline and not args.live_llm:
        # Default safely to --offline so accidental runs never incur external API calls.
        live_llm = False

    # Force isolated test environment BEFORE importing app modules.
    os.environ["APP_ENV"] = "test"
    os.environ["MONGODB_URI"] = ""
    if not live_llm:
        os.environ["LANGFUSE_ENABLED"] = "false"

    from app.core.config import get_settings
    from app.core.mongo import reset_mongo_for_tests

    get_settings.cache_clear()

    dataset = json.loads(args.dataset.read_text(encoding="utf-8"))
    slice_counts = dict(sorted(Counter(c["slice"] for c in dataset["cases"]).items()))
    spacy_available = importlib.util.find_spec("spacy") is not None

    has_live_keys = False
    if live_llm:
        from app.core.llm import get_llm_client

        has_live_keys = get_llm_client("intake").health().get("mode") == "live"

    db = None
    try:
        db, csv_required_fields, cat_meta = _seed_mongomock_db(args.csv_dir)

        cfg_a = _run_config_a_llm_only(
            dataset,
            csv_required_fields,
            cat_meta,
            live_llm=live_llm,
            has_live_keys=has_live_keys,
        )
        cfg_b = _run_config_b_deterministic(
            db,
            dataset,
            csv_required_fields,
            cat_meta,
            spacy_available=spacy_available,
        )
        cfg_c = _run_config_c_hybrid(
            db,
            dataset,
            csv_required_fields,
            cat_meta,
            use_llm=live_llm,
            spacy_available=spacy_available,
            has_live_keys=has_live_keys,
        )
    finally:
        if db is not None:
            db.close()
        reset_mongo_for_tests()

    report: dict[str, Any] = {
        "schema_version": "1.0.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "environment": {
            "run_mode": "live-llm" if live_llm else "offline",
            "database": "isolated_mongomock_in_memory",
            "qdrant_used": False,
            "translation_api_used": False,
            "spacy_available": spacy_available,
            "live_llm_keys_configured": has_live_keys if live_llm else None,
            "live_llm_keys_checked": live_llm,
        },
        "dataset": {
            "path": str(args.dataset),
            "data_origin": dataset.get("data_origin"),
            "split": dataset.get("split"),
            "total_cases": len(dataset["cases"]),
            "slice_counts": slice_counts,
            "duplicate_pairs": len(dataset.get("duplicate_pairs", [])),
            "non_duplicate_pairs": len(dataset.get("non_duplicate_pairs", [])),
        },
        "configs": {
            "config_a_llm_only": cfg_a,
            "config_b_deterministic": cfg_b,
            "config_c_hybrid": cfg_c,
        },
    }

    md = _render_markdown(report)
    print(md)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"\nSaved JSON report to: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
