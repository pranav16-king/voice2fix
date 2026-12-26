"""Centralized, explainable grievance priority engine & unified analysis snapshot builder.

Single source of truth shared by:
- Draft creation & updates (intake agent)
- Draft serialization (mobile & web preview)
- Citizen confirmation / submission hand-off
- Policy evaluation & reassessment (Agent 2)

Design invariants:
- Duplicate report counts are NEVER an input to priority scoring (D-07 / RT-05).
- Missing facts (e.g., affected households) are NEVER assumed to be large; they are
  listed explicitly under ``unknown_factors``.
- Concepts remain strictly separated:
  ``severity``, ``urgency``, ``safety_risk``, ``priority``/``priority_score``,
  ``sensitive``/``identity_hiding``, ``routing_eligibility``, ``sla_breach_risk``,
  and classification ``confidence``.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from app.core.nlp import extract_duration_and_households, format_affected_people, parse_affected_input

POLICY_ENGINE_VERSION = "priority-engine-v2"

# Matches the existing project-wide authoritative bands used across backend Policy,
# Command Centre (commandCentre.ts), Department Portal (department.ts), and maps (nandedGeo.ts).
DEFAULT_PRIORITY_THRESHOLDS: dict[str, float] = {
    "medium_min": 35.0,
    "high_min": 60.0,
    "critical_min": 80.0,
}

# Factor weights sum strictly to 1.00.
_WEIGHT_SEVERITY = 0.40
_WEIGHT_URGENCY = 0.25
_WEIGHT_SAFETY_RISK = 0.20
_WEIGHT_SERVICE_IMPACT = 0.15

_LEVEL_RANK = {"LOW": 1, "MEDIUM": 2, "MODERATE": 2, "HIGH": 3, "CRITICAL": 4}
_LEVEL_VALUE = {"LOW": 0.25, "MEDIUM": 0.50, "MODERATE": 0.50, "HIGH": 0.75, "CRITICAL": 1.00}

# Immediate physical / public-safety hazards (never triggered by plain location nouns like "road" or "school").
_CRITICAL_SAFETY_PATTERNS = (
    r"\blive\s+wire\b",
    r"\bexposed\s+(?:electric(?:al)?\s+)?wire\b",
    r"\belectric\s+shock\b",
    r"\belectrocution\b",
    r"\bgas\s+leak\b",
    r"\bfire\b",
    r"\bbuilding\s+collapse\b",
    r"\bbridge\s+collapse\b",
    r"\bassault\b",
    r"\bharassment\b",
    r"\bthreat(?:en(?:ing|ed)?)?\b",
    r"\bchild\s+safety\b",
    r"\bminor\s+(?:abuse|harassment|safety)\b",
    r"\bopen\s+manhole\b",
    r"\bflood(?:ed|ing)?\s+(?:houses?|homes?|hospital|school)\b",
)
_HIGH_SAFETY_PATTERNS = (
    r"\bcontaminated\s+water\b",
    r"\bsewage\s+(?:overflow|mixing|in\s+drinking)\b",
    r"\bsparking\b",
    r"\bshort\s+circuit\b",
    r"\baccident\s+(?:occurred|happened|risk)\b",
    r"\bdeep\s+pothole\b",
    r"\bfallen\s+(?:tree|pole|cable)\b",
)
_MODERATE_HAZARD_PATTERNS = (
    r"\bslippery\b",
    r"\bslipping\b",
    r"\bwaterlogging\b",
    r"\bstagnant\s+water\b",
    r"\boverflow(?:ing)?\b",
    r"\bmosquito\b",
)
_ESSENTIAL_SERVICE_INTERRUPTION_PATTERNS = (
    r"\bno\s+water\b",
    r"\bwater\s+supply\s+(?:cut|stop|stopped|interrupted|disrupted|off)\b",
    r"\bpower\s+(?:cut|outage|failure|off)\b",
    r"\bno\s+electricity\b",
    r"\bblackout\b",
    r"\bblocked\s+road\b",
    r"\bhospital\s+access\b",
    r"\bambulance\s+blocked\b",
)
_CONTINUOUS_FLOW_RE = re.compile(
    r"\b(?:continuously|non[\s-]?stop|since\s+\d+\s+days?|still\s+leaking|wasting\s+water|flowing\s+on\s+the\s+road)\b",
    re.IGNORECASE,
)
_DURATION_DAYS_RE = re.compile(r"(\d+)\s*day", re.IGNORECASE)
_DURATION_HOURS_RE = re.compile(r"(\d+)\s*(?:hour|hr)", re.IGNORECASE)
_DURATION_WEEKS_RE = re.compile(r"(\d+)\s*week", re.IGNORECASE)
_DURATION_MONTHS_RE = re.compile(r"(\d+)\s*month", re.IGNORECASE)


def _clamp(val: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, float(val)))


def resolve_priority_thresholds(policy_config: Any | None = None) -> dict[str, float]:
    """Read configurable priority thresholds from PolicyConfig.config_json, else defaults."""
    raw = {}
    if policy_config is not None:
        cfg_json = getattr(policy_config, "config_json", None)
        if isinstance(cfg_json, dict) and isinstance(cfg_json.get("priority_thresholds"), dict):
            raw = cfg_json["priority_thresholds"]
    med = float(raw.get("medium_min", DEFAULT_PRIORITY_THRESHOLDS["medium_min"]))
    high = float(raw.get("high_min", DEFAULT_PRIORITY_THRESHOLDS["high_min"]))
    crit = float(raw.get("critical_min", DEFAULT_PRIORITY_THRESHOLDS["critical_min"]))
    if not (0 < med < high < crit <= 100):
        return dict(DEFAULT_PRIORITY_THRESHOLDS)
    return {"medium_min": med, "high_min": high, "critical_min": crit}


def score_to_priority_band(score: float, thresholds: dict[str, float] | None = None) -> str:
    th = thresholds or DEFAULT_PRIORITY_THRESHOLDS
    val = float(score)
    if val >= th["critical_min"]:
        return "CRITICAL"
    if val >= th["high_min"]:
        return "HIGH"
    if val >= th["medium_min"]:
        return "MEDIUM"
    return "LOW"


def _duration_days_from_text(duration_text: str | None) -> float | None:
    txt = (duration_text or "").strip().lower()
    if not txt:
        return None
    m = _DURATION_MONTHS_RE.search(txt)
    if m:
        return float(int(m.group(1)) * 30)
    m = _DURATION_WEEKS_RE.search(txt)
    if m:
        return float(int(m.group(1)) * 7)
    m = _DURATION_DAYS_RE.search(txt)
    if m:
        return float(int(m.group(1)))
    m = _DURATION_HOURS_RE.search(txt)
    if m:
        return round(int(m.group(1)) / 24.0, 2)
    return None


def _matches_any(text: str, patterns: tuple[str, ...]) -> str | None:
    for pat in patterns:
        m = re.search(pat, text, flags=re.IGNORECASE)
        if m:
            return m.group(0)
    return None


def _level_from_score(val: float) -> str:
    if val >= 0.85:
        return "CRITICAL"
    if val >= 0.65:
        return "HIGH"
    if val >= 0.40:
        return "MODERATE"
    return "LOW"


def compute_priority(
    *,
    master_row: Any | None,
    urgency: str | None,
    text_en: str,
    original_text: str = "",
    location: str = "",
    duration_text: str | None = None,
    issue_duration: dict[str, Any] | None = None,
    affected_people: dict[str, Any] | None = None,
    affected_households: int | None = None,
    affected_scope: str | None = None,
    vulnerable_population_confirmed: bool = False,
    environmental_impact_confirmed: bool = False,
    has_verified_evidence: bool = False,
    incident_escalated: bool = False,
    policy_config: Any | None = None,
) -> dict[str, Any]:
    """Compute explainable, deterministic priority without inventing missing factors.

    Duplicate submission count is strictly excluded (D-07 / RT-05).
    """
    thresholds = resolve_priority_thresholds(policy_config)
    combined = " ".join(part for part in (text_en, original_text, location) if part).strip()
    lower = combined.lower()

    # Extract duration & affected people/households without fabricating numbers or conflating households with people.
    affected_scope_tier: str | None = None
    affected_households_unit: str | None = None
    if affected_scope is not None:
        parsed_aff = parse_affected_input(affected_scope)
        if affected_people is None and parsed_aff.get("affected_people"):
            affected_people = parsed_aff["affected_people"]
        if affected_households is None and parsed_aff.get("affected_households") is not None:
            affected_households = int(parsed_aff["affected_households"])  # type: ignore[arg-type]
            affected_households_unit = parsed_aff.get("affected_households_unit")
        affected_scope = parsed_aff.get("affected_scope")
        affected_scope_tier = parsed_aff.get("affected_scope_tier")
    if issue_duration is None and duration_text is None or (affected_people is None and affected_households is None and not affected_scope):
        extracted_dh = extract_duration_and_households(combined)
        if issue_duration is None and extracted_dh.get("issue_duration"):
            issue_duration = extracted_dh["issue_duration"]
        if duration_text is None:
            duration_text = extracted_dh.get("duration_text")
        if affected_people is None and extracted_dh.get("affected_people"):
            affected_people = extracted_dh["affected_people"]
        if affected_households is None and extracted_dh.get("affected_households") is not None:
            affected_households = int(extracted_dh["affected_households"])  # type: ignore[arg-type]
            affected_households_unit = extracted_dh.get("affected_households_unit")
        if not affected_scope and extracted_dh.get("affected_scope"):
            affected_scope = str(extracted_dh["affected_scope"])
            affected_scope_tier = (
                str(extracted_dh["affected_scope_tier"])
                if extracted_dh.get("affected_scope_tier")
                else None
            )
    if issue_duration and not duration_text:
        duration_text = issue_duration.get("display")
    if affected_households is not None and not affected_scope:
        unit_lbl = affected_households_unit or ("household" if affected_households == 1 else "households")
        affected_scope = f"{affected_households} {unit_lbl}"

    urg_norm = (urgency or "MEDIUM").strip().upper()
    if urg_norm not in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}:
        urg_norm = "MEDIUM"
    urgency_val = _LEVEL_VALUE[urg_norm]

    reasons: list[str] = []
    unknown_factors: list[str] = []

    # 1. Safety risk (strictly grounded in hazard wording — never bare nouns like "road" or "school").
    crit_hit = _matches_any(lower, _CRITICAL_SAFETY_PATTERNS)
    high_hit = _matches_any(lower, _HIGH_SAFETY_PATTERNS)
    mod_hit = _matches_any(lower, _MODERATE_HAZARD_PATTERNS)
    if crit_hit:
        safety_val = 0.95
        reasons.append(f"Immediate public safety risk indicator detected ('{crit_hit}')")
    elif high_hit:
        safety_val = 0.72
        reasons.append(f"Elevated safety/health risk indicator detected ('{high_hit}')")
    elif mod_hit:
        safety_val = 0.42
        reasons.append(f"Localized hazard indicator noted ('{mod_hit}')")
    else:
        safety_val = 0.20
        reasons.append("No confirmed immediate public safety hazard")
    safety_risk = _level_from_score(safety_val)

    # 2. Issue severity (derived from category baseline + verified hazard/interruption facts).
    default_pri = str(getattr(master_row, "default_priority", None) or "MEDIUM").strip().upper()
    sev_base_map = {"LOW": 0.30, "MEDIUM": 0.50, "HIGH": 0.65, "CRITICAL": 0.90}
    severity_val = sev_base_map.get(default_pri, 0.50)
    if master_row is not None:
        cat_label = f"{getattr(master_row, 'category', '')} > {getattr(master_row, 'subcategory', '')}".strip(" >")
        reasons.append(f"Category baseline ({cat_label}) default is {default_pri}")

    interruption_hit = _matches_any(lower, _ESSENTIAL_SERVICE_INTERRUPTION_PATTERNS)
    if crit_hit:
        severity_val = max(severity_val, 0.92)
    elif high_hit:
        severity_val = max(severity_val, 0.76)
    elif interruption_hit:
        severity_val = max(severity_val, 0.70)
        reasons.append(f"Essential service interruption reported ('{interruption_hit}')")
    elif _CONTINUOUS_FLOW_RE.search(lower):
        severity_val = max(severity_val, 0.58)
        reasons.append("Continuous ongoing issue/wastage reported")

    if vulnerable_population_confirmed:
        severity_val = _clamp(severity_val + 0.12)
        reasons.append("Confirmed vulnerable population impacted")
    if environmental_impact_confirmed:
        severity_val = _clamp(severity_val + 0.08)
        reasons.append("Confirmed environmental impact reported")
    if incident_escalated:
        severity_val = _clamp(severity_val + 0.10)
        reasons.append("Authorized incident escalation active")
    if has_verified_evidence:
        reasons.append("Supporting evidence attached (does not inflate priority on its own)")

    severity_val = round(_clamp(severity_val), 3)
    severity_label = _level_from_score(severity_val)

    # 3. Service & scope impact (duration + confirmed affected people/households/scope — never assumes missing population!).
    impact_val = 0.25
    dur_days: float | None = None
    if isinstance(issue_duration, dict) and issue_duration.get("normalized_days") is not None:
        try:
            dur_days = float(issue_duration["normalized_days"])
        except (TypeError, ValueError):
            dur_days = None
    if dur_days is None:
        dur_days = _duration_days_from_text(duration_text)
    if dur_days is not None:
        if dur_days >= 7:
            impact_val += 0.35
            reasons.append(f"Prolonged duration reported ({duration_text})")
        elif dur_days >= 3:
            impact_val += 0.25
            reasons.append(f"Multi-day duration reported ({duration_text})")
        elif dur_days >= 1:
            impact_val += 0.12
            reasons.append(f"Ongoing duration reported ({duration_text})")
    else:
        unknown_factors.append("Exact duration of the issue")

    # Derive scoring headcount without mutating stored affected_people.count for ranges/unknowns.
    scoring_people: float | None = None
    people_display = format_affected_people(affected_people)
    if isinstance(affected_people, dict):
        if isinstance(affected_people.get("count"), int) and affected_people["count"] > 0:
            scoring_people = float(affected_people["count"])
        elif isinstance(affected_people.get("minimum"), int) and isinstance(affected_people.get("maximum"), int):
            scoring_people = (affected_people["minimum"] + affected_people["maximum"]) / 2.0
        elif isinstance(affected_people.get("minimum"), int) and affected_people["minimum"] > 0:
            scoring_people = float(affected_people["minimum"])

    if scoring_people is not None and scoring_people > 0:
        if scoring_people >= 100:
            impact_val += 0.40
        elif scoring_people >= 25:
            impact_val += 0.28
        elif scoring_people >= 5:
            impact_val += 0.16
        else:
            impact_val += 0.08
        reasons.append(f"Confirmed people affected: {people_display}")
    elif affected_households is not None and affected_households > 0:
        if affected_households >= 100:
            impact_val += 0.40
        elif affected_households >= 25:
            impact_val += 0.28
        elif affected_households >= 5:
            impact_val += 0.16
        else:
            impact_val += 0.08
        reasons.append(f"Confirmed affected households/units: {affected_scope}")
        unknown_factors.append("Exact number of affected people (household/unit count reported)")
    elif affected_scope_tier == "wide" and affected_scope:
        impact_val += 0.28
        reasons.append(f"Confirmed wide affected scope: {affected_scope}")
        unknown_factors.append("Exact affected headcount (descriptive scope provided)")
    elif affected_scope_tier == "institutional" and affected_scope:
        impact_val += 0.22
        reasons.append(f"Confirmed affected scope: {affected_scope}")
        unknown_factors.append("Exact affected headcount (descriptive scope provided)")
    elif affected_scope:
        impact_val += 0.08
        reasons.append(f"Reported affected scope: {affected_scope}")
        unknown_factors.append("Exact affected headcount (descriptive scope provided)")
    else:
        unknown_factors.append("Number of people affected")

    if not interruption_hit:
        unknown_factors.append("Extent of essential service disruption")

    # Confirmed wide-area terms only (district/taluka/highway/entire ward/main pipeline).
    if re.search(r"\b(?:entire\s+(?:city|ward|village|colony)|district[\s-]wide|national\s+highway|main\s+(?:water\s+)?pipeline)\b", lower):
        impact_val += 0.25
        reasons.append("Wide geographical impact confirmed in complaint")

    impact_val = round(_clamp(impact_val), 3)

    # 4. Authoritative weighted priority score (classify on unrounded score per spec).
    raw_score = 100.0 * (
        _WEIGHT_SEVERITY * severity_val
        + _WEIGHT_URGENCY * urgency_val
        + _WEIGHT_SAFETY_RISK * safety_val
        + _WEIGHT_SERVICE_IMPACT * impact_val
    )
    unrounded_score = _clamp(raw_score, 0.0, 100.0)
    band = score_to_priority_band(unrounded_score, thresholds)
    score = round(unrounded_score, 1)

    # Only hard physical/safety critical triggers force CRITICAL floor (never category default silently flipping Medium -> High!).
    if crit_hit and band != "CRITICAL":
        score = max(score, thresholds["critical_min"])
        band = "CRITICAL"
        reasons.append("Safety override elevated priority to CRITICAL due to immediate hazard")

    pol_ver = f"{POLICY_ENGINE_VERSION}"
    if policy_config is not None and getattr(policy_config, "version", None) is not None:
        pol_ver = f"{POLICY_ENGINE_VERSION}:cfg-v{policy_config.version}"

    factors = {
        "severity": severity_val,
        "urgency": urgency_val,
        "safety_risk": safety_val,
        "service_impact": impact_val,
        "affected_population": impact_val,  # backward-compatible display key for existing charts
        "excludes_group_count": True,
        "unrounded_score": round(unrounded_score, 4),
        "weights": {
            "severity": _WEIGHT_SEVERITY,
            "urgency": _WEIGHT_URGENCY,
            "safety_risk": _WEIGHT_SAFETY_RISK,
            "service_impact": _WEIGHT_SERVICE_IMPACT,
        },
        "thresholds": thresholds,
        "rationale": (
            f"Severity {severity_val:.2f} (40%) + Urgency {urgency_val:.2f} (25%) + "
            f"Safety Risk {safety_val:.2f} (20%) + Service Impact {impact_val:.2f} (15%); "
            f"duplicate submission count excluded."
        ),
    }

    return {
        "priority": band,
        "band": band,
        "priority_score": score,
        "score": score,
        "severity": severity_label,
        "safety_risk": safety_risk,
        "urgency": urg_norm,
        "issue_duration": issue_duration,
        "duration_text": duration_text,
        "affected_people": affected_people,
        "affected_households": affected_households,
        "affected_households_unit": affected_households_unit,
        "affected_scope": affected_scope,
        "affected_scope_tier": affected_scope_tier,
        "priority_reasons": reasons,
        "unknown_factors": unknown_factors,
        "factors": factors,
        "thresholds": thresholds,
        "policy_version": pol_ver,
    }


def build_operational_summary(
    *,
    category: str | None,
    subcategory: str | None,
    location: str | None,
    taluka: str | None = None,
    locality: str | None = None,
    landmark: str | None = None,
    duration_text: str | None = None,
    affected_people: dict[str, Any] | None = None,
    affected_households: int | None = None,
    affected_scope: str | None = None,
    description_en: str | None = None,
    priority_result: dict[str, Any] | None = None,
) -> str:
    """Build a concise, grounded operational AI summary distinct from the raw transcript."""
    cat = (category or "Civic Issue").strip()
    sub = (subcategory or "").strip()
    head = f"{cat} ({sub})" if sub and sub.lower() not in cat.lower() else cat

    place_parts: list[str] = []
    if landmark and landmark.strip():
        place_parts.append(landmark.strip())
    if locality and locality.strip() and locality.strip().lower() not in " ".join(place_parts).lower():
        place_parts.append(locality.strip())
    if taluka and taluka.strip() and taluka.strip().lower() not in " ".join(place_parts).lower():
        place_parts.append(taluka.strip())
    place = ", ".join(place_parts) if place_parts else (location or "location pending").strip()

    clauses = [f"{head} reported at {place}."]
    if duration_text:
        clauses.append(f"Reported duration: {duration_text}.")
    people_disp = format_affected_people(affected_people)
    if people_disp:
        clauses.append(f"People affected: {people_disp}.")
    elif affected_scope:
        clauses.append(f"Affected: {affected_scope}.")
    elif affected_households is not None and affected_households > 0:
        clauses.append(f"Affected: {affected_households} {'household' if affected_households == 1 else 'households'}.")
    else:
        clauses.append("People affected not specified.")

    desc = (description_en or "").strip()
    if priority_result:
        risk = str(priority_result.get("safety_risk") or "LOW").title()
        pri = str(priority_result.get("priority") or "MEDIUM").title()
        clauses.append(f"Priority: {pri}; safety risk: {risk}.")
    elif _CONTINUOUS_FLOW_RE.search(desc):
        clauses.append("Continuous ongoing issue reported.")

    return " ".join(clauses)[:500]


def build_analysis_snapshot(
    *,
    draft: Any,
    master_row: Any | None,
    department_row: Any | None = None,
    policy_config: Any | None = None,
    memory: dict[str, Any] | None = None,
    attachment_ids: list[str] | None = None,
    existing_snapshot: dict[str, Any] | None = None,
    routing_eligibility: str | None = None,
    routing_reasons: list[str] | None = None,
) -> dict[str, Any]:
    """Build the authoritative Unified Grievance Analysis Snapshot persisted on Draft & Ticket."""
    payload = getattr(draft, "payload_json", None) or {}
    mem = memory if isinstance(memory, dict) else (payload.get("memory") if isinstance(payload.get("memory"), dict) else {})
    facts = mem.get("facts") if isinstance(mem.get("facts"), dict) else {}

    issue_dur = payload.get("issue_duration") if isinstance(payload.get("issue_duration"), dict) else (
        facts.get("issue_duration") if isinstance(facts.get("issue_duration"), dict) else None
    )
    duration_text = payload.get("duration_text") or facts.get("duration_text") or (issue_dur.get("display") if issue_dur else None)
    affected_people = payload.get("affected_people") if isinstance(payload.get("affected_people"), dict) else (
        facts.get("affected_people") if isinstance(facts.get("affected_people"), dict) else None
    )
    affected_scope_raw = payload.get("affected_scope") or facts.get("affected_scope")
    affected_hh_raw = payload.get("affected_households")
    if affected_hh_raw is None:
        affected_hh_raw = facts.get("affected_households")
    parsed_aff_hh = parse_affected_input(affected_hh_raw)
    parsed_aff_sc = parse_affected_input(affected_scope_raw)
    if affected_people is None:
        affected_people = parsed_aff_sc.get("affected_people") or parsed_aff_hh.get("affected_people")
    affected_hh: int | None = (
        int(parsed_aff_hh["affected_households"])  # type: ignore[arg-type]
        if parsed_aff_hh.get("affected_households") is not None
        else (
            int(parsed_aff_sc["affected_households"])  # type: ignore[arg-type]
            if parsed_aff_sc.get("affected_households") is not None
            else None
        )
    )
    affected_scope: str | None = (
        str(parsed_aff_sc["affected_scope"])
        if parsed_aff_sc.get("affected_scope")
        else (str(parsed_aff_hh["affected_scope"]) if parsed_aff_hh.get("affected_scope") else None)
    )

    att_ids = list(attachment_ids or [])
    pri = compute_priority(
        master_row=master_row,
        urgency=getattr(draft, "urgency", "MEDIUM"),
        text_en=getattr(draft, "description_en", "") or getattr(draft, "description", ""),
        original_text=payload.get("original_text") or getattr(draft, "description", ""),
        location=getattr(draft, "location", "") or "",
        duration_text=duration_text,
        issue_duration=issue_dur,
        affected_people=affected_people,
        affected_households=affected_hh,
        affected_scope=affected_scope,
        has_verified_evidence=bool(att_ids),
        policy_config=policy_config,
    )
    issue_dur = pri.get("issue_duration") or issue_dur
    duration_text = pri.get("duration_text") or duration_text
    affected_people = pri.get("affected_people") or affected_people
    affected_hh = pri.get("affected_households")
    affected_hh_unit = pri.get("affected_households_unit")
    affected_scope = pri.get("affected_scope")

    district = str(facts.get("district") or payload.get("district") or "").strip()
    taluka = str(getattr(draft, "broad_location_taluka", "") or payload.get("broad_location_taluka") or "").strip()
    locality = str(getattr(draft, "broad_location_locality", "") or payload.get("broad_location_locality") or "").strip()
    landmark = str(facts.get("landmark") or payload.get("landmark") or "").strip()

    ai_summary = build_operational_summary(
        category=getattr(master_row, "category", None) or getattr(draft, "category", None),
        subcategory=getattr(master_row, "subcategory", None) or getattr(draft, "subcategory", None),
        location=getattr(draft, "location", None),
        taluka=taluka,
        locality=locality,
        landmark=landmark,
        duration_text=duration_text,
        affected_people=affected_people,
        affected_households=affected_hh,
        affected_scope=affected_scope,
        description_en=getattr(draft, "description_en", "") or getattr(draft, "description", ""),
        priority_result=pri,
    )

    sensitive = bool(getattr(master_row, "sensitive", False))
    identity_hiding = bool(getattr(master_row, "identity_hiding", False))
    possibly_sens = bool(getattr(draft, "is_possibly_sensitive", False))
    restricted = bool(sensitive or identity_hiding or possibly_sens)

    dept_id = (
        getattr(department_row, "department_id", None)
        or getattr(master_row, "responsible_department_id", None)
    )
    dept_name = (
        getattr(department_row, "department_name", None)
        or getattr(master_row, "responsible_department", None)
    )
    if routing_eligibility is None:
        if master_row is None:
            routing_eligibility = "HUMAN_REVIEW"
            routing_reasons = ["Category needs Category Master verification before auto-routing."]
        elif sensitive or identity_hiding:
            routing_eligibility = "HUMAN_REVIEW_RESTRICTED"
            routing_reasons = ["Category flagged sensitive/identity-hiding; restricted human review mandatory."]
        elif possibly_sens:
            routing_eligibility = "HUMAN_REVIEW"
            routing_reasons = ["Preliminary sensitivity cue flagged for human review."]
        elif not dept_id or dept_id == "D009":
            routing_eligibility = "HUMAN_REVIEW"
            routing_reasons = ["Responsible department requires manual assignment."]
        else:
            routing_eligibility = "AUTO_ROUTE"
            routing_reasons = [
                f"Matched Category Master {master_row.category_id} mapped to {dept_name} ({dept_id})."
            ]

    prev_ver = int((existing_snapshot or {}).get("analysis_version") or 0)
    intake_conf = round(_clamp(float(getattr(draft, "confidence", 0.0) or 0.0)), 4)

    return {
        "analysis_version": prev_ver + 1,
        "draft_version": int(getattr(draft, "version", 1) or 1),
        "policy_version": pri["policy_version"],
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "category_id": getattr(master_row, "category_id", None) or getattr(draft, "category_id", None),
        "category": getattr(master_row, "category", None) or getattr(draft, "category", None),
        "subcategory": getattr(master_row, "subcategory", None) or getattr(draft, "subcategory", None),
        "department_id": dept_id,
        "department": dept_name,
        "original_input": payload.get("original_text") or getattr(draft, "description", ""),
        "polished_description": getattr(draft, "description", ""),
        "ai_summary": ai_summary,
        "structured_facts": {
            "duration_text": duration_text,
            "issue_duration": issue_dur,
            "affected_people": affected_people,
            "affected_households": affected_hh,
            "affected_households_unit": affected_hh_unit,
            "affected_scope": affected_scope,
            "affected_scope_tier": pri.get("affected_scope_tier"),
            "has_evidence": bool(att_ids),
            "photo_count": len(att_ids),
            "location_precision": str(facts.get("location_precision") or payload.get("location_precision") or "unknown"),
            "vulnerable_population_confirmed": False,
            "essential_service_interruption": bool(
                _matches_any(
                    (getattr(draft, "description_en", "") or "").lower(),
                    _ESSENTIAL_SERVICE_INTERRUPTION_PATTERNS,
                )
            ),
        },
        "duration_text": duration_text,
        "issue_duration": issue_dur,
        "affected_people": affected_people,
        "affected_households": affected_hh,
        "affected_households_unit": affected_hh_unit,
        "affected_scope": affected_scope,
        "location": getattr(draft, "location", ""),
        "district": district,
        "taluka": taluka,
        "locality": locality,
        "landmark": landmark,
        "latitude": payload.get("latitude"),
        "longitude": payload.get("longitude"),
        "priority": pri["priority"],
        "priority_score": pri["priority_score"],
        "severity": pri["severity"],
        "safety_risk": pri["safety_risk"],
        "urgency": pri["urgency"],
        "priority_reasons": pri["priority_reasons"],
        "unknown_factors": pri["unknown_factors"],
        "priority_factors": pri["factors"],
        "thresholds": pri["thresholds"],
        "sensitive": sensitive,
        "identity_hiding": identity_hiding,
        "restricted": restricted,
        "routing_eligibility": routing_eligibility,
        "routing_reasons": list(routing_reasons or []),
        "confidence": {
            "intake": intake_conf,
            "category_match": None,
            "rag": None,
            "final": intake_conf,
            "policy_evaluated": False,
        },
        "duplicate_candidates": [],
        "sla_policy": {
            "sla_days": int(getattr(master_row, "sla_days", 5) or 5) if master_row else None,
            "sla_deadline": None,
            "breach_risk": None,
        },
        "evidence": {
            "photo_count": len(att_ids),
            "has_photo": bool(att_ids),
            "attachment_ids": att_ids,
        },
    }
