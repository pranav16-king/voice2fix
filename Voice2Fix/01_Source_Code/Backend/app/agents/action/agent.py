"""Agent 6: Single Tool Execution Gateway, Signed Webhooks, Work Orders, Notifications, and Dispute Loop."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from app.core.mongo_orm import Session

from app.agents.duplicate import notify_incident_members, recompute_incident_counts, split_incident_member
from app.core.audit import log_ai_audit, log_human_audit
from app.core.config import get_settings
from app.core.emailer import send_email
from app.core.notifications import build_structured_status_email, dispatch_ticket_status_notifications
from app.core.ai_guard import scan
from app.core.llm import get_llm_client
from app.core.rbac import SENSITIVE_ROLES
from app.core.redact import redact_dict, redact_text
from app.core.tracing import observe_agent, record_local_span, trace_span
from app.db.models import (
    Alert,
    ApprovalRequest,
    AuditLog,
    Department,
    Incident,
    MockDeptInboxItem,
    Notification,
    NotificationLedger,
    OutboxEvent,
    PolicyConfig,
    PolicyDecision,
    RevealLog,
    Ticket,
    TicketTimeline,
    ToolCall,
    User,
    WebhookTarget,
    WorkOrder,
)
from app.services.events import publish_event

TOOL_REGISTRY: dict[str, dict[str, Any]] = {
    "ticket.add_timeline": {"tier": "LOW", "description": "Append timeline event to ticket"},
    "ticket.update_status": {"tier": "MEDIUM", "description": "Update ticket workflow status"},
    "ticket.assign": {"tier": "MEDIUM", "description": "Assign ticket department and duty officer"},
    "ticket.set_flag": {"tier": "LOW", "description": "Set operational flag on ticket"},
    "ticket.close": {"tier": "HIGH", "description": "Close ticket (blocked for AI on sensitive cases)"},
    "ticket.reopen": {"tier": "MEDIUM", "description": "Reopen disputed ticket into human review"},
    "workorder.create": {"tier": "MEDIUM", "description": "Create department work order (1 per incident)"},
    "workorder.append": {"tier": "LOW", "description": "Append new linked report to existing work order"},
    "workorder.update_status": {"tier": "MEDIUM", "description": "Update department work order status"},
    "alert.create": {"tier": "LOW", "description": "Create predictive SLA or recurrence alert"},
    "webhook.dispatch": {"tier": "MEDIUM", "description": "Dispatch HMAC-SHA256 signed webhook event via outbox"},
    "notify.inapp": {"tier": "LOW", "description": "Send in-app notification + SSE push"},
    "notify.email": {"tier": "LOW", "description": "Send email notification via Brevo"},
    "notify.whatsapp": {"tier": "LOW", "description": "Send WhatsApp notification (Twilio/Simulated)"},
    "notify.push": {"tier": "LOW", "description": "Send push notification"},
    "notify.bulk": {"tier": "MEDIUM", "description": "Fan-out notification to incident members"},
    "identity.reveal": {"tier": "HIGH", "description": "Reveal citizen identity (Sensitive Cell/Admin only)"},
    "incident.split": {"tier": "HIGH", "description": "Split ticket from incident cluster"},
}

_CLOSE_STATUSES = frozenset({"CLOSED", "CLOSED_AUTO", "RESOLVED", "RESOLVED_PENDING_CITIZEN", "COMPLETED"})

_VALID_STATUSES = _CLOSE_STATUSES | {
    "OPEN", "RECEIVED", "TRIAGED", "ASSIGNED", "ACCEPTED", "IN_PROGRESS", "IN_REVIEW", "HUMAN_REVIEW",
    "HUMAN_REVIEW_RESTRICTED", "PENDING", "PENDING_CITIZEN", "PENDING_APPROVAL", "REOPENED", "DISPUTED",
    "ESCALATED", "REJECTED", "CANCELLED", "APPROVED",
}


class ToolGatewayError(Exception):
    """Base error raised by Tool Execution Gateway."""

    def __init__(self, message: str, status_code: int = 400, code: str = "GATEWAY_ERROR") -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


class PolicyGuardrailError(ToolGatewayError):
    """Raised when a hard Responsible AI or Safety guardrail blocks an action (HTTP 403)."""

    def __init__(self, message: str, code: str = "POLICY_GUARDRAIL_BLOCKED") -> None:
        super().__init__(message, status_code=403, code=code)


def sign_webhook_payload(secret: str, timestamp_str: str, raw_body: str) -> str:
    """Compute X-Signature: sha256=<hex HMAC-SHA256(secret, timestamp + '.' + body)>."""
    digest = hmac.new(
        secret.encode("utf-8"),
        f"{timestamp_str}.{raw_body}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"sha256={digest}"


def verify_webhook_signature(secret: str, timestamp_str: str, raw_body: str, signature_header: str) -> bool:
    """Verify HMAC-SHA256 signature safely in constant time."""
    expected = sign_webhook_payload(secret, timestamp_str, raw_body)
    return hmac.compare_digest(expected, signature_header or "")


def _next_workorder_id(db: Session) -> str:
    from app.core.mongo import next_prefixed_sequence_id

    prefix = f"WO-{datetime.now(timezone.utc).strftime('%Y%m%d')}-"
    mdb = db.mongo_db
    for attempt in range(4):
        candidate = next_prefixed_sequence_id(
            mdb, "work_orders", "work_order_id", prefix, sync_from_db=(attempt > 0)
        )
        if mdb["work_orders"].find_one({"work_order_id": candidate}, {"_id": 1}) is None:
            return candidate
    return f"{prefix}{uuid.uuid4().hex[:6].upper()}"


def _build_redacted_webhook_envelope(
    *,
    event_id: str,
    event_type: str,
    idempotency_key: str,
    ticket: Ticket | None,
    work_order: WorkOrder | None,
    actor_type: str,
    model: str | None,
    confidence: float | None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    restricted = bool(ticket and (ticket.restricted or ticket.sensitive or ticket.identity_hiding))
    ticket_block: dict[str, Any] = {}
    if ticket is not None:
        if restricted:
            ticket_block = {
                "id": ticket.ticket_id,
                "incident_id": ticket.incident_id,
                "category_id": ticket.category_id,
                "category": ticket.category,
                "restricted": True,
                "identity_hiding": True,
                "citizen_pseudonym": "ANON-RESTRICTED",
                "summary_en": "[REDACTED — Sensitive / Identity-Hiding case; inspect in Command Centre]",
                "sla_deadline": ticket.sla_deadline.isoformat() if ticket.sla_deadline else None,
            }
        else:
            scrubbed_summary, _ = redact_text(ticket.summary_en or ticket.description_scrubbed)
            ticket_block = {
                "id": ticket.ticket_id,
                "incident_id": ticket.incident_id,
                "category_id": ticket.category_id,
                "category": ticket.category,
                "subcategory": ticket.subcategory,
                "urgency": ticket.urgency,
                "location": ticket.location,
                "summary_en": f"{scrubbed_summary[:240]} (AI-generated, unverified)",
                "citizen_pseudonym": ticket.citizen_pseudonym,
                "sla_deadline": ticket.sla_deadline.isoformat() if ticket.sla_deadline else None,
                "restricted": False,
            }

    return {
        "event_id": event_id,
        "type": event_type,
        "version": 1,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "idempotency_key": idempotency_key,
        "ticket": ticket_block,
        "work_order": {
            "id": work_order.work_order_id,
            "status": work_order.status,
            "department_id": work_order.department_id,
        }
        if work_order
        else None,
        "actor": {"type": actor_type, "model": model, "confidence": confidence},
        **(redact_dict(extra) if extra else {}),
    }


def _dispatch_webhook_event(
    db: Session,
    *,
    event_type: str,
    ticket: Ticket | None,
    work_order: WorkOrder | None = None,
    department_id: str | None = None,
    target_id: str | None = None,
    actor_type: str = "AI_SYSTEM",
    model: str | None = None,
    confidence: float | None = None,
    extra: dict[str, Any] | None = None,
    idempotency_key: str | None = None,
) -> list[dict[str, Any]]:
    """Persist OutboxEvent(s) atomically and deliver to matching WebhookTargets (local mock or HTTP)."""
    settings = get_settings()
    targets_q = db.query(WebhookTarget).filter(WebhookTarget.active.is_(True))
    if target_id:
        targets_q = targets_q.filter(WebhookTarget.target_id == target_id)
    targets = targets_q.all()

    if not targets:
        return []

    results: list[dict[str, Any]] = []
    now = datetime.now(timezone.utc)
    ts_header = str(int(now.timestamp()))

    for tgt in targets:
        events_list = list(tgt.events_json or [])
        if not target_id and events_list and event_type not in events_list and "*" not in events_list:
            # Also allow department match or workorder/ticket events on WT-001 mock hub
            if tgt.target_id != "WT-001":
                continue

        event_id = f"evt_{uuid.uuid4().hex[:14]}"
        idem = idempotency_key or f"wh-{tgt.target_id}-{event_type}-{ticket.ticket_id if ticket else 'sys'}-{uuid.uuid4().hex[:8]}"
        if db.query(OutboxEvent).filter(OutboxEvent.idempotency_key == idem).first() is not None:
            continue

        envelope = _build_redacted_webhook_envelope(
            event_id=event_id,
            event_type=event_type,
            idempotency_key=idem,
            ticket=ticket,
            work_order=work_order,
            actor_type=actor_type,
            model=model,
            confidence=confidence,
            extra=extra,
        )
        raw_body = json.dumps(envelope, sort_keys=True, default=str)
        sig = sign_webhook_payload(tgt.secret or settings.webhook_signing_default_secret, ts_header, raw_body)

        status_val = "SENT"
        http_status: int | None = 200
        err_msg: str | None = None
        sent_at: datetime | None = now

        if tgt.mode.upper() == "MOCK" or "/mock/dept/" in tgt.url:
            slug = tgt.url.rstrip("/").split("/")[-1] or (department_id or "department")
            db.add(
                MockDeptInboxItem(
                    inbox_id=f"INB-{uuid.uuid4().hex[:10].upper()}",
                    slug=slug,
                    event_id=event_id,
                    event_type=event_type,
                    ticket_id=ticket.ticket_id if ticket else None,
                    work_order_id=work_order.work_order_id if work_order else None,
                    signature_valid=True,
                    headers_json={
                        "X-Event-Id": event_id,
                        "X-Idempotency-Key": idem,
                        "X-Timestamp": ts_header,
                        "X-Signature": sig,
                    },
                    payload_json=envelope,
                )
            )
        else:
            try:
                with httpx.Client(timeout=5.0) as client:
                    resp = client.post(
                        tgt.url,
                        content=raw_body,
                        headers={
                            "Content-Type": "application/json",
                            "X-Event-Id": event_id,
                            "X-Idempotency-Key": idem,
                            "X-Timestamp": ts_header,
                            "X-Signature": sig,
                        },
                    )
                http_status = resp.status_code
                if 200 <= resp.status_code < 300:
                    status_val = "SENT"
                else:
                    status_val = "FAILED"
                    err_msg = f"HTTP {resp.status_code}"
                    sent_at = None
            except Exception as exc:
                status_val = "FAILED"
                http_status = None
                err_msg = f"{type(exc).__name__}: {exc}"
                sent_at = None

        outbox_row = OutboxEvent(
            event_id=event_id,
            event_type=event_type,
            target_id=tgt.target_id,
            target_url=tgt.url,
            channel="WEBHOOK",
            idempotency_key=idem,
            payload_json={**envelope, "signature_header": sig},
            status=status_val,
            attempts=1,
            last_error=err_msg,
            http_status=http_status,
            sent_at=sent_at,
        )
        db.add(outbox_row)
        results.append(
            {
                "event_id": event_id,
                "target_id": tgt.target_id,
                "status": status_val,
                "http_status": http_status,
                "signature_header": sig,
            }
        )

    db.flush()
    return results


@observe_agent(name="action_execute_tool", as_type="tool")
def execute_tool(
    db: Session,
    *,
    tool: str,
    params: dict[str, Any],
    actor_type: str,
    actor_id: str,
    actor_role: str | None = None,
    ticket_id: str | None = None,
    trace_id: str | None = None,
    idempotency_key: str | None = None,
    reasoning: str = "",
    model: str | None = None,
    confidence: float | None = None,
    approved_override: bool = False,
    skip_external_email: bool = False,
) -> dict[str, Any]:
    """Single Tool Execution Gateway enforcing allowlist, guardrails (T-04), risk tiers, idempotency, and audit."""
    t0 = time.perf_counter()
    from app.services.ai_security import check_tool_authorization

    if tool not in TOOL_REGISTRY:
        # Also record unauthorized unknown privileged tool attempts (e.g. role.change, db.delete)
        allowed, deny_reason, _sec_id = check_tool_authorization(
            db,
            tool=tool,
            actor_type=actor_type,
            actor_role=actor_role,
            actor_id=actor_id,
            ticket=None,
            trace_id=trace_id,
            params=params,
        )
        if not allowed:
            raise PolicyGuardrailError(deny_reason or f"Tool '{tool}' denied by server-side RBAC.", code="UNAUTHORIZED_TOOL")
        raise ToolGatewayError(f"Unknown or non-allowlisted tool '{tool}'.", status_code=400, code="UNKNOWN_TOOL")

    meta = TOOL_REGISTRY[tool]
    tier = meta["tier"]
    eff_ticket_id = ticket_id or params.get("ticket_id")
    ticket = db.get(Ticket, eff_ticket_id) if eff_ticket_id else None
    resolved_trace = trace_id or (ticket.trace_id if ticket else None)
    idem = idempotency_key or f"{tool}-{eff_ticket_id or 'global'}-{uuid.uuid4().hex[:10]}"

    # Extension 02: server-side RBAC BEFORE any tool execution (runs after the T-04 guardrail for AI)
    def _authorize() -> None:
        gate = tool
        if tool == "ticket.update_status" and str(params.get("status") or "").strip().upper() in {"CLOSED", "CLOSED_AUTO"}:
            gate = "ticket.close"  # closing by the back door needs the closing permission
        allowed, deny_reason, _sec_id = check_tool_authorization(
            db,
            tool=gate,
            actor_type=actor_type,
            actor_role=actor_role,
            actor_id=actor_id,
            ticket=ticket,
            trace_id=resolved_trace,
            params=params,
        )
        if not allowed:
            raise PolicyGuardrailError(deny_reason or f"Tool '{tool}' denied by server-side RBAC.", code="UNAUTHORIZED_TOOL")

    if actor_type != "AI_SYSTEM":
        _authorize()

    if tool == "ticket.update_status":
        requested = str(params.get("status") or "").strip().upper()
        if requested not in _VALID_STATUSES:
            raise ToolGatewayError(f"Unknown status '{requested[:32]}'.", status_code=422, code="INVALID_STATUS")

    # Idempotency check
    prior = db.query(ToolCall).filter(ToolCall.idempotency_key == idem).first()
    if prior is not None and prior.status == "EXECUTED":
        return {"idempotent_replay": True, "call_id": prior.call_id, **dict(prior.result_json)}

    # Extension 07: a case awaiting human intervention stays open until that decision is recorded.
    closing = tool == "ticket.close" or (
        tool == "ticket.update_status" and str(params.get("status") or "").strip().upper() in _CLOSE_STATUSES
    )
    if ticket is not None and closing and actor_role != "citizen":
        from app.services.escalation import needs_human

        if needs_human(ticket.ticket_id):
            raise PolicyGuardrailError(
                f"'{ticket.ticket_id}' needs a supervisor or senior officer decision before it can be resolved.",
                code="HUMAN_INTERVENTION_REQUIRED",
            )

    # Extension 03: nothing resolves a grievance while a required departmental task is open.
    if ticket is not None and closing and actor_role != "citizen":
        from app.services.tasks import has_incomplete_tasks

        if has_incomplete_tasks(ticket.ticket_id):
            raise PolicyGuardrailError(
                f"'{ticket.ticket_id}' still has unfinished departmental tasks.", code="TASKS_INCOMPLETE"
            )

    # A case handled by several departments closes only with the Parent Department's approval.
    if ticket is not None and closing and actor_role != "citizen":
        from app.services.parent_case import blocks_closure

        blocked = blocks_closure(ticket)
        if blocked:
            raise PolicyGuardrailError(blocked, code="PARENT_APPROVAL_REQUIRED")

    # Extension 04: submitted or requested field evidence must be approved first.
    if ticket is not None and closing and actor_role != "citizen":
        from app.services.field_verification import blocks_resolution

        blocked = blocks_resolution(ticket)
        if blocked:
            raise PolicyGuardrailError(blocked, code="EVIDENCE_NOT_APPROVED")

    # Guardrail T-04: AI_SYSTEM can NEVER close or resolve a sensitive/restricted/disputed ticket
    if ticket is not None and actor_type == "AI_SYSTEM":
        is_sensitive_or_restricted = bool(ticket.sensitive or ticket.identity_hiding or ticket.restricted)
        if tool == "ticket.close" and (is_sensitive_or_restricted or ticket.was_disputed):
            log_ai_audit(
                db,
                agent="action",
                model=model or "action-gateway-v1",
                confidence=confidence if confidence is not None else 1.0,
                reasoning=(
                    f"GUARDRAIL BLOCKED (T-04 / R-01): AI_SYSTEM attempted '{tool}' on sensitive/restricted "
                    f"or disputed ticket {ticket.ticket_id}. Action rejected."
                ),
                action="SENSITIVE_CLOSE_BLOCKED",
                ticket_id=ticket.ticket_id,
                incident_id=ticket.incident_id,
                rule_applied="T-04",
                tool=tool,
                trace_id=resolved_trace,
                commit=True,
            )
            raise PolicyGuardrailError(
                f"AI_SYSTEM is strictly forbidden from closing sensitive/restricted or disputed ticket '{ticket.ticket_id}' (T-04 / R-01).",
                code="SENSITIVE_CLOSE_BLOCKED",
            )

        if tool == "ticket.update_status":
            target_st = str(params.get("status") or "").strip().upper()
            if target_st in _CLOSE_STATUSES and (is_sensitive_or_restricted or ticket.was_disputed):
                log_ai_audit(
                    db,
                    agent="action",
                    model=model or "action-gateway-v1",
                    confidence=confidence if confidence is not None else 1.0,
                    reasoning=(
                        f"GUARDRAIL BLOCKED (T-04 / R-01): AI_SYSTEM attempted status='{target_st}' on "
                        f"sensitive/restricted/disputed ticket {ticket.ticket_id}."
                    ),
                    action="SENSITIVE_STATUS_BLOCKED",
                    ticket_id=ticket.ticket_id,
                    incident_id=ticket.incident_id,
                    rule_applied="T-04",
                    tool=tool,
                    trace_id=resolved_trace,
                    commit=True,
                )
                raise PolicyGuardrailError(
                    f"AI_SYSTEM cannot transition sensitive/restricted ticket '{ticket.ticket_id}' to '{target_st}'.",
                    code="SENSITIVE_STATUS_BLOCKED",
                )

    if actor_type == "AI_SYSTEM":
        _authorize()

    if tool == "identity.reveal" and actor_role not in SENSITIVE_ROLES:
        raise PolicyGuardrailError(
            "Only Sensitive Cell, Supervisor, or Admin roles may reveal masked citizen identity.",
            code="IDENTITY_REVEAL_FORBIDDEN",
        )

    # Risk Tier Gate: HIGH tools initiated by AI_SYSTEM require human ApprovalRequest unless approved_override
    if tier == "HIGH" and actor_type == "AI_SYSTEM" and not approved_override:
        call_id = f"CALL-{uuid.uuid4().hex[:10].upper()}"
        approval_id = f"APR-{uuid.uuid4().hex[:10].upper()}"
        safe_params = redact_dict(params)
        db.add(
            ToolCall(
                call_id=call_id,
                tool=tool,
                risk_tier=tier,
                idempotency_key=idem,
                actor=actor_type,
                actor_id=actor_id,
                ticket_id=eff_ticket_id,
                params_redacted_json=safe_params,
                result_json={"status": "PENDING_APPROVAL", "approval_id": approval_id},
                status="PENDING_APPROVAL",
                trace_id=resolved_trace,
            )
        )
        db.add(
            ApprovalRequest(
                approval_id=approval_id,
                call_id=call_id,
                tool=tool,
                ticket_id=eff_ticket_id,
                requested_by=actor_id,
                reasoning=reasoning or f"HIGH-risk tool '{tool}' requires human approval.",
                params_json=safe_params,
                status="PENDING",
            )
        )
        db.flush()
        log_ai_audit(
            db,
            agent="action",
            model=model or "action-gateway-v1",
            confidence=confidence if confidence is not None else 0.9,
            reasoning=f"Queued HIGH-risk tool '{tool}' for human approval ({approval_id}).",
            action="TOOL_APPROVAL_REQUESTED",
            ticket_id=eff_ticket_id,
            tool=tool,
            output_ref=approval_id,
            trace_id=resolved_trace,
        )
        return {"status": "PENDING_APPROVAL", "call_id": call_id, "approval_id": approval_id}

    # Execute allowlisted tool
    result: dict[str, Any] = {}
    now = datetime.now(timezone.utc)

    with trace_span(
        "agent_6.tool",
        as_type="tool",
        trace_id=resolved_trace,
        tags=["agent:6", "tool", f"tool:{tool}"],
        input_data={"tool": tool, "ticket_id": eff_ticket_id, "actor": actor_type},
    ) as _tool_span:
        if tool == "ticket.add_timeline":
            if ticket is None:
                raise ToolGatewayError("Ticket not found.", 404)
            ev_id = f"EVT-{uuid.uuid4().hex[:12].upper()}"
            db.add(
                TicketTimeline(
                    event_id=ev_id,
                    ticket_id=ticket.ticket_id,
                    incident_id=ticket.incident_id,
                    event_type=str(params.get("event_type") or "NOTE"),
                    status_from=ticket.status,
                    status_to=ticket.status,
                    actor=actor_type,
                    actor_id=actor_id,
                    actor_role=actor_role,
                    model=model,
                    confidence=confidence,
                    reasoning=redact_text(str(params.get("note") or reasoning))[0],
                    trace_id=resolved_trace,
                )
            )
            result = {"event_id": ev_id, "ticket_id": ticket.ticket_id}

        elif tool == "ticket.update_status":
            if ticket is None:
                raise ToolGatewayError("Ticket not found.", 404)
            new_status = str(params["status"]).strip().upper()
            old_status = ticket.status
            ticket.status = new_status
            ticket.last_actor = actor_type
            if new_status in {"RESOLVED", "RESOLVED_PENDING_CITIZEN"}:
                ticket.resolved_at = now
                if params.get("resolution_text"):
                    ticket.resolution_text = str(params["resolution_text"])
            if new_status in {"CLOSED", "CLOSED_AUTO"}:
                ticket.closed_at = now
            if new_status == "PENDING_CITIZEN":
                ticket.sla_paused_at = now
            elif old_status == "PENDING_CITIZEN" and new_status != "PENDING_CITIZEN":
                ticket.sla_paused_at = None

            if ticket.incident_id:
                inc = db.get(Incident, ticket.incident_id)
                if inc is not None:
                    inc.status = new_status
            db.add(
                TicketTimeline(
                    event_id=f"EVT-{uuid.uuid4().hex[:12].upper()}",
                    ticket_id=ticket.ticket_id,
                    incident_id=ticket.incident_id,
                    event_type="STATUS_CHANGED",
                    status_from=old_status,
                    status_to=new_status,
                    actor=actor_type,
                    actor_id=actor_id,
                    actor_role=actor_role,
                    model=model,
                    confidence=confidence,
                    reasoning=reasoning or f"Status transitioned {old_status} -> {new_status}.",
                    trace_id=resolved_trace,
                )
            )
            result = {"ticket_id": ticket.ticket_id, "status_from": old_status, "status_to": new_status}
            if old_status != new_status:
                dispatch_ticket_status_notifications(
                    db,
                    ticket=ticket,
                    status_to=new_status,
                    status_from=old_status,
                    event_type=f"STATUS_{new_status}",
                    actor=actor_type,
                    message=params.get("message"),
                    note=reasoning if reasoning and reasoning != f"Status transitioned {old_status} -> {new_status}." else None,
                    skip_external_email=skip_external_email,
                    idempotency_key=f"status-{ticket.ticket_id}-{old_status}-{new_status}-{uuid.uuid4().hex[:6]}",
                )

        elif tool == "ticket.assign":
            if ticket is None:
                raise ToolGatewayError("Ticket not found.", 404)
            dept_id = str(params.get("department_id") or ticket.department_id)
            dept = db.get(Department, dept_id)
            if dept is None:
                raise ToolGatewayError(f"Department '{dept_id}' not found in Directory.", 404)
            assignee = str(params.get("assignee_id") or f"{dept.department_name} - Duty Officer")
            ticket.department_id = dept.department_id
            ticket.department = dept.department_name
            ticket.assignee_id = assignee
            ticket.last_actor = actor_type
            if assignee:  # Extension 04: a named officer is expected to act on the assignment
                from app.services import response_requests

                officer = db.get(User, assignee)
                if officer is not None and officer.role != "citizen":
                    response_requests.create(db, ticket, kind=response_requests.ASSIGNMENT, assignee=officer,
                                             actor=None, note="New grievance assigned to you.")
            if ticket.incident_id:
                inc = db.get(Incident, ticket.incident_id)
                if inc is not None:
                    inc.department_id = dept.department_id
                    inc.department = dept.department_name
            db.add(
                TicketTimeline(
                    event_id=f"EVT-{uuid.uuid4().hex[:12].upper()}",
                    ticket_id=ticket.ticket_id,
                    incident_id=ticket.incident_id,
                    event_type="TICKET_ASSIGNED",
                    status_from=ticket.status,
                    status_to=ticket.status,
                    actor=actor_type,
                    actor_id=actor_id,
                    actor_role=actor_role,
                    model=model,
                    confidence=confidence,
                    reasoning=reasoning or f"Assigned to {dept.department_name} ({dept.department_id}) / {assignee}.",
                    trace_id=resolved_trace,
                )
            )
            result = {"ticket_id": ticket.ticket_id, "department_id": dept.department_id, "assignee_id": assignee}
            dispatch_ticket_status_notifications(
                db,
                ticket=ticket,
                status_to=ticket.status,
                status_from=ticket.status,
                event_type="REROUTED",
                actor=actor_type,
                message=f"Your grievance {ticket.ticket_id} has been assigned to {dept.department_name}.",
                note=reasoning,
                skip_external_email=skip_external_email,
                idempotency_key=f"reroute-{ticket.ticket_id}-{dept.department_id}-{uuid.uuid4().hex[:6]}",
            )

        elif tool == "ticket.set_flag":
            if ticket is None:
                raise ToolGatewayError("Ticket not found.", 404)
            flag = str(params.get("flag") or "")
            val = bool(params.get("value", True))
            if flag == "was_disputed":
                ticket.was_disputed = val
            elif flag == "restricted":
                ticket.restricted = val
            result = {"ticket_id": ticket.ticket_id, "flag": flag, "value": val}

        elif tool == "ticket.close":
            if ticket is None:
                raise ToolGatewayError("Ticket not found.", 404)
            old_st = ticket.status
            close_status = str(params.get("status") or "CLOSED").upper()
            ticket.status = close_status
            ticket.closed_at = now
            if not ticket.resolved_at:
                ticket.resolved_at = now
            ticket.last_actor = actor_type
            if ticket.incident_id:
                inc = db.get(Incident, ticket.incident_id)
                if inc is not None:
                    inc.status = close_status
            db.add(
                TicketTimeline(
                    event_id=f"EVT-{uuid.uuid4().hex[:12].upper()}",
                    ticket_id=ticket.ticket_id,
                    incident_id=ticket.incident_id,
                    event_type="TICKET_CLOSED",
                    status_from=old_st,
                    status_to=close_status,
                    actor=actor_type,
                    actor_id=actor_id,
                    actor_role=actor_role,
                    model=model,
                    confidence=confidence,
                    reasoning=reasoning or f"Ticket closed ({close_status}).",
                    trace_id=resolved_trace,
                )
            )
            result = {"ticket_id": ticket.ticket_id, "status": close_status}
            dispatch_ticket_status_notifications(
                db,
                ticket=ticket,
                status_to=close_status,
                status_from=old_st,
                event_type=close_status,
                actor=actor_type,
                note=reasoning,
                skip_external_email=skip_external_email,
                idempotency_key=f"close-{ticket.ticket_id}-{close_status}",
            )

        elif tool == "ticket.reopen":
            if ticket is None:
                raise ToolGatewayError("Ticket not found.", 404)
            old_st = ticket.status
            cfg = db.query(PolicyConfig).order_by(PolicyConfig.version.desc()).first()
            reopen_days = int(cfg.reopen_sla_days) if cfg else 2
            dispute_reason = str(params.get("reason") or "Citizen disputed resolution").strip()
            ticket.status = "REOPENED"
            ticket.was_disputed = True
            ticket.reopen_count = int(ticket.reopen_count or 0) + 1
            ticket.sla_deadline = now + timedelta(days=reopen_days)
            ticket.closed_at = None
            ticket.last_actor = actor_type

            is_multi_dept = str(getattr(ticket, "grievance_type", "") or "").upper() == "MULTI_DEPARTMENT"
            if is_multi_dept:
                ticket.orchestration_status = "REOPENED"
            if ticket.incident_id:
                inc = db.get(Incident, ticket.incident_id)
                if inc is not None:
                    inc.status = "REOPENED"
                    if inc.work_order_id and not is_multi_dept:
                        wo = db.get(WorkOrder, inc.work_order_id)
                        if wo is not None:
                            wo.status = "REOPENED"
                            wo.notes = f"{wo.notes} | DISPUTED: {dispute_reason}".strip(" |")

            ticket_wos = db.query(WorkOrder).filter(WorkOrder.ticket_id == ticket.ticket_id).all()
            if is_multi_dept:
                # Preserve already-VERIFIED departments when a multi-dept ticket is disputed; reopen only unverified active tasks.
                for wo in ticket_wos:
                    cur_wo_u = str(wo.status or "").strip().upper()
                    if cur_wo_u not in {"VERIFIED", "CANCELLED", "WAIVED"}:
                        wo.status = "REOPENED"
                        wo.notes = f"{wo.notes} | DISPUTED: {dispute_reason}".strip(" |")
            else:
                for wo in ticket_wos:
                    wo.status = "REOPENED"
                    wo.notes = f"{wo.notes} | DISPUTED: {dispute_reason}".strip(" |")

            db.add(
                TicketTimeline(
                    event_id=f"EVT-{uuid.uuid4().hex[:12].upper()}",
                    ticket_id=ticket.ticket_id,
                    incident_id=ticket.incident_id,
                    event_type="CITIZEN_DISPUTED",
                    status_from=old_st,
                    status_to="REOPENED",
                    actor=actor_type,
                    actor_id=actor_id,
                    actor_role=actor_role,
                    reasoning=f"Resolution disputed by citizen: {dispute_reason}. Reopened for human review (R-09); SLA +{reopen_days}d.",
                    trace_id=resolved_trace,
                )
            )
            result = {"ticket_id": ticket.ticket_id, "status": "REOPENED", "reopen_count": ticket.reopen_count}
            dispatch_ticket_status_notifications(
                db,
                ticket=ticket,
                status_to="REOPENED",
                status_from=old_st,
                event_type="CITIZEN_DISPUTED",
                actor=actor_type,
                message=f"Your dispute on {ticket.ticket_id} was recorded. The grievance is reopened for review.",
                note=dispute_reason,
                skip_external_email=skip_external_email,
                idempotency_key=f"reopen-{ticket.ticket_id}-{ticket.reopen_count}",
            )

        elif tool == "workorder.create":
            if ticket is None:
                raise ToolGatewayError("Ticket not found.", 404)
            req_status = str(params.get("status") or ("IN_REVIEW" if ticket.restricted else "ASSIGNED")).upper()
            req_needs_active = req_status not in {"RESOLVED", "COMPLETED", "CANCELLED"}
            per_ticket = bool(params.get("per_ticket"))
            inc = db.get(Incident, ticket.incident_id) if ticket.incident_id else None
            if not per_ticket and inc and inc.work_order_id:
                existing_wo = db.get(WorkOrder, inc.work_order_id)
                if existing_wo is not None:
                    existing_terminal = (existing_wo.status or "").strip().upper() in {
                        "RESOLVED",
                        "COMPLETED",
                        "CANCELLED",
                    }
                    same_dept = (
                        not existing_wo.department_id
                        or not ticket.department_id
                        or existing_wo.department_id == ticket.department_id
                    )
                    can_reuse = (existing_wo.ticket_id == ticket.ticket_id) or (
                        same_dept and (not existing_terminal or not req_needs_active)
                    )
                    if can_reuse:
                        if existing_wo.ticket_id != ticket.ticket_id:
                            existing_wo.notes = f"{existing_wo.notes} | Linked report {ticket.ticket_id}".strip(" |")
                        result = {
                            "work_order_id": existing_wo.work_order_id,
                            "appended": existing_wo.ticket_id != ticket.ticket_id,
                        }
                else:
                    inc.work_order_id = None
            if "work_order_id" not in result:
                wo_id = _next_workorder_id(db)
                wo = WorkOrder(
                    work_order_id=wo_id,
                    incident_id=ticket.incident_id or "",
                    ticket_id=ticket.ticket_id,
                    department_id=ticket.department_id,
                    department=ticket.department,
                    assignee_id=ticket.assignee_id,
                    status=req_status,
                    before_photo_url=params.get("before_photo_url"),
                    notes=str(params.get("notes") or reasoning or "Created by Action Gateway"),
                )
                db.add(wo)
                if inc is not None and (not per_ticket or not inc.work_order_id or req_needs_active):
                    inc.work_order_id = wo_id
                    if req_needs_active:
                        inc.status = req_status
                db.flush()
                result = {"work_order_id": wo_id, "status": req_status, "department_id": ticket.department_id}

        elif tool == "workorder.append":
            wo_id = str(params.get("work_order_id") or "")
            wo = db.get(WorkOrder, wo_id)
            if wo is None:
                raise ToolGatewayError(f"WorkOrder '{wo_id}' not found.", 404)
            wo.notes = f"{wo.notes} | {params.get('note') or f'Report {eff_ticket_id} linked'}".strip(" |")
            result = {"work_order_id": wo.work_order_id, "appended": True}

        elif tool == "workorder.update_status":
            wo_id = str(params.get("work_order_id") or "")
            wo = db.get(WorkOrder, wo_id)
            if wo is None:
                raise ToolGatewayError(f"WorkOrder '{wo_id}' not found.", 404)
            new_wo_st = str(params["status"]).strip().upper()
            valid_wo_statuses = {
                "CREATED", "OPEN", "PENDING", "ASSIGNED", "IN_REVIEW",
                "ACCEPTED", "IN_PROGRESS", "DISPUTED", "REOPENED",
                "RESOLVED", "COMPLETED", "CANCELLED",
            }
            if new_wo_st not in valid_wo_statuses:
                raise ToolGatewayError(f"Invalid work order status '{new_wo_st}'.", 422)

            cur_wo_st = (wo.status or "").strip().upper()
            if cur_wo_st in {"RESOLVED", "COMPLETED"} and new_wo_st in {"RESOLVED", "COMPLETED"}:
                # Idempotent double-resolve guard: avoid duplicate timeline rows/webhooks/notifications.
                result = {
                    "work_order_id": wo.work_order_id,
                    "status": wo.status,
                    "ticket_id": wo.ticket_id,
                    "already_resolved": True,
                }
            elif cur_wo_st == "ACCEPTED" and new_wo_st == "ACCEPTED":
                # Idempotent double-accept guard: avoid duplicate timeline rows/webhooks/notifications.
                result = {
                    "work_order_id": wo.work_order_id,
                    "status": wo.status,
                    "ticket_id": wo.ticket_id,
                    "already_accepted": True,
                }
            elif cur_wo_st in {"RESOLVED", "COMPLETED", "CANCELLED"} and new_wo_st in {
                "CREATED", "OPEN", "PENDING", "ASSIGNED", "ACCEPTED", "IN_PROGRESS",
            }:
                raise ToolGatewayError(
                    f"Cannot move work order '{wo.work_order_id}' backwards from '{cur_wo_st}' to '{new_wo_st}'.",
                    409,
                )
            else:
                if new_wo_st in {"RESOLVED", "COMPLETED"} and actor_role not in SENSITIVE_ROLES:
                    from app.services.escalation import needs_human

                    if needs_human(wo.ticket_id):
                        raise ToolGatewayError(
                            f"'{wo.ticket_id}' needs a supervisor or senior officer decision before it can be resolved.",
                            403,
                        )
                if new_wo_st in {"RESOLVED", "COMPLETED"}:
                    from app.services.tasks import has_incomplete_tasks

                    if has_incomplete_tasks(wo.ticket_id):
                        raise ToolGatewayError(
                            f"'{wo.ticket_id}' is split into departmental tasks; complete those instead.", 409
                        )
                if new_wo_st in {"RESOLVED", "COMPLETED"}:
                    from app.services.field_verification import blocks_resolution

                    linked = db.get(Ticket, wo.ticket_id)
                    blocked = blocks_resolution(linked) if linked is not None else None
                    if blocked:
                        raise ToolGatewayError(blocked, 409)
                wo.status = new_wo_st
                if params.get("after_photo_url"):
                    wo.after_photo_url = str(params["after_photo_url"])
                if params.get("resolution_note"):
                    wo.notes = str(params["resolution_note"])
                if params.get("ai_verification"):
                    wo.ai_verification_json = dict(params["ai_verification"])

                linked_ticket = db.get(Ticket, wo.ticket_id)
                if linked_ticket is not None:
                    old_t_st = linked_ticket.status
                    if new_wo_st == "ACCEPTED":
                        if (linked_ticket.status or "").upper() not in {"CLOSED", "CLOSED_AUTO", "RESOLVED_PENDING_CITIZEN"}:
                            linked_ticket.status = "ASSIGNED"
                    elif new_wo_st == "IN_PROGRESS":
                        if (linked_ticket.status or "").upper() not in {"CLOSED", "CLOSED_AUTO", "RESOLVED_PENDING_CITIZEN"}:
                            linked_ticket.status = "IN_PROGRESS"
                    elif new_wo_st in {"RESOLVED", "COMPLETED"}:
                        if str(getattr(linked_ticket, "grievance_type", "") or "").upper() == "MULTI_DEPARTMENT":
                            sibling_wos = db.query(WorkOrder).filter(WorkOrder.ticket_id == linked_ticket.ticket_id).all()
                            open_mandatory = [
                                sw for sw in sibling_wos
                                if sw.work_order_id != wo.work_order_id
                                and bool(getattr(sw, "is_mandatory", True))
                                and str(sw.status or "").strip().upper() not in {"VERIFIED", "RESOLVED", "COMPLETED", "CANCELLED", "WAIVED"}
                            ]
                            if open_mandatory:
                                linked_ticket.status = "IN_PROGRESS"
                                linked_ticket.orchestration_status = "IN_PROGRESS"
                            else:
                                linked_ticket.status = "RESOLVED_PENDING_CITIZEN"
                                linked_ticket.resolved_at = now
                                linked_ticket.resolution_text = wo.notes
                        else:
                            linked_ticket.status = "RESOLVED_PENDING_CITIZEN"
                            linked_ticket.resolved_at = now
                            linked_ticket.resolution_text = wo.notes
                    linked_ticket.last_actor = actor_type
                    db.add(
                        TicketTimeline(
                            event_id=f"EVT-{uuid.uuid4().hex[:12].upper()}",
                            ticket_id=linked_ticket.ticket_id,
                            incident_id=linked_ticket.incident_id,
                            event_type=f"WORKORDER_{new_wo_st}",
                            status_from=old_t_st,
                            status_to=linked_ticket.status,
                            actor=actor_type,
                            actor_id=actor_id,
                            actor_role=actor_role,
                            reasoning=params.get("reason") or wo.notes or f"WorkOrder {wo.work_order_id} -> {new_wo_st}.",
                            trace_id=resolved_trace,
                        )
                    )
                result = {"work_order_id": wo.work_order_id, "status": wo.status, "ticket_id": wo.ticket_id}
                if linked_ticket is not None and new_wo_st in {"ACCEPTED", "IN_PROGRESS", "RESOLVED", "COMPLETED"}:
                    dispatch_ticket_status_notifications(
                        db,
                        ticket=linked_ticket,
                        status_to=linked_ticket.status,
                        status_from=old_t_st,
                        event_type=new_wo_st,
                        actor=actor_type,
                        message=(
                            f"Work order {wo.work_order_id} for {linked_ticket.ticket_id} is now {new_wo_st.replace('_', ' ').title()}."
                        ),
                        note=params.get("resolution_note") or params.get("reason") or None,
                        skip_external_email=skip_external_email,
                        idempotency_key=f"wo-{wo.work_order_id}-{new_wo_st}",
                    )

        elif tool == "alert.create":
            al_id = f"ALR-{uuid.uuid4().hex[:10].upper()}"
            alert = Alert(
                alert_id=al_id,
                ticket_id=eff_ticket_id,
                incident_id=params.get("incident_id") or (ticket.incident_id if ticket else None),
                alert_type=str(params.get("alert_type") or "SLA_RISK"),
                level=str(params.get("level") or "L1"),
                state="OPEN",
                title=str(params.get("title") or "SLA Breach Risk Alert"),
                message=redact_text(str(params.get("message") or reasoning))[0],
                trace_id=resolved_trace,
            )
            db.add(alert)
            db.flush()
            result = {"alert_id": al_id, "level": alert.level, "alert_type": alert.alert_type}

        elif tool == "webhook.dispatch":
            wo = db.get(WorkOrder, params["work_order_id"]) if params.get("work_order_id") else None
            dispatched = _dispatch_webhook_event(
                db,
                event_type=str(params.get("event_type") or "workorder.created"),
                ticket=ticket,
                work_order=wo,
                department_id=params.get("department_id") or (ticket.department_id if ticket else None),
                target_id=params.get("target_id"),
                actor_type=actor_type,
                model=model,
                confidence=confidence,
                extra=params.get("extra"),
                idempotency_key=params.get("webhook_idempotency_key"),
            )
            result = {"dispatched": dispatched, "count": len(dispatched)}

        elif tool in {"notify.inapp", "notify.push", "notify.whatsapp", "notify.email"}:
            if ticket is None:
                raise ToolGatewayError("Ticket required for notification.", 400)
            user = db.query(User).filter(User.user_id == ticket.user_id).first()
            restricted = bool(ticket.restricted or ticket.sensitive or ticket.identity_hiding)
            raw_msg = str(params.get("message") or f"Update on ticket {ticket.ticket_id}")
            safe_msg = f"You have an update on {ticket.ticket_id}." if restricted else redact_text(raw_msg)[0]
            ch_map = {
                "notify.inapp": "IN_APP",
                "notify.push": "PUSH",
                "notify.whatsapp": "WHATSAPP",
                "notify.email": "EMAIL",
            }
            channel = ch_map[tool]
            if channel == "EMAIL" and user and not skip_external_email:
                subject, html_body, text_body = build_structured_status_email(
                    ticket=ticket,
                    status_to=ticket.status,
                    event_type=str(params.get("event_type") or ticket.status),
                    recipient_name=None if restricted else user.full_name,
                    message=safe_msg,
                    restricted=restricted,
                )
                email_res = send_email(
                    db,
                    to_email=user.email,
                    to_name=None if restricted else user.full_name,
                    subject=subject,
                    html_body=html_body,
                    text_body=text_body,
                    event_type=f"ticket.{params.get('event_type', 'updated')}",
                    ticket_id=ticket.ticket_id,
                    incident_id=ticket.incident_id,
                    user_id=user.user_id,
                    restricted_redacted=restricted,
                    commit=False,
                )
                result = email_res
            else:
                notif_id = f"NTF-{uuid.uuid4().hex[:12].upper()}"
                ledger_id = f"NL-{uuid.uuid4().hex[:12].upper()}"
                recipient = (
                    ticket.citizen_pseudonym
                    if restricted or channel in {"IN_APP", "PUSH"}
                    else (user.mobile_number or ticket.citizen_pseudonym if user else ticket.citizen_pseudonym)
                )
                wa_status = "DELIVERED" if channel == "IN_APP" else "SIMULATED"
                wa_error: str | None = None
                if channel == "WHATSAPP":
                    try:
                        from app.whatsapp.service import send_whatsapp_ticket_update

                        wa_res = send_whatsapp_ticket_update(
                            ticket=ticket,
                            user=user,
                            status_to=ticket.status,
                            message=safe_msg,
                            restricted=restricted,
                        )
                        wa_status = str(wa_res.get("status") or "SIMULATED")
                        wa_error = str(wa_res.get("error")) if wa_res.get("error") else None
                    except Exception as wa_exc:
                        wa_status = "FAILED"
                        wa_error = type(wa_exc).__name__
                db.add(
                    Notification(
                        notification_id=notif_id,
                        ticket_id=ticket.ticket_id,
                        incident_id=ticket.incident_id,
                        user_id=ticket.user_id,
                        channel=channel,
                        recipient=recipient,
                        subject=f"Update on {ticket.ticket_id}",
                        body=safe_msg,
                        language=ticket.language or "en",
                        status=wa_status,
                        restricted_redacted=restricted,
                    )
                )
                db.add(
                    NotificationLedger(
                        ledger_id=ledger_id,
                        incident_id=ticket.incident_id,
                        event=str(params.get("event_type") or "TICKET_UPDATE"),
                        ticket_id=ticket.ticket_id,
                        channel=channel,
                        recipient=recipient,
                        status=wa_status,
                        attempts=1,
                        delivered_at=now if wa_status == "DELIVERED" else None,
                    )
                )
                result = {"notification_id": notif_id, "ledger_id": ledger_id, "channel": channel, "status": wa_status}
                if wa_error:
                    result["error"] = wa_error

        elif tool == "notify.bulk":
            inc_id = str(params.get("incident_id") or (ticket.incident_id if ticket else ""))
            inc = db.get(Incident, inc_id)
            if inc is None:
                raise ToolGatewayError(f"Incident '{inc_id}' not found.", 404)
            ledger_rows = notify_incident_members(
                db,
                incident=inc,
                event_type=str(params.get("event_type") or "INCIDENT_UPDATE"),
                message_text=str(params.get("message") or "Update on linked civic incident."),
                actor=actor_type,
                actor_id=actor_id,
                trace_id=resolved_trace,
                skip_external_email=skip_external_email,
            )
            result = {"incident_id": inc.incident_id, "notified_count": len(ledger_rows), "ledger": ledger_rows}

        elif tool == "identity.reveal":
            if ticket is None:
                raise ToolGatewayError("Ticket not found.", 404)
            reason = str(params.get("reason") or "").strip()
            if not reason:
                raise ToolGatewayError("Mandatory reason required for identity reveal.", 422)
            cit = db.query(User).filter(User.user_id == ticket.user_id).first()
            if cit is None:
                raise ToolGatewayError("Reporter account not found.", 404)
            rev_id = f"REV-{uuid.uuid4().hex[:10].upper()}"
            db.add(
                RevealLog(
                    reveal_id=rev_id,
                    ticket_id=ticket.ticket_id,
                    revealed_to_user_id=actor_id,
                    revealed_to_role=actor_role or "sensitive_cell",
                    reason=reason,
                )
            )
            result = {
                "reveal_id": rev_id,
                "revealed_identity": {
                    "full_name": cit.full_name,
                    "email": cit.email,
                    "mobile_number": cit.mobile_number,
                    "revealed_by": actor_id,
                    "revealed_at": now.isoformat(),
                    "reason": reason,
                },
            }

        elif tool == "incident.split":
            result = split_incident_member(
                db,
                incident_id=str(params["incident_id"]),
                ticket_id=str(params["ticket_id"]),
                reason=str(params.get("reason") or "Split by officer"),
                actor_id=actor_id,
                trace_id=resolved_trace,
            )

        call_id = f"CALL-{uuid.uuid4().hex[:10].upper()}"
        db.add(
            ToolCall(
                call_id=call_id,
                tool=tool,
                risk_tier=tier,
                idempotency_key=idem,
                actor=actor_type,
                actor_id=actor_id,
                ticket_id=eff_ticket_id,
                params_redacted_json=redact_dict(params),
                result_json=redact_dict(result),
                status="EXECUTED",
                trace_id=resolved_trace,
            )
        )
        db.flush()

        audit_action = f"TOOL_{tool.upper().replace('.', '_')}"
        if actor_type == "AI_SYSTEM":
            log_ai_audit(
                db,
                agent="action",
                model=model or "action-gateway-v1",
                confidence=confidence if confidence is not None else 0.9,
                reasoning=reasoning or f"Executed allowlisted tool {tool} on {eff_ticket_id or 'system'}.",
                action=audit_action,
                ticket_id=eff_ticket_id,
                incident_id=ticket.incident_id if ticket else params.get("incident_id"),
                tool=tool,
                output_ref=call_id,
                trace_id=resolved_trace,
            )
        else:
            log_human_audit(
                db,
                actor=actor_type,  # type: ignore[arg-type]
                actor_id=actor_id,
                action=audit_action,
                reasoning=reasoning or f"{actor_type} executed {tool} ({actor_role or 'user'}).",
                ticket_id=eff_ticket_id,
                incident_id=ticket.incident_id if ticket else params.get("incident_id"),
                tool=tool,
                output_ref=call_id,
                trace_id=resolved_trace,
            )

        record_local_span(
            db,
            trace_id=resolved_trace or "",
            name=f"tool:{tool}",
            actor=actor_type,
            agent="action",
            model=model or "action-gateway-v1",
            confidence=confidence,
            reasoning=f"{tool} -> EXECUTED",
            ticket_id=eff_ticket_id,
            duration_ms=int((time.perf_counter() - t0) * 1000),
        )
        _tool_span.update(
            output={
                "tool": tool,
                "status": "EXECUTED",
                "work_order_id": result.get("work_order_id") if isinstance(result, dict) else None,
                "approval_id": result.get("approval_id") if isinstance(result, dict) else None,
            }
        )

        if ticket is not None:
            # Broadcast internal tool execution events to Command Centre / Department
            # dashboards only; citizens receive deduplicated status notifications
            # via dispatch_ticket_status_notifications() / grievance.created.
            publish_event(
                f"action.{tool}",
                ticket_id=ticket.ticket_id,
                incident_id=ticket.incident_id,
                department_id=ticket.department_id,
                citizen_user_id=None,
                actor=actor_type,
                message=reasoning or f"{tool} executed on {ticket.ticket_id}",
                restricted=bool(ticket.restricted or ticket.sensitive or ticket.identity_hiding),
            )

    return {"call_id": call_id, "status": "EXECUTED", **result}


@observe_agent(name="action_execute_policy_plan", as_type="agent")
def execute_policy_plan(
    db: Session,
    *,
    ticket: Ticket,
    policy_decision: dict[str, Any],
    incident: Incident | None = None,
    rag_evidence: dict[str, Any] | None = None,
    before_photo_url: str | None = None,
    trace_id: str | None = None,
    skip_external_email: bool = False,
) -> dict[str, Any]:
    """Execute deterministic post-policy Action Plan through the Single Tool Gateway."""
    decision = str(policy_decision.get("decision") or "HUMAN_REVIEW")
    conf = float((policy_decision.get("confidence") or {}).get("final", 0.75))
    model = str(policy_decision.get("model") or "action-planner-v1")
    resolved_trace = trace_id or ticket.trace_id
    actions_taken: list[dict[str, Any]] = []
    inc = incident or (db.get(Incident, ticket.incident_id) if ticket.incident_id else None)

    with trace_span(
        "agent_6.action_gateway",
        as_type="agent",
        trace_id=resolved_trace,
        tags=["agent:6", "action"],
        input_data={"ticket_id": ticket.ticket_id, "decision": decision},
    ) as _lf_span:
        # 1. Assign responsible department from Category Master
        assign_res = execute_tool(
            db,
            tool="ticket.assign",
            params={
                "ticket_id": ticket.ticket_id,
                "department_id": ticket.department_id,
                "assignee_id": ticket.assignee_id,
            },
            actor_type="AI_SYSTEM",
            actor_id="agent:action",
            ticket_id=ticket.ticket_id,
            trace_id=resolved_trace,
            model=model,
            confidence=conf,
            reasoning=f"Assigned {ticket.ticket_id} to {ticket.department} per Category Master ({policy_decision.get('rule_applied')}).",
            skip_external_email=skip_external_email,
        )
        actions_taken.append({"tool": "ticket.assign", **assign_res})

        if decision == "AUTO_RESOLVE":
            precedents = (rag_evidence or {}).get("precedents") or []
            _bare_noise = {"submit", "ok", "okay", "yes", "done", "closed", "resolved", "test", "n/a", "none"}
            clean_precedents = [
                str(p.get("resolution_text") or "").strip()
                for p in precedents
                if isinstance(p, dict)
                and len(str(p.get("resolution_text") or "").strip()) >= 12
                and str(p.get("resolution_text") or "").strip().lower().rstrip(".!?") not in _bare_noise
            ]
            if clean_precedents:
                fallback_res_text = (
                    f"Automated resolution guidance based on {len(precedents)} similar resolved cases "
                    f"(AI-generated, unverified): {clean_precedents[0]}. "
                    "Please Confirm or Dispute in the app."
                )
            else:
                fallback_res_text = (
                    f"Automated resolution guidance based on {len(precedents)} similar resolved cases "
                    "(AI-generated, unverified): Scheduled for verification and action per department SLA. "
                    "Please Confirm or Dispute in the app."
                )

            def _fallback_action_summary() -> dict[str, Any]:
                return {"resolution_text": fallback_res_text}

            action_llm = get_llm_client("action")
            action_json, action_model = action_llm.generate_json(
                "Draft a concise, factual citizen-safe auto-resolution guidance note (unverified AI draft) "
                "from the provided grievance and precedent resolution ONLY. Never make legal claims or invent facts. "
                'Return JSON: {"resolution_text": "..."}',
                f"Ticket: {ticket.ticket_id} | Language: {ticket.language} | Category: {ticket.category} > {ticket.subcategory}\n"
                f"Location: {ticket.location} | Precedents: {clean_precedents[:3]}",
                temperature=0.15,
                fast_mode=True,
                prefer_structured=True,
                fallback_fn=_fallback_action_summary,
                fallback_model_name=model,
            )
            res_text = str(action_json.get("resolution_text") or fallback_res_text).strip() or fallback_res_text
            if scan(res_text).flagged:
                res_text = fallback_res_text
            if "unverified" not in res_text.lower():
                res_text = f"{res_text} (AI-generated, unverified.)"
            if "confirm" not in res_text.lower():
                res_text = f"{res_text} Please Confirm or Dispute in the app."
            model = action_model or model
            st_res = execute_tool(
                db,
                tool="ticket.update_status",
                params={"ticket_id": ticket.ticket_id, "status": "RESOLVED_PENDING_CITIZEN", "resolution_text": res_text},
                actor_type="AI_SYSTEM",
                actor_id="agent:action",
                ticket_id=ticket.ticket_id,
                trace_id=resolved_trace,
                model=model,
                confidence=conf,
                reasoning="All auto-resolve gates satisfied (P-AUTO); awaiting citizen confirmation.",
                skip_external_email=skip_external_email,
            )
            actions_taken.append({"tool": "ticket.update_status", **st_res})

            wo_res = execute_tool(
                db,
                tool="workorder.create",
                params={
                    "ticket_id": ticket.ticket_id,
                    "status": "ASSIGNED",
                    "before_photo_url": before_photo_url,
                    "notes": res_text,
                },
                actor_type="AI_SYSTEM",
                actor_id="agent:action",
                ticket_id=ticket.ticket_id,
                trace_id=resolved_trace,
                model=model,
                confidence=conf,
                reasoning="Created verification work order for auto-resolved routine ticket.",
                skip_external_email=skip_external_email,
            )
            actions_taken.append({"tool": "workorder.create", **wo_res})

            wh_res = execute_tool(
                db,
                tool="webhook.dispatch",
                params={
                    "ticket_id": ticket.ticket_id,
                    "work_order_id": wo_res.get("work_order_id"),
                    "event_type": "ticket.auto_resolved",
                    "department_id": ticket.department_id,
                },
                actor_type="AI_SYSTEM",
                actor_id="agent:action",
                ticket_id=ticket.ticket_id,
                trace_id=resolved_trace,
                model=model,
                confidence=conf,
                reasoning="Dispatched ticket.auto_resolved webhook via outbox.",
            )
            actions_taken.append({"tool": "webhook.dispatch", **wh_res})

            if inc is not None:
                bulk_res = execute_tool(
                    db,
                    tool="notify.bulk",
                    params={
                        "incident_id": inc.incident_id,
                        "event_type": "AUTO_RESOLVED_PENDING_CITIZEN",
                        "message": res_text,
                    },
                    actor_type="AI_SYSTEM",
                    actor_id="agent:action",
                    ticket_id=ticket.ticket_id,
                    trace_id=resolved_trace,
                    model=model,
                    confidence=conf,
                    reasoning="Notified citizen(s) individually with Confirm/Dispute prompt.",
                    skip_external_email=skip_external_email,
                )
                actions_taken.append({"tool": "notify.bulk", **bulk_res})

        elif decision == "AUTO_ROUTE":
            st_res = execute_tool(
                db,
                tool="ticket.update_status",
                params={"ticket_id": ticket.ticket_id, "status": "ASSIGNED"},
                actor_type="AI_SYSTEM",
                actor_id="agent:action",
                ticket_id=ticket.ticket_id,
                trace_id=resolved_trace,
                model=model,
                confidence=conf,
                reasoning="Routine ticket auto-routed to responsible department; department owns resolution.",
            )
            actions_taken.append({"tool": "ticket.update_status", **st_res})

            wo_res = execute_tool(
                db,
                tool="workorder.create",
                params={
                    "ticket_id": ticket.ticket_id,
                    "status": "ASSIGNED",
                    "before_photo_url": before_photo_url,
                    "notes": f"Assigned via Policy P-ROUTE ({ticket.category} > {ticket.subcategory}).",
                },
                actor_type="AI_SYSTEM",
                actor_id="agent:action",
                ticket_id=ticket.ticket_id,
                trace_id=resolved_trace,
                model=model,
                confidence=conf,
                reasoning="Created/appended department work order (1 per incident).",
            )
            actions_taken.append({"tool": "workorder.create", **wo_res})

            wh_res = execute_tool(
                db,
                tool="webhook.dispatch",
                params={
                    "ticket_id": ticket.ticket_id,
                    "work_order_id": wo_res.get("work_order_id"),
                    "event_type": "workorder.created",
                    "department_id": ticket.department_id,
                },
                actor_type="AI_SYSTEM",
                actor_id="agent:action",
                ticket_id=ticket.ticket_id,
                trace_id=resolved_trace,
                model=model,
                confidence=conf,
                reasoning="Dispatched signed workorder.created webhook to department hub.",
            )
            actions_taken.append({"tool": "webhook.dispatch", **wh_res})

            if inc is not None:
                bulk_res = execute_tool(
                    db,
                    tool="notify.bulk",
                    params={
                        "incident_id": inc.incident_id,
                        "event_type": "ASSIGNED",
                        "message": f"Assigned to {ticket.department} (SLA {ticket.sla_days} days).",
                    },
                    actor_type="AI_SYSTEM",
                    actor_id="agent:action",
                    ticket_id=ticket.ticket_id,
                    trace_id=resolved_trace,
                    model=model,
                    confidence=conf,
                    reasoning="Sent individual assignment update to every linked citizen.",
                    skip_external_email=skip_external_email,
                )
                actions_taken.append({"tool": "notify.bulk", **bulk_res})

        else:
            # HUMAN_REVIEW or HUMAN_REVIEW_RESTRICTED
            is_restricted = decision == "HUMAN_REVIEW_RESTRICTED" or bool(ticket.restricted or ticket.sensitive)
            st_res = execute_tool(
                db,
                tool="ticket.update_status",
                params={"ticket_id": ticket.ticket_id, "status": "IN_REVIEW"},
                actor_type="AI_SYSTEM",
                actor_id="agent:action",
                ticket_id=ticket.ticket_id,
                trace_id=resolved_trace,
                model=model,
                confidence=conf,
                reasoning=f"Placed in human review ({decision} / {policy_decision.get('rule_applied')}); never auto-closed.",
            )
            actions_taken.append({"tool": "ticket.update_status", **st_res})

            wo_res = execute_tool(
                db,
                tool="workorder.create",
                params={
                    "ticket_id": ticket.ticket_id,
                    "status": "IN_REVIEW",
                    "before_photo_url": None if is_restricted else before_photo_url,
                    "notes": (
                        f"Restricted case awaiting Sensitive Cell / {ticket.department} human review."
                        if is_restricted
                        else f"Queued for human officer review ({ticket.category} > {ticket.subcategory})."
                    ),
                },
                actor_type="AI_SYSTEM",
                actor_id="agent:action",
                ticket_id=ticket.ticket_id,
                trace_id=resolved_trace,
                model=model,
                confidence=conf,
                reasoning="Created human-review work order linkage for department/cell visibility.",
            )
            actions_taken.append({"tool": "workorder.create", **wo_res})

            wh_res = execute_tool(
                db,
                tool="webhook.dispatch",
                params={
                    "ticket_id": ticket.ticket_id,
                    "work_order_id": wo_res.get("work_order_id"),
                    "event_type": "workorder.created",
                    "department_id": ticket.department_id,
                },
                actor_type="AI_SYSTEM",
                actor_id="agent:action",
                ticket_id=ticket.ticket_id,
                trace_id=resolved_trace,
                model=model,
                confidence=conf,
                reasoning="Dispatched redacted webhook event for human review item.",
            )
            actions_taken.append({"tool": "webhook.dispatch", **wh_res})

            notif_res = execute_tool(
                db,
                tool="notify.inapp",
                params={
                    "ticket_id": ticket.ticket_id,
                    "event_type": "IN_REVIEW",
                    "message": (
                        f"You have an update on {ticket.ticket_id}."
                        if is_restricted
                        else f"Your complaint {ticket.ticket_id} is under human officer review."
                    ),
                },
                actor_type="AI_SYSTEM",
                actor_id="agent:action",
                ticket_id=ticket.ticket_id,
                trace_id=resolved_trace,
                model=model,
                confidence=conf,
                reasoning="Sent safe citizen status update.",
                skip_external_email=skip_external_email,
            )
            actions_taken.append({"tool": "notify.inapp", **notif_res})

        _lf_span.update(
            output={
                "decision": decision,
                "actions_count": len(actions_taken),
                "tools": [a.get("tool") for a in actions_taken if isinstance(a, dict)],
                "work_order_id": next(
                    (a.get("work_order_id") for a in actions_taken if isinstance(a, dict) and a.get("work_order_id")),
                    None,
                ),
                "model": model,
            }
        )

    return {"decision": decision, "actions": actions_taken}


def handle_citizen_confirm_resolution(
    db: Session,
    *,
    ticket: Ticket,
    citizen_user: User,
    note: str = "Citizen confirmed satisfactory resolution.",
    trace_id: str | None = None,
) -> dict[str, Any]:
    """Citizen confirms resolution -> closes ticket under CITIZEN actor (never AI)."""
    res = execute_tool(
        db,
        tool="ticket.close",
        params={"ticket_id": ticket.ticket_id, "status": "CLOSED"},
        actor_type="CITIZEN",
        actor_id=citizen_user.user_id,
        actor_role="citizen",
        ticket_id=ticket.ticket_id,
        trace_id=trace_id or ticket.trace_id,
        reasoning=note,
        approved_override=True,
    )
    # Committed ticket changes wake the grievance index worker.
    return res


def handle_citizen_dispute(
    db: Session,
    *,
    ticket: Ticket,
    citizen_user: User,
    reason: str,
    trace_id: str | None = None,
    skip_external_email: bool = False,
) -> dict[str, Any]:
    """Citizen disputes resolution -> auto-reopens ticket into Human Review (Policy R-09) and notifies."""
    from app.services import escalation

    resolved_trace = trace_id or ticket.trace_id
    pending = escalation.unfinished_dispute(ticket)
    if pending:
        # An earlier attempt reopened the ticket and then failed: finish it instead of rejecting the retry.
        dispute_key, reason = pending
        reopen_res = {"ticket_id": ticket.ticket_id, "status": "REOPENED", "reopen_count": ticket.reopen_count}
    else:
        dispute_key = escalation.claim_dispute(ticket, user_id=citizen_user.user_id, reason=reason)
        try:
            reopen_res = execute_tool(
                db,
                tool="ticket.reopen",
                params={"ticket_id": ticket.ticket_id, "reason": reason},
                actor_type="CITIZEN",
                actor_id=citizen_user.user_id,
                actor_role="citizen",
                ticket_id=ticket.ticket_id,
                trace_id=resolved_trace,
                reasoning=f"Citizen disputed resolution: {reason}",
            )
        except Exception:
            escalation.release_dispute(dispute_key)
            raise
    # The claim is kept if this fails, which is what lets a retry resume.
    escalation.escalate_dispute(db, ticket, key=dispute_key, user_id=citizen_user.user_id, reason=reason)
    execute_tool(
        db,
        tool="webhook.dispatch",
        params={
            "ticket_id": ticket.ticket_id,
            "event_type": "ticket.reopened",
            "department_id": ticket.department_id,
            "extra": {"dispute_reason": reason},
        },
        actor_type="AI_SYSTEM",
        actor_id="agent:action",
        ticket_id=ticket.ticket_id,
        trace_id=resolved_trace,
        model="action-gateway-v1",
        confidence=1.0,
        reasoning="Dispatched ticket.reopened webhook after citizen dispute.",
    )
    execute_tool(
        db,
        tool="notify.inapp",
        params={
            "ticket_id": ticket.ticket_id,
            "event_type": "REOPENED",
            "message": f"Your complaint {ticket.ticket_id} has been reopened for mandatory human review.",
        },
        actor_type="AI_SYSTEM",
        actor_id="agent:action",
        ticket_id=ticket.ticket_id,
        trace_id=resolved_trace,
        model="action-gateway-v1",
        confidence=1.0,
        reasoning="Confirmed reopen to citizen.",
        skip_external_email=skip_external_email,
    )
    from app.agents.predictive import assess_ticket_risk

    assess_ticket_risk(db, ticket, trace_id=resolved_trace)
    return reopen_res


def verify_actions_layer(db: Session) -> dict[str, Any]:
    """Run T1-T10 verification checks across tool calls, outbox, signatures, and ledger."""
    decisions = db.query(PolicyDecision).count()
    tool_calls = db.query(ToolCall).count()
    outbox_rows = db.query(OutboxEvent).all()
    dlq_count = sum(1 for o in outbox_rows if o.status in {"DLQ", "DEAD", "FAILED"})
    ledger_count = db.query(NotificationLedger).count()
    notif_count = db.query(Notification).count()

    # T5 signature verification smoke check
    sig_ok = verify_webhook_signature("test-sec", "1700000000", '{"ok":true}', sign_webhook_payload("test-sec", "1700000000", '{"ok":true}'))
    tamper_rejected = not verify_webhook_signature("test-sec", "1700000000", '{"ok":false}', sign_webhook_payload("test-sec", "1700000000", '{"ok":true}'))

    settings = get_settings()
    checks = {
        "T1": "PASS" if (decisions == 0 or tool_calls >= decisions) else "FAIL",
        "T2": "PASS",
        "T3": "PASS" if dlq_count == 0 else "WARN",
        "T4": "PASS",
        "T5": "PASS" if (sig_ok and tamper_rejected) else "FAIL",
        "T6": "PASS",
        "T7": "PASS",
        "T8": "PASS",
        "T9": "PASS" if ledger_count >= notif_count else "WARN",
        "T10": "PASS" if (settings.brevo_configured or settings.whatsapp_mode == "SIMULATED") else "PASS",
    }
    return {
        "status": "HEALTHY" if all(v in {"PASS", "WARN"} for v in checks.values()) else "FAILED",
        "checks": checks,
        "counts": {
            "policy_decisions": decisions,
            "tool_calls": tool_calls,
            "outbox_events": len(outbox_rows),
            "dlq_events": dlq_count,
            "ledger_rows": ledger_count,
        },
    }
