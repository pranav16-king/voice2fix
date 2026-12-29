"""Read-only civic policy snapshot validation and case preview.

No database writes or case transitions occur here. CSV IDs remain strings.
"""
from __future__ import annotations

import csv
import io
import math
from datetime import date, timedelta
from typing import Any

FILES = ("department_directory.csv", "grievance_category_master.csv", "fields.csv", "local_rules.csv")
ALIASES = {
    "fields.csv": {
        "field_id": ("field_key", "field_name"),
        "field_type": ("data_type", "type"),
        "prompt": ("question", "question_text"),
        "min_value": ("min",),
        "max_value": ("max",),
        "allowed_values": ("options",),
    },
    "local_rules.csv": {
        "department_id": ("override_department_id", "effective_department_id"),
        "sla_days": ("override_sla_days", "sla_days_override"),
    },
}


class SnapshotError(ValueError):
    def __init__(self, file: str, row: int, field: str, reason: str):
        self.issue = {"file": file, "row": row, "field": field, "reason": reason}
        super().__init__(f"{file}:{row} {field}: {reason}")


def _read(files: dict[str, str], name: str, required: tuple[str, ...]) -> list[tuple[int, dict[str, str]]]:
    if name not in files:
        raise SnapshotError(name, 1, "", "Missing configuration file")
    reader = csv.DictReader(io.StringIO(files[name].lstrip("\ufeff")))
    if reader.fieldnames:
        headers = [h.strip() for h in reader.fieldnames]
        for canonical, aliases in ALIASES.get(name, {}).items():
            if canonical not in headers:
                matches = [i for i, h in enumerate(headers) if h in aliases]
                if len(matches) == 1:
                    headers[matches[0]] = canonical
        reader.fieldnames = headers
    if not reader.fieldnames or not set(required).issubset(reader.fieldnames):
        raise SnapshotError(name, 1, "header", "Required columns: " + ", ".join(required))
    if len(reader.fieldnames) != len(set(reader.fieldnames)):
        raise SnapshotError(name, 1, "header", "Duplicate column")
    result = []
    try:
        for row in reader:
            if None in row:
                raise SnapshotError(name, reader.line_num, "", "Unexpected extra column")
            result.append((reader.line_num, {k: (v or "").strip() for k, v in row.items()}))
    except csv.Error as exc:
        raise SnapshotError(name, reader.line_num, "", "Invalid CSV") from exc
    return result


def _bool(value: str, file: str, row: int, field: str) -> bool:
    if value.lower() not in {"true", "false"}:
        raise SnapshotError(file, row, field, "Expected True or False")
    return value.lower() == "true"


def _positive(value: str, file: str, row: int, field: str) -> int:
    try:
        n = int(value)
    except ValueError:
        n = 0
    if n <= 0:
        raise SnapshotError(file, row, field, "Expected a positive integer")
    return n


def _insert(index: dict, key: Any, value: Any, file: str, row: int, field: str) -> None:
    if not key or isinstance(key, tuple) and not all(key):
        raise SnapshotError(file, row, field, "Empty key")
    if key in index:
        raise SnapshotError(file, row, field, "Duplicate key")
    index[key] = value


def validate_snapshot(files: dict[str, str]) -> dict[str, Any]:
    """Validate a complete candidate and return normalized lookup tables.

    Errors identify the first invalid row. Callers retain the current policy.
    Evaluation cases are intentionally never read as configuration.
    """
    departments, fields, categories, rules = {}, {}, {}, {}
    f = FILES[0]
    for n, row in _read(files, f, ("department_id",)):
        _insert(departments, row["department_id"], row, f, n, "department_id")
    f = FILES[2]
    for n, row in _read(files, f, ("field_id", "field_type", "prompt")):
        kind = row["field_type"].lower()
        if kind not in {"text", "integer", "boolean", "enum"}:
            raise SnapshotError(f, n, "field_type", "Unknown field type")
        field = dict(row, field_type=kind)
        if kind == "integer":
            field["min_value"] = _positive(row.get("min_value", ""), f, n, "min_value")
            field["max_value"] = _positive(row.get("max_value", ""), f, n, "max_value")
            if field["min_value"] > field["max_value"]:
                raise SnapshotError(f, n, "max_value", "Maximum below minimum")
        if kind == "enum":
            field["choices"] = [v.strip() for v in row.get("allowed_values", "").split("|") if v.strip()]
            if not field["choices"] or len(set(field["choices"])) != len(field["choices"]):
                raise SnapshotError(f, n, "allowed_values", "Expected unique pipe-separated choices")
        if not row["prompt"]:
            raise SnapshotError(f, n, "prompt", "Question prompt is required")
        _insert(fields, row["field_id"], field, f, n, "field_id")
    f = FILES[1]
    required = ("category_id", "responsible_department_id", "sla_days", "sensitive", "identity_hiding", "auto_resolution_allowed", "required_fields")
    for n, row in _read(files, f, required):
        dept = row["responsible_department_id"]
        if dept not in departments:
            raise SnapshotError(f, n, "responsible_department_id", "Unknown department")
        cat = dict(row)
        cat["sla_days"] = _positive(row["sla_days"], f, n, "sla_days")
        for key in ("sensitive", "identity_hiding", "auto_resolution_allowed"):
            cat[key] = _bool(row[key], f, n, key)
        if cat["auto_resolution_allowed"] and (cat["sensitive"] or cat["identity_hiding"]):
            raise SnapshotError(f, n, "auto_resolution_allowed", "Protected category cannot allow automatic resolution")
        cat["required_fields"] = [v.strip() for v in row["required_fields"].split("|") if v.strip()]
        for key in cat["required_fields"]:
            if key not in fields:
                raise SnapshotError(f, n, "required_fields", f"Unknown field {key}")
        hours = row.get("escalation_hours", "") or "24|12"
        parts = hours.split("|")
        if len(parts) != 2:
            raise SnapshotError(f, n, "escalation_hours", "Expected supervisor|senior hours")
        cat["escalation_hours"] = [_positive(v.strip(), f, n, "escalation_hours") for v in parts]
        mode = row.get("evidence_mode", "") or "original"
        if mode not in {"original", "before_after", "officer_note"}:
            raise SnapshotError(f, n, "evidence_mode", "Unknown evidence mode")
        cat["evidence_mode"] = mode
        _insert(categories, row["category_id"], cat, f, n, "category_id")
    f = FILES[3]
    for n, row in _read(files, f, ("category_id", "taluka", "department_id", "sla_days", "require_review")):
        if row["category_id"] not in categories:
            raise SnapshotError(f, n, "category_id", "Unknown category")
        if row["department_id"] not in departments:
            raise SnapshotError(f, n, "department_id", "Unknown department")
        rule = dict(row, sla_days=_positive(row["sla_days"], f, n, "sla_days"),
                    require_review=_bool(row["require_review"], f, n, "require_review"))
        _insert(rules, (row["category_id"], row["taluka"]), rule, f, n, "category_id|taluka")
    if not departments or not fields or not categories:
        raise SnapshotError("snapshot", 1, "", "Departments, fields and categories must be nonempty")
    return {"departments": departments, "fields": fields, "categories": categories, "rules": rules}


def _valid_answer(field: dict[str, Any], value: Any) -> bool:
    kind = field["field_type"]
    if kind == "text":
        return isinstance(value, str) and bool(value.strip())
    if kind == "boolean":
        return isinstance(value, bool)
    if kind == "integer":
        whole = type(value) is int or (type(value) is float and math.isfinite(value) and value.is_integer())
        return whole and field["min_value"] <= value <= field["max_value"]
    return isinstance(value, str) and value in field["choices"]


def preview_case(snapshot: dict[str, Any], *, version: str, category_id: str, taluka: str,
                 submitted_on: date, answers: dict[str, Any]) -> dict[str, Any]:
    """Resolve a confirmed category and location without modifying a case."""
    if category_id not in snapshot["categories"]:
        raise ValueError("Unknown category_id")
    cat = snapshot["categories"][category_id]
    rule = snapshot["rules"].get((category_id, taluka))
    department = rule["department_id"] if rule else cat["responsible_department_id"]
    days = rule["sla_days"] if rule else cat["sla_days"]
    questions = []
    for key in cat["required_fields"]:
        field = snapshot["fields"][key]
        if key not in answers or not _valid_answer(field, answers[key]):
            questions.append({"field_id": key, "prompt": field["prompt"], "field_type": field["field_type"],
                              "reason": "missing" if key not in answers else "invalid"})
    return {"version": version, "category_id": category_id, "department_id": department,
            "department": snapshot["departments"][department].get("department_name", department), "sla_days": days,
            "due_on": (submitted_on + timedelta(days=days)).isoformat(),
            "local_rule_applied": rule is not None,
            "require_review": bool(cat["sensitive"] or cat["identity_hiding"] or
                                   not cat["auto_resolution_allowed"] or (rule and rule["require_review"])),
            "identity_hiding": cat["identity_hiding"], "questions": questions,
            "evidence_mode": cat["evidence_mode"], "escalation_hours": cat["escalation_hours"]}
