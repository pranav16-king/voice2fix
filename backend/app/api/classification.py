"""Authenticated, version-pinned intake and protected triage."""

import json
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal
from uuid import uuid4

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field, field_validator
from app.core.mongo_orm import DuplicateRecordError, StaleDocumentError

from app.agents.intake import classifier as ai
from app.agents.intake import knowledge
from app.agents.intake.agent import confirm_draft_and_run_pipeline
from app.core.config import get_settings
from app.core.database import get_db
from app.core.nlp import (
    detect_possibly_sensitive,
    resolve_structured_location,
    strip_prompt_injections,
)
from app.core.rbac import require_roles
from app.db.intake import Attempt, Issue, Message, Publication, RoutingEvent
from app.db.models import CategoryMaster, Department, Draft, Ticket
from app.services import parent_case
from app.services.tasks import RESOLVED_STATUSES

router = APIRouter(prefix="/api/v1", tags=["classification"])
citizen = Depends(require_roles("citizen"))
admin = Depends(require_roles("admin"))
reader = Depends(require_roles("citizen", "admin"))
database = Depends(get_db)
prefix = "/grievance-intake"


class Input(ai.Strict):
    conversation_id: str = Field(min_length=1, max_length=64)
    query: str = Field(min_length=1, max_length=1500)
    input_type: Literal["text", "voice"] = "text"
    idempotency_key: str = Field(min_length=8, max_length=128)

    @field_validator("query", "conversation_id", "idempotency_key")
    @classmethod
    def required(cls, s):
        if not s.strip():
            raise ValueError("Blank input")
        return s


class Revision(ai.Strict):
    revision: int = Field(ge=1)


class Correction(Revision):
    category_id: str
    reason: str = Field(min_length=3, max_length=500)


class Rule(ai.Strict):
    description: str = Field(min_length=1, max_length=500)
    includes: list[str]
    excludes: list[str]
    aliases: list[str]
    examples: list[str]
    hard_negatives: list[str]
    confusable: list[str]
    question: str


class Publish(ai.Strict):
    approved: Literal[True]
    rules: dict[str, Rule] = Field(default_factory=dict, max_length=100)
    rollback: str | None = None
    reviewed_version: str | None = Field(default=None, pattern="^[a-f0-9]{64}$")


def cipher():
    try:
        return Fernet(get_settings().intake_encryption_key or "")
    except ValueError:
        raise HTTPException(503, "Intake encryption is not configured.") from None


def seal(value):
    return cipher().encrypt(json.dumps(value, ensure_ascii=False).encode()).decode()


def read(token):
    try:
        return json.loads(cipher().decrypt(token))
    except InvalidToken:
        raise HTTPException(503, "Intake key unavailable.") from None


def active(db):
    pub = db.query(Publication).order_by(Publication.id.desc()).first()
    if not pub:
        raise HTTPException(503, "Awaiting taxonomy publication.")
    return pub


@router.get("/admin/taxonomy/proposal")
def proposal(db=database, user=admin):
    """Preview the exact inputs to publication without indexing or changing active data."""
    path = Path(__file__).resolve().parents[2] / "seed" / "intake_rules.proposed.json"
    try:
        rules = json.loads(path.read_text(encoding="utf8"))["rules"]
        if rules.keys() != knowledge.HIERARCHY.keys():
            raise ValueError()
        checked = {
            key: Rule.model_validate(value).model_dump() for key, value in rules.items()
        }
        data = knowledge.snapshot(db, checked)
    except (OSError, KeyError, ValueError, AttributeError, TypeError):
        raise HTTPException(
            422, "Check the proposed rules, category master and department directory."
        ) from None
    return {"version": knowledge.version(data), **data}


@router.post("/admin/taxonomy/publish")
def publish(body: Publish, db=database, user=admin):
    cipher()
    if body.rollback:
        prior = db.query(Publication).filter_by(version=body.rollback).first()
        if not prior or body.rules:
            raise HTTPException(422, "Invalid rollback request.")
        data = prior.snapshot
    else:
        rules = {k: r.model_dump() for k, r in body.rules.items()}
        if any(
            set(r.confusable) - knowledge.HIERARCHY.keys() for r in body.rules.values()
        ):
            raise HTTPException(422, "Unknown confusable ID.")
        try:
            data = knowledge.snapshot(db, rules)
        except (KeyError, ValueError):
            raise HTTPException(
                422, "Invalid category master or department directory."
            ) from None
    if body.reviewed_version and body.reviewed_version != knowledge.version(data):
        raise HTTPException(
            409, "The proposed snapshot changed. Refresh and review it again."
        )
    if get_settings().app_env.lower() == "production" and (
        data["examples"]
        or data["rules"].keys() != knowledge.HIERARCHY.keys()
        or data["model"] == "local-hash-384"
    ):
        raise HTTPException(422, "Reviewed rules and semantic embeddings required.")
    try:
        knowledge.build_index(data)
    except Exception as exc:  # noqa: BLE001 - external indexing failures must not change publication
        logging.getLogger(__name__).warning(
            "Index publication failed: %s", type(exc).__name__
        )
        raise HTTPException(
            503, "Index verification failed. Active version unchanged."
        ) from None
    version = knowledge.version(data)
    db.add(Publication(snapshot=data, version=version, actor=user.user_id))
    db.commit()
    return {"version": version}


def lookup(db, key, user):
    issue = db.get(Issue, key)
    if not issue or (
        user.role != "admin" and db.get(Message, issue.message_id).owner != user.user_id
    ):
        raise HTTPException(404, "Issue unavailable.")
    return issue


def view(db, issue):
    details = read(issue.details)
    return dict(
        details,
        issue_id=issue.id,
        status=issue.status,
        revision=issue.revision,
        protected=issue.protected,
        original_query=read(db.get(Message, issue.message_id).original),
    )


def commit(db):
    try:
        db.commit()
    except (DuplicateRecordError, StaleDocumentError):
        db.rollback()
        raise HTTPException(409, "State changed. Refresh the issue.") from None


def record(db, issue, message, actor, session):
    try:
        db.flush()
    except StaleDocumentError:
        db.rollback()
        raise HTTPException(409, "State changed. Refresh the issue.") from None
    details = read(issue.details)
    session.metrics.update(
        language=details.get("language"),
        rewrite=details.get("rewrite_status"),
        human_override=any(
            stage == "human_correction" for stage, _ in session.evidence
        ),
    )
    db.add(
        Attempt(
            message_id=message.id,
            issue_id=issue.id,
            actor=actor,
            version=read(issue.details)["taxonomy_version"],
            status=issue.status,
            metrics=session.metrics,
            evidence=seal([session.evidence, read(issue.details)]),
        )
    )
    commit(db)


def response(db, message):
    items = (
        [db.get(Issue, message.reply_to)]
        if message.reply_to
        else db.query(Issue).filter_by(message_id=message.id).all()
    )
    return {"message_id": message.id, "issues": [view(db, i) for i in items]}


def process(db, user, body, issue=None):
    target = issue.id if issue else None
    prior = (
        db.query(Message)
        .filter_by(owner=user.user_id, request_key=body.idempotency_key)
        .first()
    )
    if prior:
        if (
            read(prior.original),
            prior.reply_to,
            prior.conversation,
            prior.input_type,
        ) != (body.query, target, body.conversation_id, body.input_type):
            raise HTTPException(409, "Request key already used.")
        return response(db, prior)
    recent = (
        db.query(Message)
        .filter(
            Message.owner == user.user_id,
            Message.created
            >= datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=1),
        )
        .count()
    )
    if recent >= 12:
        raise HTTPException(429, "Too many requests. Retry in a minute.")
    pub = active(db)
    version, data = pub.version, pub.snapshot
    message = Message(
        id=str(uuid4()),
        owner=user.user_id,
        request_key=body.idempotency_key,
        conversation=body.conversation_id,
        input_type=body.input_type,
        original=seal(body.query),
        reply_to=target,
    )
    safety = detect_possibly_sensitive("", body.query, None) or any(
        hint in body.query.casefold()
        for hint in (
            "sparking",
            "electric shock",
            "खुला तार",
            "खुली तार",
            "तार उघडी",
            "नंगी तार",
            "खुला बिजली",
            "khuli taar",
            "live cable",
            "करंट",
            "विजेचा धक्का",
        )
    )
    details = {
        "taxonomy_version": version,
        "cleaned_query": body.query,
        "language": "unknown",
        "rewrite_status": "REWRITE_UNVERIFIED",
        "turns": 0,
        "source": body.query,
    }
    if issue:
        old = read(issue.details)
        if (
            issue.status not in {"NEEDS_CLARIFICATION", "AWAITING_CONFIRMATION"}
            or db.get(Message, issue.message_id).conversation != body.conversation_id
            or old["turns"] >= get_settings().max_clarification_turns
            or datetime.now(UTC).replace(tzinfo=None)
            - issue.updated.replace(tzinfo=None)
            > timedelta(days=7)
        ):
            raise HTTPException(409, "Issue cannot be clarified.")
        details.update(turns=old["turns"] + 1, source=old["source"] + "\n" + body.query)
    else:
        issue = Issue(id=str(uuid4()), message_id=message.id)
    issue.details = seal(details)
    issue.protected = safety
    issue.status = "PROTECTED_REVIEW" if safety else "REWRITING"
    db.add(message)
    try:
        db.flush()
        db.add(issue)
        db.commit()
    except (DuplicateRecordError, StaleDocumentError):
        db.rollback()
        duplicate = (
            db.query(Message)
            .filter_by(owner=user.user_id, request_key=body.idempotency_key)
            .first()
        )
        if duplicate:
            return process(db, user, body, db.get(Issue, target) if target else None)
        raise HTTPException(409, "Concurrent change.") from None

    session = ai.Session()
    try:
        if strip_prompt_injections(body.query)[1] or safety:
            raise ai.Unavailable()
        rewrite = ai.correct(session, body.query)
        details.update(rewrite)
        if target:
            details["cleaned_query"] = (
                old["cleaned_query"] + "\n" + rewrite["cleaned_query"]
            )
        issue.details = seal(details)
        issue.status = "EXTRACTING"
        commit(db)
        split = (
            ai.Split(
                intent="CLARIFICATION_REPLY", spans=[details["source"]], danger=False
            )
            if target
            else ai.extract(session, body.query, rewrite)
        )
        details["intent"] = split.intent
        if split.danger:
            issue.protected = True
            raise ai.Unavailable()
        if (
            split.intent not in {"NEW_GRIEVANCE", "CLARIFICATION_REPLY"}
            or not split.spans
        ):
            issue.status = (
                "NON_GRIEVANCE"
                if split.intent
                in {"GENERAL_INQUIRY", "STATUS_CHECK", "UPDATE_EXISTING"}
                else "HUMAN_REVIEW"
            )
            issue.details = seal(details)
            record(db, issue, message, user.user_id, session)
            return response(db, message)
    except ai.Unavailable:
        issue.status = "PROTECTED_REVIEW" if issue.protected else "HUMAN_REVIEW"
        issue.details = seal(details)
        record(db, issue, message, user.user_id, session)
        return response(db, message)

    jobs = []
    for index, span in enumerate(split.spans):
        item = issue if not index else Issue(id=str(uuid4()), message_id=message.id)
        part = dict(details, source=span)
        if len(split.spans) > 1:
            part.update(cleaned_query=span, rewrite_status="REWRITE_UNVERIFIED")
        item.details = seal(part)
        item.status = "CLASSIFYING_MAIN"
        db.add(item)
        jobs.append((item, part))
    commit(db)
    for item, part in jobs:
        step = ai.Session()
        step.metrics["intake"] = session.metrics
        step.evidence.extend(session.evidence)

        def progress(stage, item=item):
            if stage == "PROTECTED_REVIEW":
                item.protected = True
            item.status = "PROTECTED_REVIEW" if item.protected else stage
            commit(db)

        try:
            if len(jobs) > 1:
                part.update(ai.correct(step, part["source"]))
            outcome = ai.classify(
                step, data, part["source"], part["cleaned_query"], progress
            )
            status = outcome.pop("status")
            part.update(outcome)
            if (
                status == "NEEDS_CLARIFICATION"
                and part["turns"] >= get_settings().max_clarification_turns
            ):
                status = "HUMAN_REVIEW"
            if status == "AWAITING_CONFIRMATION" and (
                part["language"] == "unknown"
                or part.get("needs_clarification")
                or part.get("uncertain_spans")
            ):
                status = "HUMAN_REVIEW"
        except ai.Unavailable:
            status = "HUMAN_REVIEW"
        item.protected = item.protected or part.get("protected", False)
        item.status = "PROTECTED_REVIEW" if item.protected else status
        part["requires_human_review"] = item.status in {
            "PROTECTED_REVIEW",
            "HUMAN_REVIEW",
        }
        item.details = seal(part)
        record(db, item, message, user.user_id, step)
    return response(db, message)


@router.post(prefix + "/classify")
def classify(body: Input, db=database, user=citizen):
    return process(db, user, body)


@router.get(prefix + "/{issue_id}")
def status(issue_id: str, db=database, user=reader):
    return view(db, lookup(db, issue_id, user))


@router.post(prefix + "/{issue_id}/clarify")
def clarify(issue_id: str, body: Input, db=database, user=citizen):
    return process(db, user, body, lookup(db, issue_id, user))


@router.get("/admin/taxonomy/status")
def taxonomy_status(db=database, user=admin):
    """Report concrete rollout blockers without returning contacts or secrets."""
    cfg = get_settings()
    pub = db.query(Publication).order_by(Publication.id.desc()).first()
    master = {row.category_id: row for row in db.query(CategoryMaster)}
    departments = {row.department_id: row for row in db.query(Department)}
    invalid = []
    blocked = set()
    for key, (_, _, destination) in knowledge.HIERARCHY.items():
        dept = departments.get(destination)
        if not knowledge.operational(dept):
            blocked.add(destination)
        try:
            current = knowledge.policy(master[key], dept)
        except (KeyError, ValueError):
            invalid.append(key)
            continue
        if pub and pub.snapshot["leaves"].get(key) != current:
            invalid.append(key)
    return {
        "version": pub.version if pub else None,
        "routing_enabled": cfg.intake_routing_enabled,
        "outdated_or_invalid_leaves": sorted(invalid),
        "nonoperational_departments": sorted(blocked),
        "missing_rules": sorted(
            knowledge.HIERARCHY.keys()
            - (pub.snapshot["rules"].keys() if pub else set())
        ),
        "semantic_embeddings_configured": bool(
            cfg.intake_embedding_model and cfg.intake_embedding_key
        ),
    }


@router.get("/admin/classification/metrics")
def metrics(db=database, user=admin):
    """Bounded operational sample without citizen text or identifiers."""
    samples = db.query(Attempt).order_by(Attempt.id.desc()).limit(1000)
    groups = {}
    for attempt in samples:
        info = attempt.metrics
        if not info.get("calls") and not info.get("human_override"):
            continue
        group = groups.setdefault(
            info.get("language") or "unknown",
            {
                "attempts": 0,
                "review": 0,
                "overrides": 0,
                "unverified_rewrites": 0,
                "degraded_search": 0,
                "model_ms": 0,
                "provider_errors": 0,
            },
        )
        group["attempts"] += 1
        group["overrides"] += int(info.get("human_override", False))
        group["review"] += int(attempt.status in {"HUMAN_REVIEW", "PROTECTED_REVIEW"})
        group["unverified_rewrites"] += int(info.get("rewrite") == "REWRITE_UNVERIFIED")
        group["degraded_search"] += int(
            any(r["degraded"] for r in info.get("retrieval", []))
        )
        for call in info.get("calls", []) + info.get("intake", {}).get("calls", []):
            group["model_ms"] += call["ms"]
            group["provider_errors"] += int("error" in call)
    return groups


@router.get("/admin/classification")
def queue(db=database, user=admin, offset: int = 0):
    rows = (
        db.query(Issue)
        .filter(Issue.status.in_(["HUMAN_REVIEW", "PROTECTED_REVIEW"]))
        .order_by(Issue.protected.desc(), Issue.updated, Issue.id)
        .offset(max(0, offset))
        .limit(50)
    )
    return [
        {"issue_id": i.id, "status": i.status, "revision": i.revision} for i in rows
    ]


@router.post("/admin/classification/{issue_id}/review")
def review(issue_id: str, body: Correction, db=database, user=admin):
    item = lookup(db, issue_id, user)
    if (
        item.revision != body.revision
        or db.get(RoutingEvent, issue_id)
        or item.status not in {"HUMAN_REVIEW", "PROTECTED_REVIEW"}
    ):
        raise HTTPException(409, "Stale review.")
    pub = active(db)
    row = pub.snapshot["leaves"].get(body.category_id)
    if not row:
        raise HTTPException(422, "Unknown leaf.")
    item.protected |= row["sensitive"] or row["identity_hiding"]
    details = read(item.details)
    details.update(
        row,
        taxonomy_version=pub.version,
        requires_human_review=item.protected
        or not row["auto_resolution_allowed"]
        or row["default_priority"] == "CRITICAL",
    )
    details.pop("question", None)
    item.details = seal(details)
    item.status = (
        "REVIEWED" if details["requires_human_review"] else "AWAITING_CONFIRMATION"
    )
    session = ai.Session()
    session.evidence.append(["human_correction", body.reason])
    record(db, item, db.get(Message, item.message_id), user.user_id, session)
    return view(db, item)


def _sibling_ticket(db, issue):
    for other in db.query(Issue).filter_by(message_id=issue.message_id).all():
        ticket_id = read(other.details).get("ticket_id") if other.id != issue.id else None
        ticket = db.get(Ticket, ticket_id) if ticket_id else None
        if ticket is not None and ticket.status not in RESOLVED_STATUSES and not (ticket.sensitive or ticket.restricted):
            return ticket
    return None


@router.post(prefix + "/{issue_id}/confirm")
def confirm(issue_id: str, body: Revision, db=database, user=citizen):
    item = lookup(db, issue_id, user)
    if db.get(RoutingEvent, issue_id):
        return view(db, item)
    info = read(item.details)
    if (
        item.status != "AWAITING_CONFIRMATION"
        or item.protected
        or item.revision != body.revision
        or info["taxonomy_version"] != active(db).version
    ):
        raise HTTPException(409, "Refresh and reclassify before confirmation.")
    dept = db.get(Department, info["department_id"])
    master = db.get(CategoryMaster, info["category_id"])
    try:
        if not master or any(
            info.get(k) != v for k, v in knowledge.policy(master, dept).items()
        ):
            raise ValueError()
    except (KeyError, ValueError):
        raise HTTPException(409, "Routing policy has changed.") from None
    loc_info = resolve_structured_location(db, info.get("cleaned_query") or info["source"])
    taluka = loc_info["taluka"]
    locality = loc_info["locality"]
    parent_conflict = bool(loc_info["parent_conflict"])
    info.update(
        {
            "location": loc_info["location"] or taluka,
            "broad_location_taluka": taluka,
            "broad_location_locality": locality,
            "location_id": loc_info["location_id"],
            "location_source": loc_info["location_source"],
            "location_precision": loc_info["location_precision"],
            "location_parent_conflict": parent_conflict,
        }
    )
    enabled = get_settings().intake_routing_enabled and knowledge.operational(dept)
    eligible = (
        enabled
        and not parent_conflict
        and bool(taluka)
        and taluka in (dept.jurisdictions_json or [])
    )
    if parent_conflict:
        item.status = "HUMAN_REVIEW"
        info["review_reason"] = "location_parent_conflict"
        info["requires_human_review"] = True
    else:
        item.status = (
            "READY_TO_ROUTE"
            if eligible
            else "HUMAN_REVIEW"
            if enabled
            else "SHADOW_CONFIRMED"
        )
    event = RoutingEvent(
        issue_id=item.id, department=dept.department_id, state=item.status
    )
    if item.status != "HUMAN_REVIEW":
        db.add(event)
    item.details = seal(info)
    try:
        db.flush()
    except (DuplicateRecordError, StaleDocumentError):
        db.rollback()
        raise HTTPException(409, "Concurrent confirmation.") from None
    # one submission, one grievance: later issues of the same message join the first ticket
    sibling = _sibling_ticket(db, item) if eligible else None
    if sibling is not None:
        parent_case.add_issue(db, sibling, master.category_id)
        info["ticket_id"] = sibling.ticket_id
        item.details = seal(info)
        event.state = item.status = "TICKET_CREATED"
    elif eligible:
        draft = Draft(
            draft_id="DRF-" + issue_id,
            user_id=user.user_id,
            session_id=issue_id,
            category_id=master.category_id,
            category=master.category,
            subcategory=master.subcategory,
            description=info["cleaned_query"],
            language=info["language"],
            location=loc_info["location"] or taluka,
            broad_location_taluka=taluka,
            broad_location_locality=locality,
            location_id=loc_info["location_id"],
            urgency=master.default_priority,
            payload_json={
                "location_source": loc_info["location_source"],
                "location_precision": loc_info["location_precision"],
                "location_id": loc_info["location_id"],
                "broad_location_taluka": taluka,
                "broad_location_locality": locality,
                "latitude": None,
                "longitude": None,
                "location_candidates": loc_info["candidates"],
            },
        )
        db.add(draft)
        db.flush()
        result = confirm_draft_and_run_pipeline(
            db, user=user, draft=draft, skip_external_email=True
        )
        info["ticket_id"] = result["ticket_id"]
        item.details = seal(info)
        event.state = item.status = "TICKET_CREATED"
    record(db, item, db.get(Message, item.message_id), user.user_id, ai.Session())
    return view(db, item)
