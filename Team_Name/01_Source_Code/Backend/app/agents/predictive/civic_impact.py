"""Civic Impact Intelligence: which underlying public problem deserves attention first.

Deterministic and explainable. Five factors (0-100) are built only from recorded evidence.
A factor with no evidence is UNKNOWN: it is never treated as zero, the score is normalised
over the factors that are known, and it is labelled provisional. The weights and bands are
configurable design assumptions, not official standards. Civic Impact never changes a
ticket's priority, SLA or status.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any

from app.core.config import get_settings
from app.core.mongo_orm import Session
from app.db.models import CategoryMaster, DedupSuggestion, GrievanceHistory, Incident, IncidentMember, Ticket, WorkOrder

from .stats import normalize_locality

FACTORS = ("severity", "urgency", "population", "vulnerability", "recurrence")
LABELS = {"severity": "Severity", "urgency": "Urgency", "population": "Population impact",
          "vulnerability": "Vulnerability impact", "recurrence": "Recurrence"}
_PRIORITY_SCORE = {"LOW": 30, "MEDIUM": 50, "HIGH": 70, "CRITICAL": 90}
_URGENCY_SCORE = {"LOW": 25, "MEDIUM": 50, "HIGH": 75, "CRITICAL": 95}
_RESOLVED = {"RESOLVED", "RESOLVED_PENDING_CITIZEN", "CLOSED", "CLOSED_AUTO", "COMPLETED"}
_NOT_YET_ACTED = {"RECEIVED", "ASSIGNED", "PENDING", "IN_REVIEW", "HUMAN_REVIEW", "PENDING_POLICY"}

# Essential-service context of each Category Master row (service or infrastructure, never a person).
SERVICE_CONTEXT: dict[str, tuple[int, str]] = {
    "C001": (40, "essential road transport"), "C002": (35, "pedestrian access"), "C003": (70, "drinking water supply"),
    "C004": (70, "drinking water supply"), "C005": (85, "drinking water quality"), "C006": (45, "sanitation"),
    "C007": (45, "sanitation"), "C008": (60, "drainage and sanitation"), "C009": (35, "night-time public safety"),
    "C010": (85, "electrical safety"), "C011": (80, "healthcare access"), "C012": (70, "public sanitation"),
    "C017": (80, "personal safety service"), "C018": (85, "child protection service"),
    "C020": (65, "school infrastructure"), "C021": (45, "public transport"), "C023": (55, "irrigation"),
    "C026": (85, "public safety"), "C027": (85, "disaster response"), "C030": (80, "healthcare access"),
    "C031": (60, "bridge safety"), "C032": (75, "drinking water supply"), "C033": (65, "sewerage"),
    "C034": (40, "public way"), "C035": (65, "public accessibility"), "C036": (75, "medical waste safety"),
    "C038": (60, "traffic safety"), "C040": (60, "school meals"),
}
_ADMINISTRATIVE = {"C013", "C014", "C015", "C016", "C019", "C022", "C024", "C025", "C028", "C029", "C037", "C039"}
_NEARBY_SERVICE = re.compile(r"\b(hospital|health cent(?:re|er)|clinic|school|college|anganwadi|ambulance|bus stand)\b", re.I)
_HAZARD = re.compile(r"\b(collapse\w*|caved|live wire|exposed wire|gas leak|fire|open manhole|electrocution)\b", re.I)
_WORSENING = re.compile(r"\b(getting worse|worsening|increasing|spreading|continuously|non[- ]?stop|still leaking)\b", re.I)
_DISRUPTION = re.compile(r"\b(no water|no electricity|power (?:cut|outage)|water supply (?:stopped|cut|disrupted)|"
                         r"blocked road|road (?:is )?blocked)\b", re.I)


@dataclass
class Problem:
    """One underlying civic problem: a linked incident, or a complaint not linked to any."""

    incident_id: str
    linked: bool
    tickets: list[Ticket]
    category: CategoryMaster | None = None
    work_orders: list[WorkOrder] = field(default_factory=list)
    possible_links: list[dict[str, Any]] = field(default_factory=list)


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _factor(score: float | None, *, evidence: list[str], sources: list[str], confidence: float,
            observed_at: datetime | None, reason: str = "") -> dict[str, Any]:
    known = score is not None
    return {
        "status": "KNOWN" if known else "UNKNOWN",
        "score": round(min(100.0, max(0.0, float(score))), 1) if known else None,
        "evidence": evidence, "sources": sources, "confidence": round(confidence, 2) if known else 0.0,
        "observed_at": observed_at.isoformat() if known and observed_at else None,
        "missing_reason": "" if known else reason,
    }


def _facts(ticket: Ticket) -> dict[str, Any]:
    snapshot = ticket.analysis_snapshot_json
    facts = snapshot.get("structured_facts") if isinstance(snapshot, dict) else None
    return facts if isinstance(facts, dict) else {}


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _text(problem: Problem) -> str:
    return " ".join((t.description_scrubbed or t.summary_en or "") for t in problem.tickets)


def _latest(problem: Problem) -> datetime | None:
    return max((_utc(t.created_at) for t in problem.tickets if t.created_at), default=None)


# --- Factors --------------------------------------------------------------------------------
def assess_severity(problem: Problem) -> dict[str, Any]:
    when = _latest(problem)
    assessed = [n for t in problem.tickets if isinstance(t.priority_factors_json, dict)
                for n in [_number(t.priority_factors_json.get("severity"))] if n]
    base = _PRIORITY_SCORE.get((problem.category.default_priority or "").upper()) if problem.category else None
    if assessed:
        evidence = [f"Intake severity assessment of the complaint(s): highest {max(assessed) * 100:.0f}/100"]
        if base:
            evidence.append(f"Category default priority {problem.category.default_priority}")
        return _factor(max(assessed) * 100, evidence=evidence, sources=["ticket.priority_factors_json",
                       "category_master"], confidence=0.8, observed_at=when)
    hazard = _HAZARD.search(_text(problem))
    if base is None and not hazard:
        return _factor(None, evidence=[], sources=[], confidence=0, observed_at=None,
                       reason="No severity assessment and no Category Master entry for this problem.")
    evidence, score, sources = [], base or 50, []
    if base:
        evidence.append(f"Category default priority {problem.category.default_priority}")
        sources.append("category_master")
    if hazard:
        score = max(score, 85)
        evidence.append(f"Hazard wording in the complaint: '{hazard.group(1).lower()}' (not verified)")
        sources.append("complaint text")
    return _factor(score, evidence=evidence, sources=sources, confidence=0.55 if hazard else 0.45, observed_at=when)


def assess_urgency(problem: Problem) -> dict[str, Any]:
    when, text = _latest(problem), _text(problem)
    levels, evidence, sources = [], [], set()
    safety = [n for t in problem.tickets if isinstance(t.priority_factors_json, dict)
              for n in [_number(t.priority_factors_json.get("safety_risk"))] if n]
    if safety:
        levels.append(max(safety) * 100)
        evidence.append(f"Safety risk assessed at intake: {max(safety) * 100:.0f}/100")
        sources.add("ticket.priority_factors_json")
    stated = [(t.urgency or "").upper() for t in problem.tickets
              if t.priority_factors_json or (t.urgency or "MEDIUM").upper() != "MEDIUM"]
    if stated:
        top = max(stated, key=lambda u: _URGENCY_SCORE.get(u, 0))
        levels.append(_URGENCY_SCORE.get(top, 50))
        evidence.append(f"Recorded complaint urgency: {top}")
        sources.add("ticket.urgency")
    disruption = any(_facts(t).get("essential_service_interruption") for t in problem.tickets)
    matched = _DISRUPTION.search(text)
    bonus = 0
    if disruption or matched:
        bonus += 15
        evidence.append("Ongoing essential service disruption reported"
                        + (f" ('{matched.group(1).lower()}')" if matched else ""))
        sources.add("structured facts" if disruption else "complaint text")
    worsening = _WORSENING.search(text)
    if worsening:
        bonus += 10
        evidence.append(f"Reported as ongoing or worsening ('{worsening.group(1).lower()}')")
        sources.add("complaint text")
    if _HAZARD.search(text):
        levels.append(90)
        evidence.append("Immediate hazard wording: urgent inspection is advisable (not verified)")
        sources.add("complaint text")
    if not levels and not bonus:
        return _factor(None, evidence=[], sources=[], confidence=0, observed_at=None,
                       reason="No urgency, safety or disruption information is recorded.")
    return _factor((max(levels) if levels else 50) + bonus, evidence=evidence, sources=sorted(sources),
                   confidence=0.8 if safety else 0.55, observed_at=when)


def assess_population(problem: Problem) -> dict[str, Any]:
    """Largest supported figure across the reports. Reports of one problem are never added up."""
    when = _latest(problem)
    households = max((n for t in problem.tickets for n in [_number(_facts(t).get("affected_households"))] if n),
                     default=None)
    people = None
    for t in problem.tickets:
        raw = _facts(t).get("affected_people")
        if isinstance(raw, dict):
            value = _number(raw.get("count")) or _number(raw.get("minimum"))
            people = max(people or 0, value or 0) or people
    options: list[tuple[float, str]] = []
    if households:
        band = 95 if households >= 100 else 75 if households >= 25 else 50 if households >= 5 else 30
        options.append((band, f"{households:.0f} affected households reported (largest single report)"))
    if people:
        band = 95 if people >= 500 else 80 if people >= 100 else 60 if people >= 25 else 40 if people >= 5 else 25
        options.append((band, f"{people:.0f} affected people reported (largest single report)"))
    if options:
        return _factor(max(o[0] for o in options), evidence=[o[1] for o in options],
                       sources=["ticket.analysis_snapshot_json"], confidence=0.75, observed_at=when)
    tiers = {_facts(t).get("affected_scope_tier") for t in problem.tickets}
    for tier, score, words in (("wide", 70, "a wide area"), ("institutional", 55, "an institution")):
        if tier in tiers:
            return _factor(score, evidence=[f"Complaint states that {words} is affected (no headcount)"],
                           sources=["ticket.analysis_snapshot_json"], confidence=0.5, observed_at=when)
    reporters = len({t.user_id for t in problem.tickets if t.user_id})
    if reporters >= 2:
        return _factor(min(60, 20 + 5 * reporters),
                       evidence=[f"{reporters} different citizen accounts reported this problem "
                                 f"({len(problem.tickets)} complaints). This is a lower bound, not a population count."],
                       sources=["incident_members"], confidence=0.35, observed_at=when)
    return _factor(None, evidence=[], sources=[], confidence=0, observed_at=None,
                   reason="No affected-household or population figure is recorded, and only one person reported it.")


def assess_vulnerability(problem: Problem) -> dict[str, Any]:
    when = _latest(problem)
    cid = problem.category.category_id if problem.category else (problem.tickets[0].category_id or "")
    nearby = sorted({m.lower() for m in _NEARBY_SERVICE.findall(_text(problem))})
    if cid in SERVICE_CONTEXT:
        score, label = SERVICE_CONTEXT[cid]
        evidence, sources = [f"Service affected by this category: {label}"], ["category_master"]
        confidence = 0.6
    elif cid in _ADMINISTRATIVE:
        score, evidence, sources = 15, ["No essential service is attached to this category"], ["category_master"]
        confidence = 0.5
    elif nearby:
        score, evidence, sources, confidence = 40, [], [], 0.4
    else:
        return _factor(None, evidence=[], sources=[], confidence=0, observed_at=None,
                       reason="No documented service or infrastructure context for this problem.")
    if nearby:
        score += 20
        evidence.append(f"Complaint places it at or near: {', '.join(nearby)} (not verified)")
        sources.append("complaint text")
    return _factor(score, evidence=evidence, sources=sources, confidence=confidence, observed_at=when)


def assess_recurrence(problem: Problem, resolved: dict[tuple[str, str], list[Ticket]],
                      history: dict[tuple[str, str], list[date]]) -> dict[str, Any]:
    """Earlier episodes, never the duplicate reports of the current one."""
    when = _latest(problem)
    reopened = max((int(t.reopen_count or 0) for t in problem.tickets), default=0)
    first = min((_utc(t.created_at) for t in problem.tickets if t.created_at), default=None)
    keys = {(t.category_id, normalize_locality(t.broad_location_locality or "")) for t in problem.tickets}
    keys = {k for k in keys if k[0] and k[1] and k[1] != normalize_locality("")}
    own = {t.ticket_id for t in problem.tickets}
    earlier = sorted({t.ticket_id for k in keys for t in resolved.get(k, [])
                      if t.ticket_id not in own and t.resolved_at and first and _utc(t.resolved_at) <= first})
    past = sorted({d for k in keys for d in history.get(k, []) if first and d < first.date()})
    episodes, last = 0, None
    for day in past:  # reports within 30 days of each other are one episode
        if last is None or (day - last).days > 30:
            episodes += 1
        last = day
    live = len(earlier) + reopened
    evidence, sources, score, confidence = [], [], 0.0, 0.4
    if reopened:
        evidence.append(f"Reopened {reopened} time(s) after a reported resolution")
    if earlier:
        evidence.append(f"Same category and locality was resolved before and reported again: {', '.join(earlier[:5])}")
    if live:
        score, confidence = (50 if live == 1 else 75 if live == 2 else 95), 0.8
        sources.append("live tickets")
    if episodes:
        score = max(score, 25 if episodes == 1 else 40)
        confidence = max(confidence, 0.3)
        evidence.append(f"SYNTHETIC demonstration history shows {episodes} earlier episode(s) here "
                        f"(latest {past[-1].isoformat()}); not verified municipal records")
        sources.append("synthetic archive")
    if not live and not episodes:
        if not keys and not reopened:
            return _factor(None, evidence=[], sources=[], confidence=0, observed_at=None,
                           reason="The locality is not recorded, so earlier episodes cannot be checked.")
        evidence.append("No earlier episode found in the available records")
        sources.append("live tickets")
    result = _factor(score, evidence=evidence, sources=sources, confidence=confidence, observed_at=when)
    result["live_repeat"] = live > 0
    return result


# --- Score ----------------------------------------------------------------------------------
def weights() -> dict[str, float]:
    settings = get_settings()
    return {name: float(getattr(settings, f"civic_weight_{name}")) for name in FACTORS}


def band_for(score: float) -> str:
    settings = get_settings()
    if score >= settings.civic_band_critical:
        return "CRITICAL"
    if score >= settings.civic_band_high:
        return "HIGH"
    return "MEDIUM" if score >= settings.civic_band_medium else "LOW"


def calculate_score(factors: dict[str, dict[str, Any]]) -> dict[str, Any]:
    weight = weights()
    total = sum(weight.values()) or 1.0
    known = [n for n in FACTORS if factors[n]["status"] == "KNOWN"]
    covered = sum(weight[n] for n in known)
    missing = [LABELS[n] for n in FACTORS if n not in known]
    score = round(sum(weight[n] * factors[n]["score"] for n in known) / covered, 1) if covered else None
    completeness = round(100 * covered / total)
    trust = sum(weight[n] * factors[n]["confidence"] for n in known) / total
    confidence = "HIGH" if trust >= 0.65 else "MEDIUM" if trust >= 0.45 else "LOW"
    for name in FACTORS:
        item = factors[name]
        item["label"], item["weight"] = LABELS[name], round(weight[name] / total, 3)
        item["contribution"] = round(weight[name] * item["score"] / covered, 1) if name in known else None
    state = ("INSUFFICIENT_EVIDENCE" if completeness < 50 else "PROVISIONAL" if missing else "COMPLETE")
    parts = " + ".join(f"{LABELS[n]} {factors[n]['score']:.0f} x {weight[n]:.2f}" for n in known)
    if not known:
        explanation = "No factor has any evidence, so no score is given."
    elif missing:
        explanation = (f"({parts}) / {covered:.2f} = {score}. {', '.join(missing)} unknown, so the score is "
                       "normalised over the known factors only and is provisional.")
    else:
        explanation = f"{parts} = {score}."
    return {"score": score, "band": band_for(score) if score is not None else "UNSCORED", "state": state,
            "evidence_completeness": completeness, "confidence": confidence, "missing_factors": missing,
            "calculation": explanation}


# --- Attention ------------------------------------------------------------------------------
def attention_alerts(problem: Problem, result: dict[str, Any], factors: dict[str, dict[str, Any]],
                     acted: bool, now: datetime) -> list[dict[str, str]]:
    """Reasons an officer should look. Never a judgement about a department, never an action."""
    open_tickets = [t for t in problem.tickets if (t.status or "").upper() not in _RESOLVED]
    if not open_tickets:
        return []
    high = result["band"] in {"HIGH", "CRITICAL"}
    alerts: list[dict[str, str]] = []

    def add(code: str, reason: str) -> None:
        alerts.append({"code": code, "reason": reason})

    label = f"{result['band'].title()} civic impact ({result['score']})"
    if high and not any(t.department_id for t in open_tickets):
        add("UNASSIGNED", f"{label} and no department is assigned.")
    started = any((w.status or "").upper() not in {"CREATED", "ASSIGNED"} for w in problem.work_orders)
    if high and not acted and not started and all((t.status or "").upper() in _NOT_YET_ACTED for t in open_tickets):
        add("NO_RECORDED_ACTION", f"{label} and no work or officer action is recorded yet.")
    deadlines = [_utc(t.sla_deadline) for t in open_tickets if t.sla_deadline]
    if high and deadlines:
        soonest = min(deadlines)
        if soonest <= now:
            add("SLA_PASSED", f"{label}; the configured SLA date {soonest:%d %b %Y} has passed.")
        elif soonest - now <= timedelta(hours=get_settings().civic_sla_warning_hours):
            add("SLA_APPROACHING", f"{label}; the configured SLA date is {soonest:%d %b %Y %H:%M} UTC.")
    disruption = any("disruption" in e for e in factors["urgency"]["evidence"])
    if disruption and (factors["vulnerability"]["score"] or 0) >= 60:
        add("ESSENTIAL_SERVICE", "An essential service disruption is reported: "
            + factors["vulnerability"]["evidence"][0].lower() + ".")
    if factors["recurrence"].get("live_repeat"):
        add("REPEAT_AFTER_RESOLUTION", factors["recurrence"]["evidence"][0] + ".")
    return alerts


def next_step(result: dict[str, Any], alerts: list[dict[str, str]]) -> str:
    codes = {a["code"] for a in alerts}
    if result["state"] == "INSUFFICIENT_EVIDENCE":
        return "Request more information before relying on this score."
    if "UNASSIGNED" in codes:
        return "Forward to the responsible department for review."
    if "REPEAT_AFTER_RESOLUTION" in codes:
        return "Recommend an inspection for a permanent fix."
    if result["band"] in {"HIGH", "CRITICAL"}:
        return "Recommend a site inspection and record the decision."
    return "Handle within the normal SLA."


# --- Loading (a fixed number of queries, whatever the number of incidents) ------------------
def load_problems(db: Session) -> tuple[list[Problem], dict, dict]:
    tickets = {t.ticket_id: t for t in db.query(Ticket).all()}
    incidents = {i.incident_id for i in db.query(Incident).all() if i.status != "MERGED_ALIAS"}
    categories = {c.category_id: c for c in db.query(CategoryMaster).all()}
    grouped: dict[str, list[Ticket]] = {}
    placed: set[str] = set()
    for member in db.query(IncidentMember).filter(IncidentMember.is_active.is_(True)).all():
        ticket = tickets.get(member.ticket_id)
        if ticket and member.incident_id in incidents and ticket.ticket_id not in placed:
            grouped.setdefault(member.incident_id, []).append(ticket)
            placed.add(ticket.ticket_id)
    problems = [Problem(incident_id=i, linked=True, tickets=ts) for i, ts in grouped.items()]
    problems += [Problem(incident_id=t.ticket_id, linked=False, tickets=[t])
                 for tid, t in tickets.items() if tid not in placed]
    orders: dict[str, list[WorkOrder]] = {}
    for order in db.query(WorkOrder).all():
        orders.setdefault(order.ticket_id, []).append(order)
    suggestions: dict[str, list[dict[str, Any]]] = {}
    for item in db.query(DedupSuggestion).all():
        if str(getattr(item, "status", "")).upper() == "PENDING":
            row = {k: getattr(item, k, None) for k in ("suggestion_id", "ticket_id", "candidate_ticket_id")}
            suggestions.setdefault(str(row["ticket_id"]), []).append(row)
    for problem in problems:
        problem.tickets.sort(key=lambda t: (_utc(t.created_at), t.ticket_id))
        problem.category = categories.get(problem.tickets[0].category_id)
        problem.work_orders = [o for t in problem.tickets for o in orders.get(t.ticket_id, [])]
        problem.possible_links = [s for t in problem.tickets for s in suggestions.get(t.ticket_id, [])]

    resolved: dict[tuple[str, str], list[Ticket]] = {}
    for t in tickets.values():
        if t.resolved_at:
            key = (t.category_id, normalize_locality(t.broad_location_locality or ""))
            resolved.setdefault(key, []).append(t)
    history: dict[tuple[str, str], list[date]] = {}
    if get_settings().civic_uses_synthetic_history:
        for row in db.query(GrievanceHistory).all():
            if row.submission_date and row.category_id and row.broad_location_locality and not row.sensitive:
                day = row.submission_date
                day = day.date() if isinstance(day, datetime) else day
                history.setdefault((row.category_id, normalize_locality(row.broad_location_locality)), []).append(day)
    return problems, resolved, history


def analyse(problem: Problem, resolved: dict, history: dict, *, acted: bool = False,
            now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    factors = {
        "severity": assess_severity(problem), "urgency": assess_urgency(problem),
        "population": assess_population(problem), "vulnerability": assess_vulnerability(problem),
        "recurrence": assess_recurrence(problem, resolved, history),
    }
    result = calculate_score(factors)
    alerts = attention_alerts(problem, result, factors, acted, now)
    head = problem.tickets[0]
    open_tickets = [t for t in problem.tickets if (t.status or "").upper() not in _RESOLVED]
    deadlines = [_utc(t.sla_deadline) for t in (open_tickets or problem.tickets) if t.sla_deadline]
    return {
        "incident_id": problem.incident_id, "linked_incident": problem.linked,
        "category": head.category or (problem.category.category if problem.category else "Uncategorised"),
        "subcategory": head.subcategory or (problem.category.subcategory if problem.category else ""),
        "locality": head.broad_location_locality or "", "taluka": head.broad_location_taluka or "",
        "department_id": head.department_id or "", "department": head.department or "",
        "status": (open_tickets[0].status if open_tickets else head.status), "open": bool(open_tickets),
        "complaint_count": len(problem.tickets), "reporter_count": len({t.user_id for t in problem.tickets}),
        "restricted": any(t.sensitive or t.restricted or t.identity_hiding for t in problem.tickets),
        "sla_deadline": min(deadlines).isoformat() if deadlines else None,
        "first_reported": _utc(head.created_at).isoformat() if head.created_at else None,
        **result, "factors": factors, "alerts": alerts,
        "attention_reason": alerts[0]["reason"] if alerts else "",
        "next_step": next_step(result, alerts),
    }


def rank_key(item: dict[str, Any]) -> tuple:
    """Open and sufficiently evidenced problems first, then by impact."""
    return (item["open"], item["state"] != "INSUFFICIENT_EVIDENCE", item["score"] or 0,
            item["evidence_completeness"], item["incident_id"])
