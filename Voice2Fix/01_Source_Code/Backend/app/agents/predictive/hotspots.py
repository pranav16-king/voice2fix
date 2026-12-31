"""Extension 06: Recurring Hotspots & Possible Root Causes Engine.

Separates:
  - Single-incident bursts: multiple citizen reports describing ONE ongoing issue
    within a short window (or linked under one Agent 4 Incident ID).
  - Recurring multi-incident hotspots: distinct incidents separated in time within
    the same normalized locality, especially problems returning after an earlier
    repair/resolution or cross-category signals (e.g., water leaks + road damage).

All root-cause statements are explicitly unverified hypotheses with cited case IDs,
dates, locations, uncertainty factors, and officer-reviewable preventive inspections.
Never auto-creates work orders or modifies ticket statuses.
"""

from __future__ import annotations

import hashlib
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any

from app.core.audit import log_human_audit
from app.core.config import get_settings
from app.core.mongo_orm import Session, desc
from app.core.rbac import SENSITIVE_ROLES
from app.db.models import (
    Department,
    GrievanceHistory,
    Incident,
    PreventiveInspection,
    Ticket,
)
from .stats import as_utc, normalize_locality, normalize_taluka

_RESOLVED_HIST = frozenset({"resolved", "closed"})
_RESOLVED_LIVE = frozenset({"resolved", "closed", "closed_auto", "completed"})


# Deterministic domain co-occurrence patterns (hypotheses only, NEVER verified facts).
_CROSS_CATEGORY_HYPOTHESES: tuple[dict[str, Any], ...] = (
    {
        "code": "UNDERGROUND_PIPE_LEAK",
        "title": "Possible underground water or sewer pipe damage",
        "group_a": frozenset({"C003", "C004", "C005", "C032"}),
        "group_b": frozenset({"C001", "C002", "C008", "C033"}),
        "hypothesis": (
            "Repeated water supply/leakage cases alongside road, footpath, or drainage issues "
            "in the same locality may indicate a damaged underground water/sewer main, joint seepage, "
            "or incomplete backfilling after earlier excavation."
        ),
        "inspection_title": "Joint Water Main & Road Sub-Base Preventive Inspection",
        "checklist": [
            "Pressure-test water supply mains and inspect valve chambers along affected stretch",
            "Check for subsurface seepage softening asphalt/sub-base beneath repaired potholes",
            "Verify trench backfill compaction records from previous repairs",
            "Coordinate joint sign-off between Water Supply and Roads/Drainage teams before resurfacing",
        ],
    },
    {
        "code": "DRAINAGE_SUBBASE_FAILURE",
        "title": "Possible drainage blockage or stormwater sub-base erosion",
        "group_a": frozenset({"C008", "C033"}),
        "group_b": frozenset({"C001", "C002", "C027"}),
        "hypothesis": (
            "Recurring drainage/sewer overflows paired with road damage or waterlogging in the same "
            "locality may point to undersized culverts, silt accumulation, or blocked stormwater outlets."
        ),
        "inspection_title": "Stormwater Culvert & Surface Drainage Inspection",
        "checklist": [
            "Clear and CCTV/physically check culvert and manhole flow lines",
            "Inspect road camber and low-lying ponding spots after rainfall",
            "Check whether adjacent road patches are failing due to standing water",
        ],
    },
    {
        "code": "ELECTRICAL_FEEDER_FAULT",
        "title": "Possible recurring electrical feeder or earthing fault",
        "group_a": frozenset({"C009", "C010"}),
        "group_b": frozenset(),
        "min_same_group": 2,
        "hypothesis": (
            "Multiple separate streetlight or electrical incidents in the same locality may reflect "
            "corroded joints, damaged underground cable insulation, moisture ingress, or feeder overload."
        ),
        "inspection_title": "Electrical Feeder & Pole Safety Inspection",
        "checklist": [
            "Inspect pole junction boxes, earthing continuity, and overhead/underground insulation",
            "Check feeder trip logs across past outages",
            "Confirm safe clearance and protective enclosures before closing",
        ],
    },
    {
        "code": "WASTE_CAPACITY_GAP",
        "title": "Possible waste-collection capacity or routing gap",
        "group_a": frozenset({"C006", "C007", "C012"}),
        "group_b": frozenset(),
        "min_same_group": 2,
        "hypothesis": (
            "Repeated sanitation and dumping cases in the same locality may indicate insufficient bin "
            "capacity, missed pickup routing, or irregular collection timing."
        ),
        "inspection_title": "Sanitation Route & Bin Capacity Audit",
        "checklist": [
            "Review vehicle GPS/collection logs for missed days in this locality",
            "Measure peak daily waste volume vs assigned bin/container capacity",
            "Assess hotspot corners for permanent signage or community bin placement",
        ],
    },
)


def _windows() -> tuple[int, int]:
    """Configured (burst window, clearly-distinct gap) in days."""
    settings = get_settings()
    return settings.hotspot_burst_window_days, settings.hotspot_distinct_gap_days


def _to_date(val: date | datetime | str | None) -> date | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        return (as_utc(val) or val).date()
    if isinstance(val, date):
        return val
    try:
        return date.fromisoformat(str(val)[:10])
    except ValueError:
        return None


def _hotspot_id(norm_loc: str, pattern_code: str) -> str:
    digest = hashlib.sha1(f"{norm_loc}:{pattern_code}".encode("utf-8")).hexdigest()[:8].upper()
    slug = norm_loc.replace(" ", "-")[:18].upper() or "LOC"
    return f"HSP-{slug}-{digest}"


def _build_uncertainty_factors(
    *,
    has_archive: bool,
    has_live: bool,
    post_repair_count: int,
    independent_count: int,
    ambiguous_gaps: int,
    cross_category: bool,
) -> list[str]:
    factors: list[str] = [
        "Normalized locality matching is used because verified physical asset/pipe IDs are not stored in case records."
    ]
    if has_archive:
        factors.append(
            "Historical records originate from SYNTHETIC_ARCHIVE; confirm against municipal field logs before major civil work."
        )
    if post_repair_count == 0:
        factors.append(
            "No confirmed post-repair return date is recorded between these cases; some reports may be unresolved carryovers rather than failed repairs."
        )
    if ambiguous_gaps > 0:
        factors.append(
            f"{ambiguous_gaps} gap(s) fell between {_windows()[0] + 1} and {_windows()[1] - 1} days without a logged resolution date."
        )
    if cross_category:
        factors.append(
            "Co-occurrence in the same locality indicates correlation, not proof of a single shared cause (e.g., traffic load, monsoon weather, or separate utility works could also contribute)."
        )
    if independent_count < 3:
        factors.append(
            f"Small sample size ({independent_count} independent incident episode(s)); treat hypothesis as advisory for inspection planning."
        )
    if not has_live and has_archive:
        factors.append("Pattern is currently observed in archived history only; verify whether the asset issue persists today.")
    return factors


def _load_normalized_cases(
    db: Session,
    *,
    lookback_days: int,
    department_id: str | None,
    actor_role: str,
) -> tuple[list[dict[str, Any]], date]:
    """Load unified live + archive cases without exposing restricted details to standard officers."""
    can_view_sensitive = actor_role in SENSITIVE_ROLES
    hist_rows = db.query(GrievanceHistory).all()
    if not get_settings().civic_uses_synthetic_history:
        hist_rows = [r for r in hist_rows if not str(r.data_origin or "SYNTHETIC").upper().startswith("SYNTHETIC")]
    live_tickets = db.query(Ticket).all()
    live_incidents = {
        i.incident_id: i
        for i in db.query(Incident).filter(Incident.status != "MERGED_ALIAS").all()
    }
    depts = {d.department_id: d.department_name for d in db.query(Department).all()}

    all_dates: list[date] = []
    for r in hist_rows:
        if r.submission_date:
            all_dates.append(r.submission_date)
    for t in live_tickets:
        d = _to_date(t.created_at)
        if d:
            all_dates.append(d)
    today_utc = datetime.now(timezone.utc).date()
    ref_end = max([today_utc, *all_dates]) if all_dates else today_utc
    cutoff = ref_end - timedelta(days=lookback_days)

    cases: list[dict[str, Any]] = []

    # 1. Live DB tickets collapsed cleanly by Agent 4 Incident ID so multiple reports of ONE incident
    # are counted as 1 episode with report_count = len(tickets_in_incident).
    live_by_inc: dict[str, list[Ticket]] = defaultdict(list)
    for t in live_tickets:
        c_date = _to_date(t.created_at)
        if c_date is None or c_date < cutoff:
            continue
        if department_id and t.department_id != department_id:
            continue
        group_key = t.incident_id if (t.incident_id and t.incident_id in live_incidents) else f"TKT:{t.ticket_id}"
        live_by_inc[group_key].append(t)

    for key, tlist in live_by_inc.items():
        tlist.sort(key=lambda x: as_utc(x.created_at) or datetime.min.replace(tzinfo=timezone.utc))
        root = tlist[0]
        is_restricted = any(bool(x.sensitive or x.identity_hiding or x.restricted) for x in tlist)
        if is_restricted and not can_view_sensitive:
            continue
        loc_raw = (root.broad_location_locality or root.location or "").strip()
        norm_loc = normalize_locality(loc_raw)
        if not norm_loc:
            continue
        sub_dates = [_to_date(x.created_at) for x in tlist if _to_date(x.created_at)]
        res_dates = [_to_date(x.resolved_at or x.closed_at) for x in tlist if _to_date(x.resolved_at or x.closed_at)]
        reopened = any(bool(x.was_disputed or (x.reopen_count or 0) > 0) for x in tlist)
        inc_obj = live_incidents.get(key) if not key.startswith("TKT:") else None
        cases.append(
            {
                "case_id": root.ticket_id,
                "incident_id": inc_obj.incident_id if inc_obj else None,
                "linked_ticket_ids": [x.ticket_id for x in tlist],
                "report_count": len(tlist),
                "source": "LIVE_DATABASE",
                "category_id": root.category_id,
                "category": root.category,
                "subcategory": root.subcategory,
                "department_id": root.department_id,
                "department": root.department or depts.get(root.department_id, root.department_id),
                "locality": loc_raw,
                "normalized_locality": norm_loc,
                "taluka": (root.broad_location_taluka or "").strip(),
                "submitted_date": min(sub_dates),
                "last_reported_date": max(sub_dates),
                "resolved_date": max(res_dates) if res_dates else None,
                "status": root.status,
                "reopened": reopened,
                "sensitive": is_restricted,
                "restricted_redacted": is_restricted and not can_view_sensitive,
            }
        )

    # 2. Historical archive records (deduped into burst episodes in classify_recurrence_pattern)
    for r in hist_rows:
        if r.submission_date is None or r.submission_date < cutoff:
            continue
        if department_id and r.department_id != department_id:
            continue
        is_restricted = bool(r.sensitive or r.identity_hiding)
        if is_restricted and not can_view_sensitive:
            continue
        loc_raw = (r.broad_location_locality or "").strip()
        norm_loc = normalize_locality(loc_raw)
        if not norm_loc:
            continue
        st_low = (r.status or "").strip().lower()
        res_d = r.resolution_date if (st_low in _RESOLVED_HIST and r.resolution_date and r.resolution_date >= r.submission_date) else None
        cases.append(
            {
                "case_id": r.grievance_id,
                "incident_id": None,
                "linked_ticket_ids": [r.grievance_id],
                "report_count": 1,
                "source": r.data_origin or "SYNTHETIC_ARCHIVE",
                "category_id": r.category_id,
                "category": r.category,
                "subcategory": r.subcategory,
                "department_id": r.department_id,
                "department": depts.get(r.department_id, r.department_id),
                "locality": loc_raw,
                "normalized_locality": norm_loc,
                "taluka": (r.broad_location_taluka or "").strip(),
                "submitted_date": r.submission_date,
                "last_reported_date": r.submission_date,
                "resolved_date": res_d,
                "status": (r.status or "UNKNOWN").upper(),
                "reopened": False,
                "sensitive": is_restricted,
                "restricted_redacted": False,
            }
        )

    return cases, ref_end


def classify_episode_sequence(cases: list[dict[str, Any]]) -> dict[str, Any]:
    """Core Extension 06 separator: single-incident burst vs separate recurring incidents over time.

    Works identically on live DB cases, historical rows, and `/api/hotspots/compare` comparisons.
    """
    if not cases:
        return {
            "episodes": [],
            "independent_incidents": 0,
            "total_reports": 0,
            "post_repair_returns": 0,
            "ambiguous_gaps": 0,
            "span_days": 0,
            "pattern_type": "INSUFFICIENT_DATA",
            "is_recurring": False,
            "explanation": "No cases available to evaluate recurrence.",
        }

    ordered = sorted(
        cases,
        key=lambda c: (c["submitted_date"], str(c.get("case_id") or "")),
    )
    episodes: list[dict[str, Any]] = []
    post_repair_returns = 0
    ambiguous_gaps = 0
    burst_days, distinct_days = _windows()

    for c in ordered:
        sub_d: date = c["submitted_date"]
        last_d: date = c.get("last_reported_date") or sub_d
        res_d: date | None = c.get("resolved_date")
        inc_id = c.get("incident_id")
        cat_id = c.get("category_id")
        matched_ep: dict[str, Any] | None = None
        is_post_repair = False
        gap_days: int | None = None

        # Compare only against the most recent episode of the SAME category (cross-category is separate!).
        for ep in reversed(episodes):
            if ep["category_id"] != cat_id:
                continue
            # Explicit shared Agent 4 Incident ID -> ALWAYS same single incident.
            if inc_id and ep.get("incident_id") and ep["incident_id"] == inc_id:
                matched_ep = ep
                break
            ep_res = ep.get("resolved_date")
            ep_last = ep["last_reported_date"]
            gap_from_last = (sub_d - ep_last).days

            if ep_res is not None and sub_d > ep_res:
                # Returned AFTER an earlier logged repair/resolution -> definite separate recurring incident!
                is_post_repair = True
                gap_days = (sub_d - ep_res).days
                break
            if gap_from_last <= burst_days and (ep_res is None or sub_d <= ep_res):
                # Multiple reports of the same ongoing issue within burst window.
                matched_ep = ep
                break
            # Separated in time beyond burst window -> new incident episode.
            gap_days = gap_from_last
            if ep_res is None and burst_days < gap_from_last < distinct_days:
                ambiguous_gaps += 1
            break

        if matched_ep is not None:
            matched_ep["report_count"] += int(c.get("report_count") or 1)
            matched_ep["linked_case_ids"].extend(c.get("linked_ticket_ids") or [c["case_id"]])
            matched_ep["last_reported_date"] = max(matched_ep["last_reported_date"], last_d)
            if res_d and (matched_ep["resolved_date"] is None or res_d > matched_ep["resolved_date"]):
                matched_ep["resolved_date"] = res_d
            if c.get("reopened"):
                matched_ep["reopened"] = True
        else:
            if is_post_repair:
                post_repair_returns += 1
            episodes.append(
                {
                    "episode_number": len(episodes) + 1,
                    "primary_case_id": c["case_id"],
                    "incident_id": inc_id,
                    "linked_case_ids": list(c.get("linked_ticket_ids") or [c["case_id"]]),
                    "report_count": int(c.get("report_count") or 1),
                    "source": c.get("source") or "LIVE_DATABASE",
                    "category_id": cat_id,
                    "category": c.get("category") or cat_id,
                    "subcategory": c.get("subcategory") or "",
                    "department_id": c.get("department_id") or "",
                    "department": c.get("department") or "",
                    "locality": c.get("locality") or "",
                    "taluka": c.get("taluka") or "",
                    "submitted_date": sub_d,
                    "last_reported_date": last_d,
                    "resolved_date": res_d,
                    "status": c.get("status") or "",
                    "reopened": bool(c.get("reopened")),
                    "post_repair_return": is_post_repair,
                    "gap_days_from_previous": gap_days,
                }
            )

    total_reports = sum(ep["report_count"] for ep in episodes)
    ind_count = len(episodes)
    span_days = (max(ep["last_reported_date"] for ep in episodes) - min(ep["submitted_date"] for ep in episodes)).days
    has_reopen = any(ep["reopened"] for ep in episodes)

    if ind_count == 1:
        pattern_type = "SINGLE_INCIDENT_BURST" if total_reports > 1 else "ISOLATED_INCIDENT"
        is_recurring = False
        explanation = (
            f"All {total_reports} report(s) occurred within {max(0, span_days)} day(s) as one linked/ongoing incident — "
            f"this represents citizen volume for a single issue, NOT a recurring failure after repair."
            if total_reports > 1
            else "Only 1 isolated report found in this window."
        )
    elif post_repair_returns > 0 or has_reopen:
        pattern_type = "CHRONIC_POST_REPAIR"
        is_recurring = True
        explanation = (
            f"{ind_count} separate incident episode(s) across {span_days} day(s) "
            f"({post_repair_returns} returned after earlier repair/resolution"
            f"{', includes reopened/disputed ticket' if has_reopen else ''}) — "
            f"strong evidence of a recurring underlying problem."
        )
    elif ind_count >= 3 or span_days >= distinct_days:
        pattern_type = "RECURRING_MULTI_INCIDENT"
        is_recurring = True
        explanation = (
            f"{ind_count} separate incident episode(s) spanning {span_days} day(s) ({total_reports} total report(s)) — "
            f"indicates a repeated problem over time rather than one burst."
        )
    else:
        pattern_type = "WATCH_SEPARATED_EPISODES"
        is_recurring = True
        explanation = (
            f"{ind_count} incident episode(s) separated by {span_days} day(s) without confirmed repair logs; "
            f"flagged for monitoring rather than chronic classification."
        )

    return {
        "episodes": episodes,
        "independent_incidents": ind_count,
        "total_reports": total_reports,
        "post_repair_returns": post_repair_returns,
        "ambiguous_gaps": ambiguous_gaps,
        "span_days": span_days,
        "pattern_type": pattern_type,
        "is_recurring": is_recurring,
        "explanation": explanation,
    }


def _serialize_episode(ep: dict[str, Any]) -> dict[str, Any]:
    return {
        **ep,
        "submitted_date": ep["submitted_date"].isoformat() if isinstance(ep["submitted_date"], date) else ep["submitted_date"],
        "last_reported_date": ep["last_reported_date"].isoformat() if isinstance(ep["last_reported_date"], date) else ep["last_reported_date"],
        "resolved_date": ep["resolved_date"].isoformat() if isinstance(ep["resolved_date"], date) else ep["resolved_date"],
        "linked_case_ids": sorted(set(ep["linked_case_ids"])),
    }


def _detect_root_cause_hypothesis(episodes: list[dict[str, Any]]) -> dict[str, Any]:
    cats = {ep["category_id"] for ep in episodes}
    for rule in _CROSS_CATEGORY_HYPOTHESES:
        hit_a = bool(cats & rule["group_a"])
        if rule["group_b"]:
            hit_b = bool(cats & rule["group_b"])
            if hit_a and hit_b:
                matched = sorted(cats & (rule["group_a"] | rule["group_b"]))
                return {
                    "code": rule["code"],
                    "title": rule["title"],
                    "hypothesis": rule["hypothesis"],
                    "is_cross_category": True,
                    "matched_categories": matched,
                    "inspection_title": rule["inspection_title"],
                    "checklist": list(rule["checklist"]),
                }
        elif hit_a:
            same_eps = [ep for ep in episodes if ep["category_id"] in rule["group_a"]]
            if len(same_eps) >= int(rule.get("min_same_group", 2)):
                return {
                    "code": rule["code"],
                    "title": rule["title"],
                    "hypothesis": rule["hypothesis"],
                    "is_cross_category": False,
                    "matched_categories": sorted(cats & rule["group_a"]),
                    "inspection_title": rule["inspection_title"],
                    "checklist": list(rule["checklist"]),
                }
    top_cat = episodes[0]["category"] if episodes else "Civic issue"
    return {
        "code": "REPEATED_ASSET_FAILURE",
        "title": f"Possible recurring underlying defect ({top_cat})",
        "hypothesis": (
            f"Multiple separate {top_cat} episodes in the same locality suggest possible asset aging, "
            "incomplete previous repairs, or recurring external stress requiring field inspection."
        ),
        "is_cross_category": False,
        "matched_categories": sorted(cats),
        "inspection_title": f"Preventive Field Inspection — {top_cat}",
        "checklist": [
            "Audit past repair records and materials used at this locality",
            "Inspect underlying physical asset condition beyond surface symptoms",
            "Document photo evidence and root-cause notes for officer sign-off",
        ],
    }


def _serialize_inspection(row: PreventiveInspection) -> dict[str, Any]:
    return {
        "inspection_id": row.inspection_id,
        "hotspot_id": row.hotspot_id,
        "locality": row.locality,
        "normalized_locality": row.normalized_locality,
        "taluka": row.taluka,
        "pattern_type": row.pattern_type,
        "root_cause_hypothesis": row.root_cause_hypothesis,
        "uncertainty_summary": row.uncertainty_summary,
        "proposed_action": row.proposed_action,
        "checklist": list(row.checklist_json or []),
        "cited_case_ids": list(row.cited_case_ids_json or []),
        "department_ids": list(row.department_ids_json or []),
        "departments": list(row.departments_json or []),
        "status": row.status,
        "history": list(row.history_json or []),
        "proposed_by": row.proposed_by,
        "reviewed_by": row.reviewed_by,
        "review_note": row.review_note,
        "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
        "data_provenance": row.data_provenance,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def analyze_recurring_hotspots(
    db: Session,
    *,
    lookback_days: int = 365,
    department_id: str | None = None,
    min_incidents: int = 2,
    include_single_bursts: bool = True,
    actor_role: str = "officer",
) -> dict[str, Any]:
    """Build live Extension 06 recurring-hotspot & root-cause report from real DB records."""
    cases, ref_end = _load_normalized_cases(
        db,
        lookback_days=lookback_days,
        department_id=department_id,
        actor_role=actor_role,
    )
    by_loc: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for c in cases:
        by_loc[c["normalized_locality"]].append(c)

    all_inspection_rows = (
        db.query(PreventiveInspection)
        .order_by(desc(PreventiveInspection.created_at))
        .all()
    )
    all_inspections = [_serialize_inspection(r) for r in all_inspection_rows]
    inspections_by_hotspot: dict[str, dict[str, Any]] = {}
    for insp in all_inspections:
        inspections_by_hotspot.setdefault(insp["hotspot_id"], insp)

    hotspots: list[dict[str, Any]] = []
    single_bursts: list[dict[str, Any]] = []

    for norm_loc, loc_cases in by_loc.items():
        # Check cross-category recurring pattern across the whole locality first, then per-category bursts
        seq = classify_episode_sequence(loc_cases)
        episodes = seq["episodes"]
        if not episodes:
            continue

        # Identify single-incident bursts separately (per category or whole locality)
        if not seq["is_recurring"]:
            if include_single_bursts and seq["total_reports"] > 1:
                display_loc = loc_cases[0]["locality"]
                single_bursts.append(
                    {
                        "hotspot_id": _hotspot_id(norm_loc, "SINGLE_BURST"),
                        "locality": display_loc,
                        "normalized_locality": norm_loc,
                        "taluka": loc_cases[0]["taluka"],
                        "pattern_type": "SINGLE_INCIDENT_BURST",
                        "is_recurring": False,
                        "independent_incidents": seq["independent_incidents"],
                        "total_reports": seq["total_reports"],
                        "span_days": seq["span_days"],
                        "explanation": seq["explanation"],
                        "cited_cases": [_serialize_episode(ep) for ep in episodes],
                    }
                )
            continue

        # Also extract any single-incident bursts nested within a locality's episodes
        if include_single_bursts:
            for ep in episodes:
                if ep["report_count"] > 1:
                    single_bursts.append(
                        {
                            "hotspot_id": _hotspot_id(norm_loc, f"BURST-{ep['primary_case_id']}"),
                            "locality": ep["locality"] or loc_cases[0]["locality"],
                            "normalized_locality": norm_loc,
                            "taluka": ep["taluka"] or loc_cases[0]["taluka"],
                            "pattern_type": "SINGLE_INCIDENT_BURST",
                            "is_recurring": False,
                            "independent_incidents": 1,
                            "total_reports": ep["report_count"],
                            "span_days": (ep["last_reported_date"] - ep["submitted_date"]).days,
                            "explanation": (
                                f"{ep['report_count']} citizen reports linked to single episode {ep['primary_case_id']} — "
                                "counted as 1 incident so report volume does not inflate recurrence."
                            ),
                            "cited_cases": [_serialize_episode(ep)],
                        }
                    )

        if seq["independent_incidents"] < max(2, min_incidents):
            continue

        hyp = _detect_root_cause_hypothesis(episodes)
        has_archive = any(ep["source"] != "LIVE_DATABASE" for ep in episodes)
        has_live = any(ep["source"] == "LIVE_DATABASE" for ep in episodes)
        pattern_type = (
            "CROSS_CATEGORY_SIGNAL"
            if hyp["is_cross_category"]
            else seq["pattern_type"]
        )
        hid = _hotspot_id(norm_loc, hyp["code"])
        dept_ids = sorted({ep["department_id"] for ep in episodes if ep.get("department_id")})
        dept_names = sorted({ep["department"] for ep in episodes if ep.get("department")})
        uncertainty = _build_uncertainty_factors(
            has_archive=has_archive,
            has_live=has_live,
            post_repair_count=seq["post_repair_returns"],
            independent_count=seq["independent_incidents"],
            ambiguous_gaps=seq["ambiguous_gaps"],
            cross_category=bool(hyp["is_cross_category"]),
        )
        provenance = (
            "SYNTHETIC_ARCHIVE + LIVE_DATABASE"
            if (has_archive and has_live)
            else ("LIVE_DATABASE" if has_live else "SYNTHETIC_ARCHIVE")
        )
        # Never claim HIGH confidence without verified physical asset IDs.
        confidence_level = "MEDIUM" if (seq["post_repair_returns"] >= 1 and seq["independent_incidents"] >= 3) else "LOW"

        hotspots.append(
            {
                "hotspot_id": hid,
                "locality": loc_cases[0]["locality"],
                "normalized_locality": norm_loc,
                "taluka": loc_cases[0]["taluka"],
                "pattern_type": pattern_type,
                "is_recurring": True,
                "is_cross_category": bool(hyp["is_cross_category"]),
                "root_cause_code": hyp["code"],
                "root_cause_title": hyp["title"],
                "root_cause_hypothesis": hyp["hypothesis"],
                "confidence_level": confidence_level,
                "verified": False,
                "independent_incidents": seq["independent_incidents"],
                "total_reports": seq["total_reports"],
                "post_repair_returns": seq["post_repair_returns"],
                "span_days": seq["span_days"],
                "explanation": seq["explanation"],
                "uncertainty_factors": uncertainty,
                "department_ids": dept_ids,
                "departments": dept_names,
                "data_provenance": provenance,
                "proposed_inspection": {
                    "title": hyp["inspection_title"],
                    "departments": dept_names,
                    "department_ids": dept_ids,
                    "checklist": hyp["checklist"],
                    "requires_officer_review": True,
                    "auto_dispatched": False,
                },
                "cited_cases": [_serialize_episode(ep) for ep in episodes],
                "existing_inspection": inspections_by_hotspot.get(hid),
            }
        )

    hotspots.sort(
        key=lambda h: (
            1 if h["is_cross_category"] else 0,
            h["post_repair_returns"],
            h["independent_incidents"],
            h["span_days"],
        ),
        reverse=True,
    )
    single_bursts.sort(key=lambda b: b["total_reports"], reverse=True)

    has_any_archive = any(c["source"] != "LIVE_DATABASE" for c in cases)
    has_any_live = any(c["source"] == "LIVE_DATABASE" for c in cases)
    top_provenance = (
        "SYNTHETIC_ARCHIVE + LIVE_DATABASE"
        if (has_any_archive and has_any_live)
        else ("LIVE_DATABASE" if has_any_live else ("SYNTHETIC_ARCHIVE" if has_any_archive else "NO_DATA"))
    )

    burst_sample = single_bursts[0] if single_bursts else None
    recurring_sample = hotspots[0] if hotspots else None
    compare_reasons: list[str] = []
    if burst_sample and recurring_sample:
        compare_reasons = [
            f"Single-incident burst ({burst_sample['locality']}): {burst_sample['total_reports']} report(s) collapsed into {burst_sample['independent_incidents']} episode spanning {burst_sample['span_days']} day(s) — citizen volume for one issue.",
            f"Recurring hotspot ({recurring_sample['locality']}): {recurring_sample['independent_incidents']} independent episode(s) spanning {recurring_sample['span_days']} day(s) with {recurring_sample['post_repair_returns']} post-repair return(s) — suggests a recurring underlying defect.",
            "Only the second pattern triggers a preventive inspection proposal for officer review.",
        ]

    return {
        "lookback_days": lookback_days,
        "reference_end_date": ref_end.isoformat(),
        "data_provenance": top_provenance,
        "burst_window_days": _windows()[0],
        "distinct_gap_days": _windows()[1],
        "summary": {
            "recurring_hotspots": len(hotspots),
            "post_repair_hotspots": sum(1 for h in hotspots if h["post_repair_returns"] > 0),
            "cross_category_signals": sum(1 for h in hotspots if h["is_cross_category"]),
            "single_incident_bursts_excluded": len(single_bursts),
            "pending_inspections": sum(1 for i in all_inspections if i["status"] == "PENDING_REVIEW"),
            "approved_inspections": sum(1 for i in all_inspections if i["status"] == "APPROVED"),
            "completed_inspections": sum(1 for i in all_inspections if i["status"] == "COMPLETED"),
        },
        "hotspots": hotspots,
        "single_incident_bursts": single_bursts,
        "inspections": all_inspections[:50],
        "comparison": {
            "data_provenance": top_provenance,
            "burst_window_days": _windows()[0],
            "distinct_gap_days": _windows()[1],
            "single_incident_burst": burst_sample,
            "recurring_hotspot": recurring_sample,
            "why_only_recurring_counts": compare_reasons,
        },
    }


def compare_burst_vs_recurring(
    db: Session,
    *,
    burst_hotspot_id: str | None = None,
    recurring_hotspot_id: str | None = None,
    lookback_days: int = 365,
    actor_role: str = "officer",
) -> dict[str, Any]:
    """Compare a real single-incident burst against a real recurring hotspot from the DB."""
    report = analyze_recurring_hotspots(
        db,
        lookback_days=lookback_days,
        min_incidents=2,
        include_single_bursts=True,
        actor_role=actor_role,
    )
    burst = next(
        (b for b in report["single_incident_bursts"] if b["hotspot_id"] == burst_hotspot_id),
        report["single_incident_bursts"][0] if report["single_incident_bursts"] else None,
    )
    recurring = next(
        (h for h in report["hotspots"] if h["hotspot_id"] == recurring_hotspot_id),
        report["hotspots"][0] if report["hotspots"] else None,
    )
    reasons: list[str] = []
    if burst and recurring:
        reasons = [
            f"Single-incident burst ({burst['locality']}): {burst['total_reports']} report(s) collapsed into {burst['independent_incidents']} episode spanning {burst['span_days']} day(s) — citizen volume for one issue.",
            f"Recurring hotspot ({recurring['locality']}): {recurring['independent_incidents']} independent episode(s) spanning {recurring['span_days']} day(s) with {recurring['post_repair_returns']} post-repair return(s) — suggests a recurring underlying defect.",
            "Only the second pattern triggers a preventive inspection proposal for officer review.",
        ]
    return {
        "data_provenance": report["data_provenance"],
        "burst_window_days": _windows()[0],
        "distinct_gap_days": _windows()[1],
        "single_incident_burst": burst,
        "recurring_hotspot": recurring,
        "why_only_recurring_counts": reasons,
    }


def review_hotspot_inspection(
    db: Session,
    *,
    hotspot_id: str,
    decision: str,
    reviewer_id: str,
    reviewer_role: str,
    note: str = "",
    lookback_days: int = 365,
) -> PreventiveInspection:
    """Create or update an officer-reviewed PreventiveInspection proposal (never auto-dispatches)."""
    action = (decision or "").strip().upper()
    statuses = {"PROPOSE": "PENDING_REVIEW", "APPROVE": "APPROVED", "REJECT": "REJECTED",
                "DISMISS": "DISMISSED", "COMPLETE": "COMPLETED"}
    if action not in statuses:
        raise ValueError("Decision must be PROPOSE, APPROVE, REJECT, DISMISS, or COMPLETE.")
    clean_note = (note or "").strip()
    if action in {"REJECT", "DISMISS"} and not clean_note:
        raise ValueError("A written reason is required to reject or dismiss a preventive inspection proposal.")
    if action == "COMPLETE" and not clean_note:
        raise ValueError("Record what the inspection found.")

    report = analyze_recurring_hotspots(
        db,
        lookback_days=lookback_days,
        min_incidents=2,
        include_single_bursts=False,
        actor_role=reviewer_role,
    )
    hotspot = next((h for h in report["hotspots"] if h["hotspot_id"] == hotspot_id), None)
    if hotspot is None:
        raise LookupError(f"Recurring hotspot '{hotspot_id}' not found in current lookback window.")

    existing = (
        db.query(PreventiveInspection)
        .filter(PreventiveInspection.hotspot_id == hotspot_id)
        .order_by(desc(PreventiveInspection.created_at))
        .first()
    )
    now = datetime.now(timezone.utc)
    target_status = statuses[action]
    if existing is not None and existing.status == "COMPLETED":
        raise ValueError("Completed inspections are locked and cannot be overwritten.")
    if action == "COMPLETE" and (existing is None or existing.status != "APPROVED"):
        raise ValueError("Only an approved inspection can be completed.")
    cited_ids = sorted(
        {
            cid
            for ep in hotspot["cited_cases"]
            for cid in (ep.get("linked_case_ids") or [ep.get("primary_case_id")])
            if cid
        }
    )

    if existing is None:
        row = PreventiveInspection(
            inspection_id=f"INS-{uuid.uuid4().hex[:10].upper()}",
            hotspot_id=hotspot_id,
            locality=hotspot["locality"],
            normalized_locality=hotspot["normalized_locality"],
            taluka=hotspot["taluka"],
            pattern_type=hotspot["pattern_type"],
            root_cause_hypothesis=hotspot["root_cause_hypothesis"],
            uncertainty_summary="; ".join(hotspot["uncertainty_factors"][:3]),
            proposed_action=hotspot["proposed_inspection"]["title"],
            checklist_json=list(hotspot["proposed_inspection"]["checklist"]),
            cited_case_ids_json=cited_ids,
            department_ids_json=list(hotspot["department_ids"]),
            departments_json=list(hotspot["departments"]),
            status=target_status,
            proposed_by="AI_SYSTEM" if action == "PROPOSE" else reviewer_id,
            reviewed_by=None if action == "PROPOSE" else reviewer_id,
            review_note=clean_note or None,
            reviewed_at=None if action == "PROPOSE" else now,
            data_provenance=hotspot["data_provenance"],
        )
        db.add(row)
    else:
        row = existing
        row.status = target_status
        row.cited_case_ids_json = cited_ids
        row.reviewed_by = None if action == "PROPOSE" else reviewer_id
        row.review_note = clean_note or row.review_note
        row.reviewed_at = None if action == "PROPOSE" else now
        row.updated_at = now

    row.history_json = [*(row.history_json or []), {
        "status": target_status, "by": reviewer_id, "role": reviewer_role, "note": clean_note, "at": now.isoformat(),
    }]
    db.flush()
    log_human_audit(
        db,
        actor="HUMAN",
        actor_id=reviewer_id,
        action=f"PREVENTIVE_INSPECTION_{target_status}",
        reasoning=(
            f"Officer {reviewer_id} set preventive inspection {row.inspection_id} for hotspot "
            f"{hotspot_id} ({hotspot['locality']}) to {target_status}. Note: {clean_note or 'none'}"
        ),
        rule_applied="EXT06-HOTSPOT",
        output_ref=f"preventive_inspections/{row.inspection_id}",
        commit=True,
    )
    return row
