"""Configurable citizen-field definitions carried by an orchestration policy.

Definitions are plain data: a fixed set of types and checks, never expressions
or patterns, so an uploaded policy cannot execute anything.
"""

from __future__ import annotations

import math
import re
from datetime import date
from typing import Any

FIELD_TYPES = ("text", "number", "boolean", "date", "choice")
_NAME = re.compile(r"^[a-z][a-z0-9_]{1,39}$")
_KEYS = {"name", "type", "required", "label", "description", "question", "allowed_values", "validation", "visible_when", "categories"}
_CHECKS = {"text": {"min_length", "max_length"}, "number": {"min", "max"}}


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def validate_field_definitions(definitions: Any) -> list[str]:
    if not isinstance(definitions, list):
        return ["field_definitions must be a list."]
    errors: list[str] = []
    names: set[str] = set()
    for index, item in enumerate(definitions):
        at = f"field_definitions[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{at} must be an object.")
            continue
        unknown = sorted(set(item) - _KEYS)
        if unknown:
            errors.append(f"{at} has unknown key(s): {', '.join(unknown)}.")
        name = item.get("name")
        if not isinstance(name, str) or not _NAME.match(name):
            errors.append(f"{at}.name must be lower_snake_case (2-40 characters).")
        elif name in names:
            errors.append(f"{at}.name '{name}' is defined twice.")
        else:
            names.add(name)
        kind = item.get("type")
        if kind not in FIELD_TYPES:
            errors.append(f"{at}.type must be one of {', '.join(FIELD_TYPES)}.")
            continue
        if not str(item.get("label") or "").strip():
            errors.append(f"{at}.label is required.")
        if "question" in item and (not isinstance(item["question"], str) or not item["question"].strip()):
            errors.append(f"{at}.question must be a non-empty string when supplied.")
        if "required" in item and not isinstance(item["required"], bool):
            errors.append(f"{at}.required must be a boolean.")
        choices = item.get("allowed_values")
        if kind == "choice":
            if not isinstance(choices, list) or not choices or not all(isinstance(c, str) and c.strip() for c in choices):
                errors.append(f"{at}.allowed_values must be a non-empty list of strings.")
        elif choices is not None:
            errors.append(f"{at}.allowed_values is only valid for type 'choice'.")
        checks = item.get("validation", {})
        if not isinstance(checks, dict) or set(checks) - _CHECKS.get(kind, set()) or not all(map(_is_number, checks.values())):
            errors.append(f"{at}.validation allows numeric {sorted(_CHECKS.get(kind, set())) or 'no checks'} for type '{kind}'.")
        when = item.get("visible_when")
        if when is not None and (not isinstance(when, dict) or set(when) != {"field", "equals"}):
            errors.append(f"{at}.visible_when must be {{'field': ..., 'equals': ...}}.")
        if "categories" in item and not (isinstance(item["categories"], list) and all(isinstance(c, str) for c in item["categories"])):
            errors.append(f"{at}.categories must be a list of category codes or IDs.")
    for index, item in enumerate(definitions):
        when = item.get("visible_when") if isinstance(item, dict) else None
        if isinstance(when, dict) and when.get("field") not in names - {item.get("name")}:
            errors.append(f"field_definitions[{index}].visible_when refers to an undefined field.")
    return errors


def applies(definition: dict[str, Any], *, category: str, category_id: str, values: dict[str, Any]) -> bool:
    """Whether this field is asked for a grievance of this category, given earlier answers."""
    scope = {str(c).upper() for c in definition.get("categories") or []}
    if scope and not scope & {category.upper(), category_id.upper()}:
        return False
    when = definition.get("visible_when")
    return not when or str(values.get(when["field"], "")).strip().lower() == str(when["equals"]).strip().lower()


def check_value(definition: dict[str, Any], value: Any) -> tuple[Any, str | None]:
    """Return ``(clean value, None)`` or ``(None, plain-language error)``."""
    label = str(definition.get("label") or definition.get("name"))
    kind = definition.get("type")
    text = str(value if value is not None else "").strip()
    if not text:
        return None, f"{label} is required."
    checks = definition.get("validation") or {}
    if kind == "number":
        try:
            number = float(text)
        except ValueError:
            return None, f"{label} must be a number."
        if not math.isfinite(number):
            return None, f"{label} must be a finite number."
        if not (checks.get("min", number) <= number <= checks.get("max", number)):
            return None, f"{label} is outside the allowed range."
        return number, None
    if kind == "boolean":
        if text.lower() in {"true", "yes", "1"}:
            return True, None
        if text.lower() in {"false", "no", "0"}:
            return False, None
        return None, f"{label} must be yes or no."
    if kind == "date":
        try:
            return date.fromisoformat(text).isoformat(), None
        except ValueError:
            return None, f"{label} must be a date (YYYY-MM-DD)."
    if kind == "choice":
        for choice in definition.get("allowed_values") or []:
            if choice.strip().lower() == text.lower():
                return choice, None
        return None, f"{label} must be one of the listed options."
    if not (checks.get("min_length", 1) <= len(text) <= checks.get("max_length", 2000)):
        return None, f"{label} has the wrong length."
    return text, None
