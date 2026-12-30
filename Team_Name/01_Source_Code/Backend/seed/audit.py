"""Read-only CSV preflight. Run python -m seed.audit [dataset_directory]."""
import argparse
import csv
import json
from collections import Counter
from datetime import datetime
from pathlib import Path


def read_rows(path: Path, fields: str, booleans: str = "", optional: tuple = ()):
    required = set(fields.split())
    rows = []
    seen = set()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        headers = next(([s.strip() for s in line] for line in reader if any(s.strip() for s in line)), [])
        names = [s for s in headers if s and not s.lower().startswith("unnamed:")]
        if len(names) != len(set(names)) or required.difference(names):
            raise ValueError(f"{path.name}: duplicate headers or missing {sorted(required.difference(names))}")
        for line in reader:
            if not any(s.strip() for s in line):
                continue
            where = f"{path.name}:{reader.line_num}"
            if len(line) != len(headers) or any(v.strip() for k, v in zip(headers, line) if k not in names):
                raise ValueError(f"{where}: unexpected column data or row width")
            row = {k: v for k, v in zip(headers, line) if k in names}
            for key in required.difference(optional):
                if not row[key].strip():
                    raise ValueError(f"{where}: missing {key}")
            for key in booleans.split():
                if row[key].strip().upper() not in {"TRUE", "FALSE"}:
                    raise ValueError(f"{where}: invalid boolean {key}")
            for key in required:
                if key.endswith("_id"):
                    row[key] = row[key].strip()
            identifier = row[fields.split()[0]]
            if identifier in seen:
                raise ValueError(f"{where}: duplicate ID {identifier}")
            seen.add(identifier)
            rows.append(row)
    if not rows:
        raise ValueError(f"{path.name}: empty dataset")
    return rows


def compute_history_master_drift(categories: list[dict[str, str]], history: list[dict[str, str]]) -> dict[str, int]:
    """Count historical rows whose archived attributes differ from the current category master."""
    leaves = {c["category_id"]: c for c in categories}
    policy = {"department_id": "responsible_department_id", "priority": "default_priority"}
    mismatches: Counter[str] = Counter()
    for row in history:
        leaf = leaves.get(row["category_id"])
        if leaf is None:
            continue
        for key in ("category", "subcategory", "department_id", "priority", "sla_days", "sensitive", "identity_hiding"):
            if row[key].strip().upper() != leaf[policy.get(key, key)].strip().upper():
                mismatches[key] += 1
    return dict(mismatches)


def load_datasets(directory: Path, *, optional_history=False, strict_history_match=False):
    departments = read_rows(
        directory / "department_directory.csv",
        "department_id department_name service_scope jurisdiction_type jurisdiction_mapping "
        "contact_email contact_channel mock_webhook_id is_real_contact notes", "is_real_contact",
    )
    categories = read_rows(
        directory / "grievance_category_master.csv",
        "category_id category subcategory responsible_department_id responsible_department "
        "default_assignee sla_days sensitive identity_hiding default_priority auto_resolution_allowed policy_note",
        "sensitive identity_hiding auto_resolution_allowed",
    )
    history_path = directory / "mock_grievance_history.csv"
    history = [] if optional_history and not history_path.exists() else read_rows(
        history_path,
        "grievance_id complaint_text category_id category subcategory department_id broad_location_taluka "
        "broad_location_locality submission_date resolution_date status resolution_text citizen_feedback "
        "priority sla_days sensitive identity_hiding resolution_actor ai_auto_closed data_origin",
        "sensitive identity_hiding ai_auto_closed", ("resolution_date", "resolution_text"),
    )
    directory_names = {d["department_id"]: d["department_name"].strip() for d in departments}
    pairs = set()
    for leaf in categories:
        pair = (leaf["category"].strip(), leaf["subcategory"].strip())
        if pair in pairs or int(leaf["sla_days"]) <= 0:
            raise ValueError(f"{leaf['category_id']}: duplicate category pair or invalid SLA")
        pairs.add(pair)
        if directory_names.get(leaf["responsible_department_id"]) != leaf["responsible_department"].strip():
            raise ValueError(f"{leaf['category_id']}: unknown department or name mismatch")

    leaves = {c["category_id"]: c for c in categories}
    for row in history:
        identifier = row["grievance_id"]
        if row["category_id"] not in leaves:
            raise ValueError(f"{identifier}: unknown category_id")
        if row["department_id"] not in directory_names:
            raise ValueError(f"{identifier}: unknown department_id")
        for field in ("submission_date", "resolution_date"):
            if row[field].strip():
                try:
                    datetime.strptime(row[field].strip(), "%m/%d/%Y")
                except ValueError as exc:
                    raise ValueError(f"{identifier}: invalid {field}") from exc
    mismatches = compute_history_master_drift(categories, history)
    if strict_history_match and mismatches:
        raise ValueError(f"History differs from master: {mismatches}")
    return departments, categories, history


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?", default=Path(__file__).resolve().parents[2] / "Database/datasets")
    departments, categories, history = load_datasets(parser.parse_args().directory)
    print(json.dumps({
        "departments": len(departments),
        "mapped_departments": len({c["responsible_department_id"] for c in categories}),
        "parents": len({c["category"] for c in categories}),
        "leaves": len(categories),
        "history": len(history),
        "origins": Counter(r["data_origin"] for r in history),
        "history_master_drift": compute_history_master_drift(categories, history),
    }, indent=2))
