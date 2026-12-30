"""Read-only Dataset Validator CLI for Voice2Fix CSV datasets.

Validates UTF-8-SIG decoding, trimming, duplicate IDs, extra/missing columns,
%m/%d/%Y dates, null resolution fields for unresolved rows, foreign-key joins,
policy invariants, and SHA-256 hashes across:
  - department_directory.csv
  - grievance_category_master.csv
  - mock_grievance_history.csv
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

BACKEND_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_ROOT.parent
DEFAULT_DATASETS_DIR = PROJECT_ROOT / "Database" / "datasets"

EXPECTED_HEADERS: dict[str, tuple[str, ...]] = {
    "department_directory.csv": (
        "department_id",
        "department_name",
        "service_scope",
        "jurisdiction_type",
        "jurisdiction_mapping",
        "contact_email",
        "contact_channel",
        "mock_webhook_id",
        "is_real_contact",
        "notes",
    ),
    "grievance_category_master.csv": (
        "category_id",
        "category",
        "subcategory",
        "responsible_department_id",
        "responsible_department",
        "default_assignee",
        "sla_days",
        "sensitive",
        "identity_hiding",
        "default_priority",
        "auto_resolution_allowed",
        "policy_note",
    ),
    "mock_grievance_history.csv": (
        "grievance_id",
        "complaint_text",
        "category_id",
        "category",
        "subcategory",
        "department_id",
        "broad_location_taluka",
        "broad_location_locality",
        "submission_date",
        "resolution_date",
        "status",
        "resolution_text",
        "citizen_feedback",
        "priority",
        "sla_days",
        "sensitive",
        "identity_hiding",
        "resolution_actor",
        "ai_auto_closed",
        "data_origin",
    ),
}

_TRUE_VALS = frozenset({"true", "1", "yes"})
_FALSE_VALS = frozenset({"false", "0", "no"})
_RESOLVED_STATUSES = frozenset({"resolved", "closed"})


def _parse_bool(raw: str) -> bool | None:
    low = raw.strip().lower()
    if low in _TRUE_VALS:
        return True
    if low in _FALSE_VALS:
        return False
    return None


def _parse_date(raw: str) -> tuple[datetime | None, bool]:
    val = raw.strip()
    if not val:
        return None, True
    try:
        return datetime.strptime(val, "%m/%d/%Y"), True
    except ValueError:
        return None, False


OPTIONAL_HEADERS: dict[str, tuple[str, ...]] = {
    "grievance_category_master.csv": ("required_fields",),
}


def _load_csv(path: Path, expected_cols: tuple[str, ...]) -> tuple[list[dict[str, str]], dict[str, Any], list[str]]:
    errors: list[str] = []
    if not path.is_file():
        return [], {"exists": False, "sha256": None, "row_count": 0}, [f"Missing file: {path.name}"]

    raw_bytes = path.read_bytes()
    file_sha = hashlib.sha256(raw_bytes).hexdigest()
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        return [], {"exists": True, "sha256": file_sha, "row_count": 0}, [f"{path.name}: UTF-8-SIG decode failed: {exc}"]

    reader = csv.DictReader(io.StringIO(text, newline=""))
    actual_headers = [h.strip() for h in (reader.fieldnames or [])]
    missing_cols = [c for c in expected_cols if c not in actual_headers]
    allowed_optional = OPTIONAL_HEADERS.get(path.name, ())
    extra_cols = [c for c in actual_headers if c not in expected_cols and c not in allowed_optional]
    if missing_cols:
        errors.append(f"{path.name}: missing columns {missing_cols}")
    if extra_cols:
        errors.append(f"{path.name}: unexpected header columns {extra_cols}")

    rows: list[dict[str, str]] = []
    extra_field_rows = 0
    trimmed_cells = 0
    for idx, row in enumerate(reader, start=2):
        if None in row and row[None]:
            extra_field_rows += 1
            errors.append(f"{path.name}: row {idx} has extra unnamed fields: {row[None]}")
        clean: dict[str, str] = {}
        for k, v in row.items():
            if k is None:
                continue
            key = k.strip()
            raw_val = "" if v is None else str(v)
            stripped_val = raw_val.strip()
            if stripped_val != raw_val:
                trimmed_cells += 1
            clean[key] = stripped_val
        rows.append(clean)

    meta = {
        "exists": True,
        "sha256": file_sha,
        "row_count": len(rows),
        "trimmed_cells": trimmed_cells,
        "extra_field_rows": extra_field_rows,
        "missing_columns": missing_cols,
        "extra_columns": extra_cols,
    }
    return rows, meta, errors


def validate_datasets(datasets_dir: Path) -> dict[str, Any]:
    """Validate all three Voice2Fix CSV datasets read-only and return structured JSON report."""
    errors: list[str] = []
    warnings: list[str] = []

    dept_rows, dept_meta, dept_errs = _load_csv(
        datasets_dir / "department_directory.csv", EXPECTED_HEADERS["department_directory.csv"]
    )
    cat_rows, cat_meta, cat_errs = _load_csv(
        datasets_dir / "grievance_category_master.csv", EXPECTED_HEADERS["grievance_category_master.csv"]
    )
    hist_rows, hist_meta, hist_errs = _load_csv(
        datasets_dir / "mock_grievance_history.csv", EXPECTED_HEADERS["mock_grievance_history.csv"]
    )
    errors.extend(dept_errs + cat_errs + hist_errs)

    # Combined dataset SHA-256
    combined_hash = hashlib.sha256()
    for fname, meta in (
        ("department_directory.csv", dept_meta),
        ("grievance_category_master.csv", cat_meta),
        ("mock_grievance_history.csv", hist_meta),
    ):
        combined_hash.update(f"{fname}:{meta.get('sha256') or ''}\n".encode("utf-8"))

    # Department primary key & duplicates
    dept_by_id: dict[str, dict[str, str]] = {}
    dup_depts: list[str] = []
    for r in dept_rows:
        did = r.get("department_id", "")
        if not did:
            errors.append("department_directory.csv: empty department_id")
            continue
        if did in dept_by_id:
            dup_depts.append(did)
        dept_by_id[did] = r
    if dup_depts:
        errors.append(f"department_directory.csv: duplicate department_id values: {sorted(set(dup_depts))}")

    # Category master PK, duplicates, FK -> dept, policy invariants
    cat_by_id: dict[str, dict[str, str]] = {}
    dup_cats: list[str] = []
    cat_dept_fk_failures = 0
    cat_policy_violations = 0
    for r in cat_rows:
        cid = r.get("category_id", "")
        if not cid:
            errors.append("grievance_category_master.csv: empty category_id")
            continue
        if cid in cat_by_id:
            dup_cats.append(cid)
        cat_by_id[cid] = r

        did = r.get("responsible_department_id", "")
        if did not in dept_by_id:
            cat_dept_fk_failures += 1
            errors.append(f"category {cid}: unknown responsible_department_id '{did}'")

        sens = _parse_bool(r.get("sensitive", ""))
        idh = _parse_bool(r.get("identity_hiding", ""))
        auto_ok = _parse_bool(r.get("auto_resolution_allowed", ""))
        if sens is None or idh is None or auto_ok is None:
            errors.append(f"category {cid}: invalid boolean value in policy columns")
        elif (sens or idh) and auto_ok:
            cat_policy_violations += 1
            errors.append(f"category {cid}: sensitive/identity_hiding category permits auto_resolution_allowed=TRUE")

        try:
            if int(r.get("sla_days", "")) <= 0:
                errors.append(f"category {cid}: sla_days must be > 0")
        except ValueError:
            errors.append(f"category {cid}: non-integer sla_days '{r.get('sla_days')}'")

    if dup_cats:
        errors.append(f"grievance_category_master.csv: duplicate category_id values: {sorted(set(dup_cats))}")

    # History PK, duplicates, dates, unresolved null checks, FK joins, policy invariants
    seen_grv: set[str] = set()
    dup_grv: list[str] = []
    bad_dates = 0
    bad_date_order = 0
    unresolved_with_date = 0
    unresolved_bad_actor = 0
    hist_cat_fk_failures = 0
    hist_dept_fk_failures = 0
    hist_mismatch_failures = 0
    hist_policy_violations = 0
    resolved_count = 0
    unresolved_count = 0
    sensitive_hist_count = 0

    for r in hist_rows:
        gid = r.get("grievance_id", "")
        if not gid:
            errors.append("mock_grievance_history.csv: empty grievance_id")
            continue
        if gid in seen_grv:
            dup_grv.append(gid)
        seen_grv.add(gid)

        sub_dt, sub_ok = _parse_date(r.get("submission_date", ""))
        res_dt, res_ok = _parse_date(r.get("resolution_date", ""))
        if not sub_ok or sub_dt is None:
            bad_dates += 1
            errors.append(f"{gid}: invalid submission_date '{r.get('submission_date')}'")
        if not res_ok:
            bad_dates += 1
            errors.append(f"{gid}: invalid resolution_date '{r.get('resolution_date')}'")
        if sub_dt is not None and res_dt is not None and res_dt < sub_dt:
            bad_date_order += 1
            errors.append(f"{gid}: resolution_date precedes submission_date")

        status_low = r.get("status", "").strip().lower()
        res_actor = r.get("resolution_actor", "").strip().upper()
        ai_closed = _parse_bool(r.get("ai_auto_closed", ""))
        sens = _parse_bool(r.get("sensitive", ""))
        idh = _parse_bool(r.get("identity_hiding", ""))
        if sens is None or idh is None or ai_closed is None:
            errors.append(f"{gid}: invalid boolean in sensitive/identity_hiding/ai_auto_closed")
            continue

        if status_low in _RESOLVED_STATUSES:
            resolved_count += 1
            if res_dt is None:
                warnings.append(f"{gid}: resolved/closed row missing resolution_date")
        else:
            unresolved_count += 1
            if res_dt is not None:
                unresolved_with_date += 1
                errors.append(f"{gid}: unresolved status '{r.get('status')}' has non-empty resolution_date")
            if res_actor != "NOT_RESOLVED" or ai_closed:
                unresolved_bad_actor += 1
                errors.append(f"{gid}: unresolved row has resolution_actor='{res_actor}' ai_auto_closed={ai_closed}")

        if sens or idh:
            sensitive_hist_count += 1
            if ai_closed or res_actor == "AI_SYSTEM":
                hist_policy_violations += 1
                errors.append(f"{gid}: sensitive/identity_hiding row closed by AI")

        cid = r.get("category_id", "")
        did = r.get("department_id", "")
        cat = cat_by_id.get(cid)
        if cat is None:
            hist_cat_fk_failures += 1
            errors.append(f"{gid}: unknown category_id '{cid}'")
        else:
            if did != cat.get("responsible_department_id"):
                hist_mismatch_failures += 1
                warnings.append(f"{gid}: historical department_id '{did}' != master '{cat.get('responsible_department_id')}'")
            if r.get("sla_days") != cat.get("sla_days"):
                hist_mismatch_failures += 1
                warnings.append(f"{gid}: historical sla_days '{r.get('sla_days')}' != master '{cat.get('sla_days')}'")
            if sens != _parse_bool(cat.get("sensitive", "")):
                hist_mismatch_failures += 1
                warnings.append(f"{gid}: historical sensitive drift with master category {cid}")
            if idh != _parse_bool(cat.get("identity_hiding", "")):
                hist_mismatch_failures += 1
                warnings.append(f"{gid}: historical identity_hiding drift with master category {cid}")

        if did not in dept_by_id:
            hist_dept_fk_failures += 1
            errors.append(f"{gid}: unknown department_id '{did}'")

    if dup_grv:
        errors.append(f"mock_grievance_history.csv: duplicate grievance_id values: {sorted(set(dup_grv))}")

    return {
        "ok": len(errors) == 0,
        "datasets_dir": str(datasets_dir),
        "combined_sha256": combined_hash.hexdigest(),
        "counts": {
            "departments": len(dept_rows),
            "categories": len(cat_rows),
            "history": len(hist_rows),
            "resolved_history": resolved_count,
            "unresolved_history": unresolved_count,
            "sensitive_history": sensitive_hist_count,
        },
        "files": {
            "department_directory.csv": dept_meta,
            "grievance_category_master.csv": cat_meta,
            "mock_grievance_history.csv": hist_meta,
        },
        "checks": {
            "duplicate_departments": len(dup_depts),
            "duplicate_categories": len(dup_cats),
            "duplicate_history": len(dup_grv),
            "category_to_department_fk_failures": cat_dept_fk_failures,
            "history_to_category_fk_failures": hist_cat_fk_failures,
            "history_to_department_fk_failures": hist_dept_fk_failures,
            "history_master_mismatch_failures": hist_mismatch_failures,
            "bad_dates": bad_dates,
            "bad_date_order": bad_date_order,
            "unresolved_with_resolution_date": unresolved_with_date,
            "unresolved_bad_actor_or_ai_flag": unresolved_bad_actor,
            "category_policy_violations": cat_policy_violations,
            "history_policy_violations": hist_policy_violations,
        },
        "warnings": warnings,
        "errors": errors,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate Voice2Fix CSV datasets (read-only).")
    parser.add_argument("--datasets-dir", type=Path, default=DEFAULT_DATASETS_DIR)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args(argv)

    report = validate_datasets(args.datasets_dir)
    rendered = json.dumps(report, indent=2)
    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
