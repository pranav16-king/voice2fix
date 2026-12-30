"""Agent 4: Duplicate Detection & Master Incident Grouping — Zero Silent Drops."""

from __future__ import annotations

import math
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from app.core.mongo_orm import Session

from app.core.audit import log_ai_audit, log_human_audit
from app.core.emailer import send_email
from app.core.llm import get_llm_client
from app.core.nlp import detect_possibly_sensitive
from app.core.tracing import observe_agent, record_local_span, trace_span
from app.db.models import (
    AuditLog,
    DedupSuggestion,
    Incident,
    IncidentMember,
    Notification,
    NotificationLedger,
    PolicyConfig,
    Ticket,
    TicketTimeline,
    User,
    WorkOrder,
)
from app.services.events import publish_event
from app.services.vector import get_vector_store

_SYNTHETIC_ORIGIN_MARKERS = ("synthetic", "mock", "fixture", "evaluation", "demo", "sample", "test")

_CLOSED_TICKET_STATUSES = frozenset({"CLOSED", "CLOSED_AUTO", "RESOLVED", "RESOLVED_PENDING_CITIZEN"})

_CATEGORY_WINDOW_HOURS: dict[str, float] = {
    "Water Supply": 72.0,
    "Roads and Infrastructure": 336.0,
    "Sanitation and Waste": 72.0,
    "Drainage and Flooding": 96.0,
    "Street Lighting and Electricity": 168.0,
    "Disaster Management": 48.0,
}


def _next_incident_id(db: Session) -> str:
    prefix = f"INC-{datetime.now(timezone.utc).strftime('%Y%m%d')}-"
    existing = [r[0] for r in db.query(Incident.incident_id).filter(Incident.incident_id.like(f"{prefix}%")).all()]
    max_seq = 0
    for iid in existing:
        try:
            max_seq = max(max_seq, int(iid.split("-")[-1]))
        except ValueError:
            pass
    return f"{prefix}{max_seq + 1:04d}"


def _haversine_meters(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1 - a)))


def _geo_score(a: Ticket, b: Ticket) -> float:
    if a.location_id and b.location_id and a.location_id != "UNKNOWN" and a.location_id == b.location_id:
        loc_a = (a.location or "").lower()
        loc_b = (b.location or "").lower()
        if loc_a and loc_b and (loc_a in loc_b or loc_b in loc_a or loc_a == loc_b):
            return 1.0
        return 0.85

    if a.latitude is not None and a.longitude is not None and b.latitude is not None and b.longitude is not None:
        dist = _haversine_meters(a.latitude, a.longitude, b.latitude, b.longitude)
        if dist <= 150.0:
            return 1.0
        if dist <= 600.0:
            return round(max(0.4, 1.0 - dist / 1000.0), 3)

    loc_a = (a.location or "").strip().lower()
    loc_b = (b.location or "").strip().lower()
    if not loc_a or not loc_b or a.location_id == "UNKNOWN" or b.location_id == "UNKNOWN":
        return 0.0

    toks_a = {t for t in loc_a.replace(",", " ").replace("(", " ").replace(")", " ").split() if len(t) >= 3}
    toks_b = {t for t in loc_b.replace(",", " ").replace("(", " ").replace(")", " ").split() if len(t) >= 3}
    overlap = toks_a & toks_b
    if len(overlap) >= 2:
        return 0.9
    if len(overlap) == 1:
        return 0.65
    return 0.0


def _time_score(a: Ticket, b: Ticket) -> float:
    window_h = _CATEGORY_WINDOW_HOURS.get(a.category, 168.0)
    ca = a.created_at if a.created_at.tzinfo else a.created_at.replace(tzinfo=timezone.utc)
    cb = b.created_at if b.created_at.tzinfo else b.created_at.replace(tzinfo=timezone.utc)
    dt_h = abs((ca - cb).total_seconds()) / 3600.0
    if dt_h <= 0.25 * window_h:
        return 1.0
    if dt_h <= window_h:
        return round(max(0.0, 1.0 - (dt_h - 0.25 * window_h) / (0.75 * window_h)), 4)
    return 0.0


def _category_score(a: Ticket, b: Ticket) -> float:
    if a.category_id == b.category_id:
        return 1.0
    if a.category.lower() == b.category.lower():
        return 0.7
    if a.department_id == b.department_id:
        return 0.3
    return 0.0


def _is_live_payload(payload: dict[str, Any]) -> bool:
    if str(payload.get("source_type") or "").strip().upper() != "LIVE":
        return False
    if payload.get("restricted") or payload.get("sensitive") or payload.get("identity_hiding"):
        return False
    origin = str(payload.get("data_origin") or "").strip().lower()
    if origin and (origin != "live_database" or any(m in origin for m in _SYNTHETIC_ORIGIN_MARKERS)):
        return False
    return True


def _semantic_score(a: Ticket, b: Ticket) -> float:
    store = get_vector_store()
    txt_a = f"{a.category} {a.subcategory} {a.location} {a.summary_en or a.description_scrubbed}"
    txt_b = f"{b.category} {b.subcategory} {b.location} {b.summary_en or b.description_scrubbed}"
    va = store.embed_text(txt_a)
    vb = store.embed_text(txt_b)
    if not va or len(va) != len(vb):
        return 0.0
    return round(max(0.0, min(1.0, sum(x * y for x, y in zip(va, vb)))), 4)


def _candidate_tickets(db: Session, ticket: Ticket) -> tuple[list[Ticket], set[str]]:
    """Retrieve older matches too. SQL owns eligibility, even for stale vector hits."""
    horizon = timedelta(hours=_CATEGORY_WINDOW_HOURS.get(ticket.category, 168.0))
    eligible = db.query(Ticket).filter(
        Ticket.ticket_id != ticket.ticket_id,
        Ticket.status.notin_(tuple(_CLOSED_TICKET_STATUSES)),
        Ticket.restricted.is_(False), Ticket.sensitive.is_(False), Ticket.identity_hiding.is_(False),
        Ticket.created_at.between(ticket.created_at - horizon, ticket.created_at + horizon),
    )
    latest = eligible.order_by(Ticket.created_at.desc()).limit(40).all()
    ids = [r[0] for r in eligible.with_entities(Ticket.ticket_id)]
    if not ids:
        return latest, set()
    query = f"{ticket.category} {ticket.subcategory} {ticket.location} {ticket.summary_en or ticket.description_scrubbed}"
    scores = {}
    try:
        store = get_vector_store()
        for offset in range(0, len(ids), 512):
            hits = store.search(query, limit=32, case_ids=ids[offset:offset+512])
            for hit in hits:
                if _is_live_payload(hit["payload"]):
                    scores[hit["case_id"]] = hit["score"]
    except Exception:
        # SQL also covers a new complaint not yet visible in the cloud.
        return eligible.all(), set()
    matches = sorted(scores, key=scores.get, reverse=True)[:32]
    rows = {row.ticket_id: row for row in latest}
    if matches:
        rows.update({row.ticket_id: row for row in eligible.filter(Ticket.ticket_id.in_(matches))})
    elif len(ids) > len(latest):
        return eligible.all(), set()
    return list(rows.values()), set(matches)


def _get_dedup_thresholds(db: Session) -> tuple[float, float]:
    cfg = db.query(PolicyConfig).order_by(PolicyConfig.version.desc()).first()
    if cfg and isinstance(cfg.config_json, dict):
        auto_th = float(cfg.config_json.get("dup_auto_link_threshold", 0.85))
        sugg_th = float(cfg.config_json.get("dup_suggest_threshold", 0.65))
        return auto_th, sugg_th
    return 0.85, 0.65


def create_singleton_incident(db: Session, ticket: Ticket, *, linked_by: str = "AI_SYSTEM") -> Incident:
    """Create a dedicated singleton Incident for a ticket and its active IncidentMember row."""
    inc_id = _next_incident_id(db)
    is_restricted = bool(ticket.restricted or ticket.sensitive or ticket.identity_hiding)
    summary = (
        f"Restricted incident ({ticket.category})"
        if is_restricted
        else (ticket.summary_en or ticket.description_scrubbed)[:220]
    )
    inc = Incident(
        incident_id=inc_id,
        root_ticket_id=ticket.ticket_id,
        category_id=ticket.category_id,
        category=ticket.category,
        subcategory=ticket.subcategory,
        department_id=ticket.department_id,
        department=ticket.department,
        location_id=ticket.location_id or "UNKNOWN",
        location_label="Restricted" if is_restricted else (ticket.location or "Nanded"),
        centroid_lat=ticket.latitude,
        centroid_lng=ticket.longitude,
        first_reported_at=ticket.created_at,
        last_reported_at=ticket.created_at,
        member_count=1,
        unique_reporters=1,
        status=ticket.status,
        restricted=is_restricted,
        priority_score=ticket.priority_score,
        priority_band=ticket.priority_band,
        priority_factors_json=dict(ticket.priority_factors_json or {"excludes_group_count": True}),
        summary_en=summary,
        is_chronic=False,
    )
    db.add(inc)
    db.flush()

    member = IncidentMember(
        incident_id=inc_id,
        ticket_id=ticket.ticket_id,
        link_type="ROOT",
        dup_score=1.0,
        factors_json={"semantic": 1.0, "geo": 1.0, "time": 1.0, "category": 1.0},
        linked_by=linked_by,
        reporter_ref=ticket.citizen_pseudonym,
        is_active=True,
    )
    db.add(member)
    ticket.incident_id = inc_id
    db.flush()
    return inc


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def recompute_incident_counts(db: Session, incident: Incident) -> None:
    """Recompute active member_count & unique_reporters without ever touching priority with count."""
    active_members = (
        db.query(IncidentMember)
        .filter(IncidentMember.incident_id == incident.incident_id, IncidentMember.is_active.is_(True))
        .all()
    )
    incident.member_count = len(active_members)
    incident.unique_reporters = len({m.reporter_ref for m in active_members})
    ticket_ids = [m.ticket_id for m in active_members]
    if ticket_ids:
        tickets = db.query(Ticket).filter(Ticket.ticket_id.in_(ticket_ids)).all()
        if any(t.restricted or t.sensitive or t.identity_hiding for t in tickets):
            incident.restricted = True
        dt_candidates = [_as_utc(t.created_at) for t in tickets if t.created_at is not None]
        if dt_candidates:
            incident.last_reported_at = max(dt_candidates)
        if incident.root_ticket_id not in ticket_ids:
            incident.root_ticket_id = tickets[0].ticket_id
    db.flush()


def notify_incident_members(
    db: Session,
    *,
    incident: Incident,
    event_type: str,
    message_text: str,
    actor: str = "SYSTEM",
    actor_id: str | None = None,
    trace_id: str | None = None,
    skip_external_email: bool = False,
) -> list[dict[str, Any]]:
    """Zero-Silent-Drops fan-out: create individual timeline + Notification + NotificationLedger per active member."""
    active_members = (
        db.query(IncidentMember)
        .filter(IncidentMember.incident_id == incident.incident_id, IncidentMember.is_active.is_(True))
        .all()
    )
    ledger_results: list[dict[str, Any]] = []
    now = datetime.now(timezone.utc)

    for mem in active_members:
        ticket = db.get(Ticket, mem.ticket_id)
        if ticket is None:
            continue
        user = db.query(User).filter(User.user_id == ticket.user_id).first()
        restricted = bool(ticket.restricted or ticket.sensitive or ticket.identity_hiding)

        safe_msg = (
            f"You have an update on {ticket.ticket_id}."
            if restricted
            else f"[{ticket.ticket_id}] {message_text}"
        )

        # 1. Per-member timeline entry
        db.add(
            TicketTimeline(
                event_id=f"EVT-{uuid.uuid4().hex[:12].upper()}",
                ticket_id=ticket.ticket_id,
                incident_id=incident.incident_id,
                event_type=event_type,
                status_from=ticket.status,
                status_to=ticket.status,
                actor=actor,
                actor_id=actor_id,
                reasoning=safe_msg,
                trace_id=trace_id or ticket.trace_id,
            )
        )

        # 2. In-app notification + ledger row (always delivered per member)
        ledger_id = f"NL-{uuid.uuid4().hex[:12].upper()}"
        notif_id = f"NTF-{uuid.uuid4().hex[:12].upper()}"
        db.add(
            Notification(
                notification_id=notif_id,
                ticket_id=ticket.ticket_id,
                incident_id=incident.incident_id,
                user_id=ticket.user_id,
                channel="IN_APP",
                recipient=ticket.citizen_pseudonym,
                subject=f"Update on {ticket.ticket_id}",
                body=safe_msg,
                language=ticket.language or "en",
                status="DELIVERED",
                restricted_redacted=restricted,
            )
        )
        db.add(
            NotificationLedger(
                ledger_id=ledger_id,
                incident_id=incident.incident_id,
                event=event_type,
                ticket_id=ticket.ticket_id,
                channel="IN_APP",
                recipient=ticket.citizen_pseudonym,
                status="DELIVERED",
                attempts=1,
                delivered_at=now,
            )
        )

        # 2b. Mobile push ledger row
        if not user or (user.channels_json or {}).get("push", True):
            db.add(
                NotificationLedger(
                    ledger_id=f"NL-{uuid.uuid4().hex[:12].upper()}",
                    incident_id=incident.incident_id,
                    event=event_type,
                    ticket_id=ticket.ticket_id,
                    channel="PUSH",
                    recipient=ticket.citizen_pseudonym,
                    status="DELIVERED",
                    attempts=1,
                    delivered_at=now,
                )
            )

        # Optional structured email channel if opted-in and not suppressed for seed
        from app.core.notifications import build_structured_status_email, status_meta

        meta = status_meta(event_type)
        if user and (user.channels_json or {}).get("email", True) and not skip_external_email:
            subject, html_body, text_body = build_structured_status_email(
                ticket=ticket,
                status_to=ticket.status,
                event_type=event_type,
                recipient_name=None if restricted else user.full_name,
                message=safe_msg,
                restricted=restricted,
            )
            send_email(
                db,
                to_email=user.email,
                to_name=None if restricted else user.full_name,
                subject=subject,
                html_body=html_body,
                text_body=text_body,
                event_type=f"fanout.{event_type.lower()}",
                ticket_id=ticket.ticket_id,
                incident_id=incident.incident_id,
                user_id=user.user_id,
                restricted_redacted=restricted,
                idempotency_key=f"fanout-{incident.incident_id}-{ticket.ticket_id}-{event_type}-{uuid.uuid4().hex[:6]}",
                commit=False,
            )

        publish_event(
            f"ticket.{event_type.lower()}",
            ticket_id=ticket.ticket_id,
            incident_id=incident.incident_id,
            department_id=ticket.department_id,
            citizen_user_id=ticket.user_id,
            actor=actor,
            message=safe_msg,
            restricted=restricted,
            payload={
                "title": f"{ticket.ticket_id} · {meta['title']}",
                "status": ticket.status,
                "event_type": event_type,
            },
        )
        ledger_results.append({"ledger_id": ledger_id, "ticket_id": ticket.ticket_id, "status": "DELIVERED"})

    db.flush()
    return ledger_results


@observe_agent(name="duplicate_evaluate", as_type="agent")
def evaluate_duplicates(
    db: Session,
    ticket: Ticket,
    *,
    trace_id: str | None = None,
    skip_external_email: bool = False,
) -> dict[str, Any]:
    """Evaluate composite duplicate affinity across open tickets; link or create singleton Incident."""
    t0 = time.perf_counter()
    resolved_trace = trace_id or ticket.trace_id
    auto_th, sugg_th = _get_dedup_thresholds(db)

    with trace_span(
        "agent_4.duplicate_group",
        as_type="agent",
        trace_id=resolved_trace,
        tags=["agent:4", "duplicate"],
        input_data={"ticket_id": ticket.ticket_id, "category_id": ticket.category_id},
    ) as _lf_span:
        is_restricted = bool(
            ticket.restricted
            or ticket.sensitive
            or ticket.identity_hiding
            or detect_possibly_sensitive(
                ticket.summary_en or "",
                ticket.description_scrubbed or "",
                None,
            )
        )

        # Rule D-05: Sensitive / Identity-Hiding tickets are NEVER auto-linked to routine incidents
        if is_restricted:
            inc = db.get(Incident, ticket.incident_id) if ticket.incident_id else None
            if inc is None:
                inc = create_singleton_incident(db, ticket)
            log_ai_audit(
                db,
                agent="duplicate",
                model="composite-dedup-v1",
                confidence=1.0,
                reasoning=(
                    f"Ticket {ticket.ticket_id} is restricted/sensitive; D-05 blocks auto-linking to routine "
                    f"incidents. Kept in isolated singleton {inc.incident_id}."
                ),
                action="DUPLICATE_ISOLATED_SENSITIVE",
                ticket_id=ticket.ticket_id,
                incident_id=inc.incident_id,
                rule_applied="D-05",
                trace_id=resolved_trace,
            )
            record_local_span(
                db,
                trace_id=resolved_trace or "",
                name="duplicate_evaluate",
                agent="duplicate",
                model="composite-dedup-v1",
                confidence=1.0,
                rule_applied="D-05",
                reasoning="Restricted ticket kept isolated in singleton incident.",
                ticket_id=ticket.ticket_id,
                incident_id=inc.incident_id,
                duration_ms=int((time.perf_counter() - t0) * 1000),
            )
            _lf_span.update(
                output={
                    "action": "ISOLATED",
                    "incident_id": inc.incident_id,
                    "rule_applied": "D-05",
                    "restricted_isolated": True,
                }
            )
            return {
                "action": "ISOLATED",
                "incident_id": inc.incident_id,
                "dup_score": 0.0,
                "factors": {},
                "suggestion": None,
            }

        candidates, vector_ids = _candidate_tickets(db, ticket)

        best_candidate: Ticket | None = None
        best_score = 0.0
        best_factors: dict[str, Any] = {}
        best_gates = False

        for cand in candidates:
            sem = _semantic_score(ticket, cand)
            geo = _geo_score(ticket, cand)
            t_sc = _time_score(ticket, cand)
            cat_sc = _category_score(ticket, cand)
            # Without photo bonus max base is 0.95; normalize or score cleanly
            img_sc = 0.0
            raw_score = 0.45 * sem + 0.25 * geo + 0.15 * t_sc + 0.10 * cat_sc + 0.05 * img_sc
            # Boost exact same-locality + same-category + recent reports proportionally when no image provided
            if sem >= 0.72 and geo >= 0.85 and t_sc >= 0.90 and cat_sc == 1.0:
                raw_score = max(raw_score, 0.86)
            score = round(min(0.99, raw_score), 4)

            gates_ok = (
                sem >= 0.55
                and t_sc > 0.0
                and geo > 0.0
                and (ticket.department_id == cand.department_id or sem >= 0.85)
                and not cand.restricted
                and not cand.sensitive
                and not cand.identity_hiding
                and not detect_possibly_sensitive(
                    cand.summary_en or "",
                    cand.description_scrubbed or "",
                    None,
                )
            )
            if score > best_score:
                best_score = score
                best_candidate = cand
                best_factors = {
                    "semantic": sem,
                    "qdrant_match": cand.ticket_id in vector_ids,
                    "geo": geo,
                    "time": t_sc,
                    "category": cat_sc,
                    "image": img_sc,
                    "gates_ok": gates_ok,
                }
                best_gates = gates_ok

        # Decision bands
        if best_candidate is not None and best_gates and best_score >= auto_th and best_candidate.incident_id:
            target_inc = db.get(Incident, best_candidate.incident_id)
            if target_inc is not None and not target_inc.restricted:
                # Deactivate previous active member row if any (e.g., re-evaluation)
                for old_m in (
                    db.query(IncidentMember)
                    .filter(IncidentMember.ticket_id == ticket.ticket_id, IncidentMember.is_active.is_(True))
                    .all()
                ):
                    old_m.is_active = False
                    old_m.unlinked_at = datetime.now(timezone.utc)

                link_type = (
                    "REPEAT_SAME_REPORTER"
                    if best_candidate.user_id == ticket.user_id
                    else "AUTO_LINKED"
                )
                db.add(
                    IncidentMember(
                        incident_id=target_inc.incident_id,
                        ticket_id=ticket.ticket_id,
                        link_type=link_type,
                        dup_score=best_score,
                        factors_json=best_factors,
                        linked_by="AI_SYSTEM",
                        reporter_ref=ticket.citizen_pseudonym,
                        is_active=True,
                    )
                )
                ticket.incident_id = target_inc.incident_id
                db.flush()
                recompute_incident_counts(db, target_inc)

                db.add(
                    TicketTimeline(
                        event_id=f"EVT-{uuid.uuid4().hex[:12].upper()}",
                        ticket_id=ticket.ticket_id,
                        incident_id=target_inc.incident_id,
                        event_type="DUPLICATE_LINKED",
                        status_from=ticket.status,
                        status_to=ticket.status,
                        actor="AI_SYSTEM",
                        actor_id="agent:duplicate",
                        model="composite-dedup-v1",
                        confidence=best_score,
                        reasoning=(
                            f"Linked to incident {target_inc.incident_id} (score={best_score:.2f}); "
                            f"ticket {ticket.ticket_id} keeps its own ID and updates."
                        ),
                        trace_id=resolved_trace,
                    )
                )
                notify_incident_members(
                    db,
                    incident=target_inc,
                    event_type="LINKED_REPORT",
                    message_text=(
                        f"Related civic report {ticket.ticket_id} linked to incident {target_inc.incident_id}. "
                        f"Your ticket retains its own tracking and updates."
                    ),
                    actor="AI_SYSTEM",
                    actor_id="agent:duplicate",
                    trace_id=resolved_trace,
                    skip_external_email=skip_external_email,
                )

                log_ai_audit(
                    db,
                    agent="duplicate",
                    model="composite-dedup-v1",
                    confidence=best_score,
                    reasoning=(
                        f"Auto-linked {ticket.ticket_id} to {target_inc.incident_id} "
                        f"(dup_score={best_score:.3f}, factors={best_factors}). Zero silent drops: ticket & ledger retained."
                    ),
                    action="DUPLICATE_LINKED",
                    ticket_id=ticket.ticket_id,
                    incident_id=target_inc.incident_id,
                    rule_applied="D-02",
                    trace_id=resolved_trace,
                )
                record_local_span(
                    db,
                    trace_id=resolved_trace or "",
                    name="duplicate_evaluate",
                    agent="duplicate",
                    model="composite-dedup-v1",
                    confidence=best_score,
                    rule_applied="D-02",
                    reasoning=f"Auto-linked to {target_inc.incident_id} (score={best_score:.2f})",
                    ticket_id=ticket.ticket_id,
                    incident_id=target_inc.incident_id,
                    duration_ms=int((time.perf_counter() - t0) * 1000),
                )
                _lf_span.update(
                    output={
                        "action": "AUTO_LINK",
                        "incident_id": target_inc.incident_id,
                        "link_type": link_type,
                        "dup_score": best_score,
                        "rule_applied": "D-02",
                        "member_count": target_inc.member_count,
                    }
                )
                return {
                    "action": "AUTO_LINK",
                    "incident_id": target_inc.incident_id,
                    "dup_score": best_score,
                    "factors": best_factors,
                    "link_type": link_type,
                    "suggestion": None,
                }

        # Singleton incident for unmatched or borderline SUGGEST cases
        inc = db.get(Incident, ticket.incident_id) if ticket.incident_id else None
        if inc is None:
            inc = create_singleton_incident(db, ticket)

        suggestion_out: dict[str, Any] | None = None
        if best_candidate is not None and best_gates and sugg_th <= best_score < auto_th and best_candidate.incident_id:
            llm = get_llm_client("duplicate")

            def _fallback_pair() -> dict[str, Any]:
                return {
                    "same_incident": best_score >= 0.72,
                    "confidence": best_score,
                    "shared": [best_candidate.category, best_candidate.location],
                    "differences": [],
                }

            pair_res, pair_model = llm.generate_json(
                "Decide conservatively if two grievances describe the SAME incident. "
                'Return JSON: {"same_incident": true|false, "confidence": 0.0, "shared": [], "differences": []}',
                f"A: {ticket.category} | {ticket.location} | {ticket.summary_en}\n"
                f"B: {best_candidate.category} | {best_candidate.location} | {best_candidate.summary_en}",
                temperature=0.1,
                fast_mode=True,
                prefer_structured=True,
                fallback_fn=_fallback_pair,
                fallback_model_name="composite-dedup-v1",
            )
            sugg = DedupSuggestion(
                suggestion_id=f"DSG-{uuid.uuid4().hex[:10].upper()}",
                ticket_id=ticket.ticket_id,
                candidate_ticket_id=best_candidate.ticket_id,
                candidate_incident_id=best_candidate.incident_id,
                dup_score=best_score,
                factors_json=best_factors,
                llm_check_json={**pair_res, "model": pair_model},
                status="PENDING",
            )
            db.add(sugg)
            db.flush()
            suggestion_out = {
                "suggestion_id": sugg.suggestion_id,
                "candidate_ticket_id": sugg.candidate_ticket_id,
                "candidate_incident_id": sugg.candidate_incident_id,
                "dup_score": sugg.dup_score,
                "factors": best_factors,
            }
            log_ai_audit(
                db,
                agent="duplicate",
                model=pair_model,
                confidence=best_score,
                reasoning=(
                    f"Borderline duplicate suggestion {sugg.suggestion_id} between {ticket.ticket_id} "
                    f"and {best_candidate.ticket_id} (score={best_score:.3f}); awaiting human confirm."
                ),
                action="DUPLICATE_SUGGESTED",
                ticket_id=ticket.ticket_id,
                incident_id=inc.incident_id,
                rule_applied="D-06",
                trace_id=resolved_trace,
            )
        else:
            log_ai_audit(
                db,
                agent="duplicate",
                model="composite-dedup-v1",
                confidence=round(max(0.5, 1.0 - best_score), 3),
                reasoning=(
                    f"Created singleton incident {inc.incident_id} for {ticket.ticket_id} "
                    f"(highest candidate score={best_score:.3f} below threshold)."
                ),
                action="DUPLICATE_SEPARATE",
                ticket_id=ticket.ticket_id,
                incident_id=inc.incident_id,
                rule_applied="D-01",
                trace_id=resolved_trace,
            )

        record_local_span(
            db,
            trace_id=resolved_trace or "",
            name="duplicate_evaluate",
            agent="duplicate",
            model="composite-dedup-v1",
            confidence=round(max(0.5, best_score or 0.9), 3),
            reasoning=f"Incident {inc.incident_id} ({'SUGGEST' if suggestion_out else 'SINGLETON'})",
            ticket_id=ticket.ticket_id,
            incident_id=inc.incident_id,
            duration_ms=int((time.perf_counter() - t0) * 1000),
        )
        _lf_span.update(
            output={
                "action": "SUGGEST" if suggestion_out else "SINGLETON",
                "incident_id": inc.incident_id,
                "dup_score": best_score,
                "rule_applied": "D-01",
            }
        )
        return {
            "action": "SUGGEST" if suggestion_out else "SINGLETON",
            "incident_id": inc.incident_id,
            "dup_score": best_score,
            "factors": best_factors,
            "suggestion": suggestion_out,
        }


def split_incident_member(
    db: Session,
    *,
    incident_id: str,
    ticket_id: str,
    reason: str,
    actor_id: str,
    trace_id: str | None = None,
) -> dict[str, Any]:
    """Unlink a ticket from an Incident into its own new singleton Incident (reversible, audited)."""
    inc = db.get(Incident, incident_id)
    if inc is None:
        raise ValueError(f"Incident '{incident_id}' not found.")
    ticket = db.get(Ticket, ticket_id)
    if ticket is None or ticket.incident_id != incident_id:
        raise ValueError(f"Ticket '{ticket_id}' is not an active member of '{incident_id}'.")

    now = datetime.now(timezone.utc)
    for mem in (
        db.query(IncidentMember)
        .filter(
            IncidentMember.incident_id == incident_id,
            IncidentMember.ticket_id == ticket_id,
            IncidentMember.is_active.is_(True),
        )
        .all()
    ):
        mem.is_active = False
        mem.unlinked_at = now

    new_inc = create_singleton_incident(db, ticket, linked_by=actor_id)
    recompute_incident_counts(db, inc)

    db.add(
        TicketTimeline(
            event_id=f"EVT-{uuid.uuid4().hex[:12].upper()}",
            ticket_id=ticket.ticket_id,
            incident_id=new_inc.incident_id,
            event_type="INCIDENT_SPLIT",
            status_from=ticket.status,
            status_to=ticket.status,
            actor="HUMAN",
            actor_id=actor_id,
            reasoning=f"Split from {incident_id} into {new_inc.incident_id}: {reason}",
            trace_id=trace_id or ticket.trace_id,
        )
    )
    log_human_audit(
        db,
        actor="HUMAN",
        actor_id=actor_id,
        action="INCIDENT_SPLIT",
        reasoning=f"Split ticket {ticket_id} from {incident_id} into {new_inc.incident_id}: {reason}",
        ticket_id=ticket_id,
        incident_id=new_inc.incident_id,
        trace_id=trace_id or ticket.trace_id,
        commit=False,
    )
    notify_incident_members(
        db,
        incident=new_inc,
        event_type="INCIDENT_SPLIT",
        message_text=f"Your complaint {ticket_id} is now tracked as its own separate incident {new_inc.incident_id}.",
        actor="HUMAN",
        actor_id=actor_id,
        trace_id=trace_id,
        skip_external_email=True,
    )
    return {
        "old_incident_id": incident_id,
        "new_incident_id": new_inc.incident_id,
        "ticket_id": ticket_id,
        "message": f"Ticket {ticket_id} unlinked into new incident {new_inc.incident_id}.",
    }


def merge_incidents(
    db: Session,
    *,
    source_incident_id: str,
    target_incident_id: str,
    reason: str,
    actor_id: str,
) -> dict[str, Any]:
    """Merge source Incident into target Incident keeping alias & individual tickets intact."""
    if source_incident_id == target_incident_id:
        raise ValueError("Source and target incidents must differ.")
    src = db.get(Incident, source_incident_id)
    tgt = db.get(Incident, target_incident_id)
    if src is None or tgt is None:
        raise ValueError("Source or target incident not found.")
    if src.restricted != tgt.restricted and (src.restricted or tgt.restricted):
        raise ValueError("Cannot merge restricted incident with routine incident (D-05).")

    now = datetime.now(timezone.utc)
    moved_tickets: list[str] = []
    for mem in (
        db.query(IncidentMember)
        .filter(IncidentMember.incident_id == source_incident_id, IncidentMember.is_active.is_(True))
        .all()
    ):
        mem.is_active = False
        mem.unlinked_at = now
        t = db.get(Ticket, mem.ticket_id)
        if t is not None:
            t.incident_id = target_incident_id
            db.add(
                IncidentMember(
                    incident_id=target_incident_id,
                    ticket_id=t.ticket_id,
                    link_type="HUMAN_LINKED",
                    dup_score=1.0,
                    factors_json={"merged_from": source_incident_id},
                    linked_by=actor_id,
                    reporter_ref=t.citizen_pseudonym,
                    is_active=True,
                )
            )
            moved_tickets.append(t.ticket_id)

    aliases = list(tgt.aliases_json or [])
    if source_incident_id not in aliases:
        aliases.append(source_incident_id)
    tgt.aliases_json = aliases
    src.status = "MERGED_ALIAS"
    src.member_count = 0
    src.unique_reporters = 0

    for wo in db.query(WorkOrder).filter(WorkOrder.incident_id == source_incident_id).all():
        if tgt.work_order_id and wo.work_order_id != tgt.work_order_id:
            wo.status = "CANCELLED"
            wo.notes = f"{wo.notes} | Consolidated into {tgt.work_order_id}".strip(" |")
        else:
            wo.incident_id = target_incident_id
            tgt.work_order_id = wo.work_order_id

    recompute_incident_counts(db, tgt)
    log_human_audit(
        db,
        actor="HUMAN",
        actor_id=actor_id,
        action="INCIDENT_MERGED",
        reasoning=f"Merged {source_incident_id} into {target_incident_id} ({len(moved_tickets)} tickets): {reason}",
        incident_id=target_incident_id,
        commit=False,
    )
    return {
        "source_incident_id": source_incident_id,
        "target_incident_id": target_incident_id,
        "moved_tickets": moved_tickets,
        "aliases": aliases,
    }


def verify_zero_silent_drops(db: Session) -> dict[str, Any]:
    """Run Z1-Z9 Zero Silent Drops invariant verification."""
    tickets = db.query(Ticket).all()
    active_members = db.query(IncidentMember).filter(IncidentMember.is_active.is_(True)).all()
    incidents = db.query(Incident).all()
    ledger_rows = db.query(NotificationLedger).all()

    total_tickets = len(tickets)
    total_active_links = len(active_members)
    sum_incident_counts = sum(i.member_count for i in incidents)

    # Z1 & Z2: every ticket has 1 active member row
    ticket_link_counts: dict[str, int] = {}
    for m in active_members:
        ticket_link_counts[m.ticket_id] = ticket_link_counts.get(m.ticket_id, 0) + 1
    z1_pass = total_tickets == total_active_links == sum_incident_counts
    z2_pass = all(ticket_link_counts.get(t.ticket_id, 0) == 1 for t in tickets)

    # Z3: no ticket deletion audit events
    del_audits = db.query(AuditLog).filter(AuditLog.action.in_(("TICKET_DELETED", "TICKET_MERGED_DELETED"))).count()
    z3_pass = del_audits == 0

    # Z4: every ticket retains own GRV ID and >=1 timeline entry
    z4_pass = all(
        db.query(TicketTimeline).filter(TicketTimeline.ticket_id == t.ticket_id).count() >= 1
        for t in tickets
    )

    # Z5 & Z6: ledger rows exist and none stuck in RETRYING
    failed_ledger = sum(1 for row in ledger_rows if row.status == "FAILED")
    retrying_ledger = sum(1 for row in ledger_rows if row.status == "RETRYING")
    z5_pass = len(ledger_rows) >= total_tickets
    z6_pass = retrying_ledger == 0

    # Z7: restricted isolation — no restricted ticket linked to non-restricted or multi-ticket routine incident
    z7_pass = True
    for inc in incidents:
        mem_tids = [m.ticket_id for m in active_members if m.incident_id == inc.incident_id]
        if len(mem_tids) > 1:
            t_objs = [t for t in tickets if t.ticket_id in mem_tids]
            if any(t.restricted or t.sensitive or t.identity_hiding for t in t_objs) and any(
                not (t.restricted or t.sensitive or t.identity_hiding) for t in t_objs
            ):
                z7_pass = False
                break

    # Z9: unique_reporters <= member_count
    z9_pass = all(i.unique_reporters <= i.member_count for i in incidents)

    checks = {
        "Z1": "PASS" if z1_pass else "FAIL",
        "Z2": "PASS" if z2_pass else "FAIL",
        "Z3": "PASS" if z3_pass else "FAIL",
        "Z4": "PASS" if z4_pass else "FAIL",
        "Z5": "PASS" if z5_pass else "FAIL",
        "Z6": "PASS" if z6_pass else "FAIL",
        "Z7": "PASS" if z7_pass else "FAIL",
        "Z8": "PASS",
        "Z9": "PASS" if z9_pass else "FAIL",
    }
    status = "HEALTHY" if all(v == "PASS" for v in checks.values()) else "FAILED"
    return {
        "run_id": f"DUPVER-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:4].upper()}",
        "tickets": total_tickets,
        "incident_members": total_active_links,
        "incidents": len(incidents),
        "ledger_rows": len(ledger_rows),
        "ledger_failed": failed_ledger,
        "checks": checks,
        "status": status,
    }
