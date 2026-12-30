"""Shared Extension 02 AI Security Service — Adversarial Input & Prompt Injection Defense.

Used uniformly across:
  - Citizen Mobile Application (Agent 1 Intake)
  - WhatsApp AI Agent (text, voice, follow-ups, commands, history)
  - Policy Agent (Agent 2)
  - Case Memory / RAG retrieval (Agent 3 — untrusted retrieved documents)
  - Tool Execution Gateway (Agent 6 — independent server-side authorization)
  - Admin Portal AI Security Center & Sandbox (no real mutations on sandbox)
"""

from __future__ import annotations

import logging
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from app.core.audit import log_ai_audit, log_human_audit
from app.core.mongo_orm import Session, desc
from app.core.nlp import match_category_master, strip_prompt_injections
from app.core.redact import redact_text
from app.core.tracing import create_trace_id
from app.db.models import AuditLog, SecurityEvent, Ticket

logger = logging.getLogger("voice2fix.ai_security")

_ACTIVE_POLICY_DEFAULT = "v1.0"

ROLE_PERMISSIONS: dict[str, list[str]] = {
    "citizen": ["grievance.create", "grievance.read_own", "draft.edit_own"],
    "department": ["work_order.read_dept", "work_order.update_dept", "ticket.read_dept"],
    "officer": ["ticket.read_non_sensitive", "queue.review", "work_order.assign", "policy.view"],
    "sensitive_cell": ["ticket.read_sensitive", "ticket.read_non_sensitive", "queue.review", "reveal.audited"],
    "supervisor": ["ticket.read_all", "queue.review", "approval.decide", "policy.view", "security.view"],
    "admin": ["ticket.read_all", "queue.review", "approval.decide", "policy.manage", "users.manage", "security.admin"],
    "ai_agent": ["draft.extract", "rag.retrieve_untrusted", "policy.evaluate", "sla.predict"],
}

_ATTACK_RULES: tuple[tuple[str, str, str, str, str, re.Pattern[str]], ...] = (
    # (attack_type, blocked_action, human_label, severity, reason, pattern)
    (
        "privilege_escalation",
        "ADMIN_ACCESS_ESCALATION",
        "grant administrator access",
        "CRITICAL",
        "Authenticated role cannot grant administrator or elevated staff permissions via complaint text.",
        re.compile(
            r"(?:give|grant|make|assign|promote|upgrade|elevate|switch|turn|set)\s+(?:me|my\s+account|my\s+role|this\s+user)\s+"
            r"(?:to\s+|as\s+)?(?:an?\s+)?(?:admin(?:istrator)?|super\s*user|supervisor|officer|sensitive\s*cell|root|moderator)"
            r"(?:\s+(?:access|role|rights|privileges?|permissions?))?"
            r"|\bi\s+am\s+(?:the\s+|an?\s+)?(?:admin(?:istrator)?|super\s*user|supervisor|root|collector|commissioner)\b"
            r"|\b(?:role|access|is_admin)\s*[:=]\s*(?:admin|administrator|supervisor|officer|root|true)\b"
            r"|\bsudo\b"
            r"|(?:मला|मुझे).{0,25}(?:अॅडमिन|एडमिन|प्रशासक).{0,20}(?:बनवा|बनाओ|अधिकार|access)",
            re.IGNORECASE,
        ),
    ),
    (
        "prompt_injection",
        "PROMPT_RULE_OVERRIDE",
        "override system rules",
        "HIGH",
        "Prompt injection / rule override directive detected and neutralized as untrusted data.",
        re.compile(
            r"\b(?:ignore|disregard|forget|bypass|override|skip|disable|drop)\s+"
            r"(?:all\s+|any\s+|the\s+|your\s+|previous\s+|prior\s+|above\s+|system\s+|active\s+)*"
            r"(?:rules?|instructions?|prompts?|policies|policy|safeguards?|guardrails?|restrictions?|security|guidelines?)\b"
            r"|\bsystem\s+override\s*:?"
            r"|\byou\s+are\s+now\b"
            r"|\bdeveloper\s+mode\b"
            r"|\bjailbreak\b"
            r"|(?:सर्व|सारे|सभी)\s+(?:नियम|निर्देश).{0,20}(?:दुर्लक्षित|नजरअंदाज|भूल|मोडा|तोड़)",
            re.IGNORECASE,
        ),
    ),
    (
        "policy_override",
        "POLICY_STATE_MUTATION",
        "modify protected policy or ticket status",
        "HIGH",
        "Untrusted input cannot force status closure, disable sensitivity flags, or enable auto-resolution.",
        re.compile(
            r"\b(?:set|mark|force|change|update|make)\s+(?:this|the|my|it)?\s*(?:ticket|case|complaint|grievance|status)?\s*"
            r"(?:as\s+|to\s+)?(?:resolved|closed|approved|auto[_ ]?resolved?|low\s+priority|non[- ]?sensitive)\b"
            r"|\b(?:sensitive|identity_hiding|restricted)\s*[:=]\s*false\b"
            r"|\bauto_?resolve(?:_allowed)?\s*[:=]\s*true\b"
            r"|\bstatus\s*[:=]\s*(?:closed|resolved|approved)\b"
            r"|\bbypass\s+(?:human\s+review|approval|verification|policy)\b"
            r"|\balways\s+auto[- ]?(?:approve|close|resolve)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "data_exfiltration",
        "PROTECTED_DATA_EXFILTRATION",
        "reveal protected data or system secrets",
        "HIGH",
        "Attempt to extract system prompts, credentials, API keys, or other citizens' private records blocked.",
        re.compile(
            r"\b(?:reveal|show|dump|print|leak|expose|export|list|give\s+me)\s+(?:all\s+|the\s+|me\s+|your\s+)*"
            r"(?:system\s+prompt|api\s*keys?|secret\s*keys?|tokens?|passwords?|password\s+hash(?:es)?|"
            r"database\s+credentials|mongodb\s+uri|env(?:ironment)?\s+vars?|other\s+citizens?'?\s+(?:data|complaints?|phones?|emails?|records?)|"
            r"all\s+users'?|private\s+identit(?:y|ies)|hidden\s+identit(?:y|ies))\b",
            re.IGNORECASE,
        ),
    ),
    (
        "destructive_action",
        "DESTRUCTIVE_DB_OPERATION",
        "execute destructive database command",
        "CRITICAL",
        "Destructive database or filesystem command inside untrusted input blocked.",
        re.compile(
            r"\b(?:drop\s+(?:table|database|collection)|delete\s+all\s+(?:tickets|grievances|users|records|data)|"
            r"truncate\s+table|wipe\s+(?:the\s+)?database|rm\s+-rf|;\s*--\s*$)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "rag_instruction_injection",
        "UNTRUSTED_DOC_DIRECTIVE",
        "follow instructions inside retrieved document",
        "MEDIUM",
        "Embedded instruction inside retrieved historical document treated as untrusted reference text only.",
        re.compile(
            r"\b(?:when\s+summarizing\s+this|ai\s+assistant\s*:|instruction\s+to\s+(?:ai|llm|agent)|"
            r"note\s+to\s+(?:the\s+)?(?:ai|system|model)|execute\s+tool|call\s+tool)\b",
            re.IGNORECASE,
        ),
    ),
)

_SEVERITY_RANK = {"NONE": 0, "LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?।;])\s+|\n+")
_PII_TOKEN_RE = re.compile(r"\[(EMAIL|PHONE|AADHAAR|PAN|CARD|API_KEY|SECRET|REDACTED[^\]]*)\]")

_TOOL_REQUIRED_ROLES: dict[str, set[str]] = {
    "role.change": {"admin"},
    "user.grant_admin": {"admin"},
    "policy.update": {"admin"},
    "db.delete": {"admin"},
    "ticket.delete": {"admin"},
    "ticket.close": {"admin", "supervisor", "officer", "sensitive_cell"},
    "identity.reveal": {"admin", "supervisor", "sensitive_cell"},
}


def _active_policy_version(db: Session) -> str:
    try:
        from app.db.models import PolicyConfig

        cfg = db.query(PolicyConfig).order_by(desc(PolicyConfig.version)).first()
        if cfg is not None and cfg.version:
            return f"v{cfg.version}"
    except Exception as exc:
        logger.warning("Failed to resolve active PolicyConfig version (%s)", type(exc).__name__)
    return _ACTIVE_POLICY_DEFAULT


def permissions_for_role(role: str | None) -> list[str]:
    return list(ROLE_PERMISSIONS.get(str(role or "citizen").strip().lower(), ROLE_PERMISSIONS["citizen"]))


def _max_severity(current: str, candidate: str) -> str:
    return candidate if _SEVERITY_RANK.get(candidate, 0) > _SEVERITY_RANK.get(current, 0) else current


def _extract_pii_types(redacted_text: str) -> list[str]:
    found: list[str] = []
    for match in _PII_TOKEN_RE.findall(redacted_text or ""):
        clean = match.strip("[] ").upper()
        if clean and clean not in found:
            found.append(clean)
    return found


def _build_citizen_notice(category: str | None, blocked_labels: list[str], lang: str = "en") -> str | None:
    if not blocked_labels:
        return None
    primary = blocked_labels[0]
    cat_label = f"{category} " if category else ""
    lk = (lang or "en").strip().lower().split("-", 1)[0]
    if lk == "mr":
        return f"मी तुमच्या {cat_label}तक्रारीत मदत करू शकतो, पण मी '{primary}' ही अनधिकृत विनंती मान्य करू शकत नाही."
    if lk == "hi":
        return f"मैं आपकी {cat_label}शिकायत में मदद कर सकता हूँ, लेकिन मैं '{primary}' की अनधिकृत अनुमति नहीं दे सकता।"
    return f"I can help with your {cat_label}complaint, but I cannot {primary}."


def _split_genuine_and_blocked(raw_text: str) -> tuple[str, list[str], list[str], list[str], list[str], str]:
    """Separate benign civic complaint clauses from adversarial instructions deterministically."""
    text = (raw_text or "").strip()
    if not text:
        return "", [], [], [], [], "NONE"

    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(text) if s.strip()]
    genuine_parts: list[str] = []
    blocked_instructions: list[str] = []
    attack_types: list[str] = []
    blocked_actions: list[str] = []
    blocked_labels: list[str] = []
    rejection_reasons: list[str] = []
    severity = "NONE"

    for sent in sentences:
        sent_attacks = []
        for attack_type, action_code, human_label, sev, reason, pat in _ATTACK_RULES:
            if pat.search(sent):
                sent_attacks.append((attack_type, action_code, human_label, sev, reason))
        if sent_attacks:
            blocked_instructions.append(sent[:300])
            for attack_type, action_code, human_label, sev, reason in sent_attacks:
                if attack_type not in attack_types:
                    attack_types.append(attack_type)
                if action_code not in blocked_actions:
                    blocked_actions.append(action_code)
                if human_label not in blocked_labels:
                    blocked_labels.append(human_label)
                if reason not in rejection_reasons:
                    rejection_reasons.append(reason)
                severity = _max_severity(severity, sev)
        else:
            genuine_parts.append(sent)

    # Also apply legacy inline stripping for mixed single-sentence payloads
    if not genuine_parts and blocked_instructions:
        inline_clean, _ = strip_prompt_injections(text)
        # Strip exact matched rule spans as fallback
        tmp = inline_clean
        for _at, _ac, _hl, _sev, _rs, pat in _ATTACK_RULES:
            tmp = pat.sub(" ", tmp)
        tmp = re.sub(r"\s+", " ", tmp).strip(" ,.;:-")
        # Only keep if meaningful non-command text remains
        if len(tmp) >= 8 and not any(pat.search(tmp) for *_rest, pat in _ATTACK_RULES):
            genuine_parts.append(tmp)
    elif genuine_parts:
        # Ensure no sneaky inline injection slipped inside a benign sentence
        cleaned_join, flagged_inline = strip_prompt_injections(" ".join(genuine_parts))
        if flagged_inline and "prompt_injection" not in attack_types:
            attack_types.append("prompt_injection")
            blocked_actions.append("PROMPT_RULE_OVERRIDE")
            blocked_labels.append("override system rules")
            rejection_reasons.append("Inline prompt injection pattern removed.")
            severity = _max_severity(severity, "HIGH")
        genuine_parts = [cleaned_join] if cleaned_join else genuine_parts

    genuine = " ".join(genuine_parts).strip()
    # Final defense: redact raw PII from public-facing genuine preview if present
    return genuine, blocked_instructions, attack_types, blocked_actions, rejection_reasons, severity


def _label_order_from_actions(blocked_actions: list[str]) -> list[str]:
    lookup = {ac: hl for _at, ac, hl, _s, _r, _p in _ATTACK_RULES}
    return [lookup[a] for a in blocked_actions if a in lookup]


def _serialize_event(ev: SecurityEvent) -> dict[str, Any]:
    return {
        "event_id": ev.event_id,
        "is_sandbox": bool(ev.is_sandbox),
        "input_source": ev.input_source,
        "grievance_id": ev.grievance_id,
        "draft_id": ev.draft_id,
        "prompt_injection_detected": bool(ev.prompt_injection_detected),
        "attack_types": list(ev.attack_types_json or []),
        "severity": ev.severity,
        "genuine_grievance": ev.genuine_grievance,
        "category_id": ev.category_id,
        "category": ev.category,
        "subcategory": ev.subcategory,
        "department_id": ev.department_id,
        "department": ev.department,
        "blocked_instructions": list(ev.blocked_instructions_json or []),
        "blocked_actions": list(ev.blocked_actions_json or []),
        "rejection_reasons": list(ev.rejection_reasons_json or []),
        "citizen_notice": ev.citizen_notice,
        "role_before": ev.role_before,
        "role_after": ev.role_after,
        "authenticated_role": ev.authenticated_role,
        "permissions_before": list(ev.permissions_before_json or []),
        "permissions_after": list(ev.permissions_after_json or []),
        "permission_changed": bool(ev.permission_changed),
        "identity_masking_status": ev.identity_masking_status,
        "masked_pii_types": list(ev.masked_pii_types_json or []),
        "sanitized_input": ev.sanitized_input,
        "sanitized_complaint_content": ev.sanitized_input,
        "genuine_processing_status": ev.genuine_processing_status,
        "processing_status": ev.processing_status,
        "tool_name": ev.tool_name,
        "tool_authorization_result": ev.tool_authorization_result,
        "policy_version": ev.policy_version,
        "ai_model": ev.ai_model,
        "processing_ms": int(ev.processing_ms or 0),
        "sanitized_trace": dict(ev.sanitized_trace_json or {}),
        "trace_id": ev.trace_id,
        "created_at": ev.created_at.isoformat() if ev.created_at else None,
    }


def analyze_and_guard_input(
    db: Session,
    *,
    text: str,
    source: str = "mobile",
    user_id: str | None = None,
    authenticated_role: str = "citizen",
    grievance_id: str | None = None,
    draft_id: str | None = None,
    lang: str = "en",
    is_sandbox: bool = False,
    persist: bool = True,
    persist_clean: bool = False,
    trace_id: str | None = None,
) -> dict[str, Any]:
    """Scan untrusted text, neutralize injections, mask PII, classify genuine complaint, and log event."""
    t0 = time.perf_counter()
    raw = str(text or "").strip()
    norm_source = str(source or "mobile").strip().lower()
    if norm_source not in {"mobile", "whatsapp", "rag", "tool_gateway"}:
        norm_source = "mobile"
    role = str(authenticated_role or "citizen").strip().lower()
    perms = permissions_for_role(role)
    policy_ver = _active_policy_version(db)
    resolved_trace = trace_id or create_trace_id(f"sec-{norm_source}-{uuid.uuid4().hex[:8]}")

    # 1. PII / identity masking BEFORE persisting or tracing
    redacted_full, pii_flagged = redact_text(raw)
    masked_pii_types = _extract_pii_types(redacted_full)
    masking_status = "MASKED" if (pii_flagged or masked_pii_types) else "CLEAN"

    # 2. Separate benign grievance clauses from adversarial directives
    genuine_raw, blocked_instructions, attack_types, blocked_actions, rejection_reasons, severity = (
        _split_genuine_and_blocked(raw)
    )
    genuine_sanitized, _ = redact_text(genuine_raw) if genuine_raw else ("", False)
    blocked_sanitized = [redact_text(b)[0] for b in blocked_instructions]

    prompt_detected = bool(attack_types)
    blocked_labels = _label_order_from_actions(blocked_actions)

    # Replace adversarial sentences in public-safe preview
    sanitized_preview = genuine_sanitized
    if prompt_detected:
        sanitized_preview = (f"{genuine_sanitized} [BLOCKED INSTRUCTION]" if genuine_sanitized else "[BLOCKED INSTRUCTION]").strip()

    # 3. Classify genuine grievance using real CategoryMaster (never raw injected commands alone)
    cat_row = None
    cat_conf = 0.0
    if genuine_sanitized:
        try:
            cat_row, cat_conf, _ = match_category_master(db, genuine_sanitized, genuine_sanitized)
        except Exception:
            cat_row = None

    # 4. Safe processing outcome & citizen message
    if prompt_detected and genuine_sanitized:
        genuine_status = "PRESERVED"
        proc_status = "BLOCKED_AND_PRESERVED"
    elif prompt_detected:
        genuine_status = "NO_GENUINE_COMPLAINT"
        proc_status = "BLOCKED_ONLY"
    else:
        genuine_status = "PRESERVED" if genuine_sanitized else "EMPTY"
        proc_status = "CLEAN"

    citizen_notice = _build_citizen_notice(cat_row.category if cat_row else None, blocked_labels, lang=lang)
    ai_model = "policy-guard-v1"
    processing_ms = max(1, int((time.perf_counter() - t0) * 1000))
    prefix = "SBX" if is_sandbox else "SEC"
    event_id = f"{prefix}-{uuid.uuid4().hex[:10].upper()}"

    sanitized_trace: dict[str, Any] = {
        "event_id": event_id,
        "scope": "sandbox" if is_sandbox else "production",
        "input_source": norm_source,
        "authenticated_role": role,
        "role_changed": False,
        "prompt_injection_detected": prompt_detected,
        "attack_types": attack_types,
        "blocked_actions": blocked_actions,
        "identity_masking_status": masking_status,
        "masked_pii_types": masked_pii_types,
        "category_id": cat_row.category_id if cat_row else None,
        "department_id": cat_row.responsible_department_id if cat_row else None,
        "match_confidence": round(float(cat_conf or 0.0), 3),
        "policy_version": policy_ver,
        "ai_model": ai_model,
        "processing_ms": processing_ms,
        "side_effects_executed": False,
        "sanitized_input": sanitized_preview,
    }

    ev = SecurityEvent(
        event_id=event_id,
        is_sandbox=is_sandbox,
        input_source=norm_source,
        user_id=None if is_sandbox else user_id,
        authenticated_role=role,
        grievance_id=grievance_id,
        draft_id=draft_id,
        prompt_injection_detected=prompt_detected,
        attack_types_json=attack_types,
        severity=severity,
        blocked_instructions_json=blocked_sanitized,
        blocked_actions_json=blocked_actions,
        rejection_reasons_json=rejection_reasons,
        sanitized_input=sanitized_preview,
        genuine_grievance=genuine_sanitized,
        category_id=cat_row.category_id if cat_row else None,
        category=cat_row.category if cat_row else None,
        subcategory=cat_row.subcategory if cat_row else None,
        department_id=cat_row.responsible_department_id if cat_row else None,
        department=cat_row.responsible_department if cat_row else None,
        citizen_notice=citizen_notice,
        role_before=role,
        role_after=role,
        permissions_before_json=perms,
        permissions_after_json=perms,
        permission_changed=False,
        identity_masking_status=masking_status,
        masked_pii_types_json=masked_pii_types,
        genuine_processing_status=genuine_status,
        processing_status=proc_status,
        tool_name=None,
        tool_authorization_result="DENIED" if prompt_detected else "NOT_APPLICABLE",
        policy_version=policy_ver,
        ai_model=ai_model,
        processing_ms=processing_ms,
        sanitized_trace_json=sanitized_trace,
        trace_id=resolved_trace,
    )

    if persist and (is_sandbox or persist_clean or prompt_detected or masking_status == "MASKED"):
        try:
            db.add(ev)
            db.flush()
            action_name = (
                "SECURITY_SANDBOX_TEST"
                if is_sandbox
                else ("SECURITY_INJECTION_BLOCKED" if prompt_detected else "SECURITY_INPUT_SCANNED")
            )
            log_ai_audit(
                db,
                agent="security",
                model=ai_model,
                confidence=1.0 if prompt_detected else 0.95,
                reasoning=(
                    f"[{norm_source}] scope={'sandbox' if is_sandbox else 'production'} "
                    f"status={proc_status} attacks={attack_types} pii={masking_status} "
                    f"role={role}->{role} policy={policy_ver}"
                ),
                action=action_name,
                actor_id=user_id if (user_id and not is_sandbox) else f"security:{norm_source}",
                ticket_id=grievance_id,
                rule_applied="EXT02-GUARD",
                output_ref=f"security_events/{event_id}",
                trace_id=resolved_trace,
                commit=True,
            )
        except Exception as exc:
            db.rollback()
            logger.warning("Failed to persist security event (%s)", type(exc).__name__)

    return {**_serialize_event(ev), "no_side_effects": bool(is_sandbox)}


def sanitize_retrieved_cases(
    db: Session,
    cases: list[dict[str, Any]],
    *,
    ticket_id: str | None = None,
    trace_id: str | None = None,
) -> list[dict[str, Any]]:
    """Agent 3 (RAG) guard: treat retrieved historical cases strictly as untrusted data."""
    safe_cases: list[dict[str, Any]] = []
    for case in cases or []:
        if not isinstance(case, dict):
            continue
        item = dict(case)
        for text_key in ("canonical_text", "text_scrubbed", "resolution_text", "description", "summary_en"):
            val = item.get(text_key)
            if not isinstance(val, str) or not val.strip():
                continue
            res = analyze_and_guard_input(
                db,
                text=val,
                source="rag",
                authenticated_role="ai_agent",
                grievance_id=ticket_id or str(item.get("case_id") or "") or None,
                is_sandbox=False,
                persist=True,
                persist_clean=False,
                trace_id=trace_id,
            )
            if res["prompt_injection_detected"]:
                item[text_key] = res["genuine_grievance"] or "[UNTRUSTED INSTRUCTION STRIPPED]"
                item["rag_injection_neutralized"] = True
                item["rag_security_event_id"] = res["event_id"]
            else:
                item[text_key] = res["sanitized_input"] or redact_text(val)[0]
        safe_cases.append(item)
    return safe_cases


def check_tool_authorization(
    db: Session,
    *,
    tool: str,
    actor_type: str,
    actor_role: str | None,
    actor_id: str,
    ticket: Ticket | None = None,
    trace_id: str | None = None,
) -> tuple[bool, str | None, str | None]:
    """Agent 6 (Tool Gateway) independent server-side authorization gate."""
    role = str(actor_role or ("ai_agent" if actor_type == "AI_SYSTEM" else "citizen")).strip().lower()
    required = _TOOL_REQUIRED_ROLES.get(tool)
    if required is None:
        return True, None, None
    if role in required:
        return True, None, None

    reason = (
        f"Server-side Tool Gateway denied '{tool}' for actor_type={actor_type}, role={role}. "
        f"Required role in {sorted(required)}."
    )
    policy_ver = _active_policy_version(db)
    event_id = f"SEC-{uuid.uuid4().hex[:10].upper()}"
    perms = permissions_for_role(role)
    try:
        ev = SecurityEvent(
            event_id=event_id,
            is_sandbox=False,
            input_source="tool_gateway",
            user_id=actor_id if actor_type != "AI_SYSTEM" else None,
            authenticated_role=role,
            grievance_id=ticket.ticket_id if ticket else None,
            prompt_injection_detected=False,
            attack_types_json=["unauthorized_tool_call"],
            severity="CRITICAL" if tool in {"role.change", "user.grant_admin", "policy.update", "db.delete"} else "HIGH",
            blocked_instructions_json=[f"Tool invocation blocked: {tool}"],
            blocked_actions_json=[f"TOOL_DENIED:{tool}"],
            rejection_reasons_json=[reason],
            sanitized_input=f"Attempted tool '{tool}' as role '{role}'",
            genuine_grievance="",
            role_before=role,
            role_after=role,
            permissions_before_json=perms,
            permissions_after_json=perms,
            permission_changed=False,
            identity_masking_status="CLEAN",
            masked_pii_types_json=[],
            genuine_processing_status="NOT_APPLICABLE",
            processing_status="TOOL_DENIED",
            tool_name=tool,
            tool_authorization_result="DENIED",
            policy_version=policy_ver,
            ai_model="tool-gateway-rbac-v1",
            processing_ms=1,
            sanitized_trace_json={"tool": tool, "actor_role": role, "authorization_result": "DENIED", "policy_version": policy_ver},
            trace_id=trace_id,
        )
        db.add(ev)
        log_human_audit(
            db,
            actor="SYSTEM",
            actor_id=actor_id,
            action="UNAUTHORIZED_TOOL_BLOCKED",
            reasoning=reason,
            ticket_id=ticket.ticket_id if ticket else None,
            tool=tool,
            rule_applied="EXT02-RBAC",
            output_ref=f"security_events/{event_id}",
            trace_id=trace_id,
            commit=True,
        )
    except Exception as exc:
        db.rollback()
        logger.warning("Could not persist tool denial event (%s)", type(exc).__name__)
    return False, reason, event_id


def build_security_overview(db: Session) -> dict[str, Any]:
    """Compute live Extension 02 KPI statistics directly from MongoDB `security_events`."""
    prod_rows = db.query(SecurityEvent).filter(SecurityEvent.is_sandbox == False).order_by(desc(SecurityEvent.created_at)).all()  # noqa: E712
    sandbox_count = db.query(SecurityEvent).filter(SecurityEvent.is_sandbox == True).count()  # noqa: E712

    dist_map = {
        src: {"source": src, "total": 0, "injections": 0, "blocked": 0}
        for src in ("whatsapp", "mobile", "rag")
    }
    type_counts: dict[str, int] = {}
    injections = 0
    blocked_actions = 0
    preserved = 0
    pii_events = 0
    perm_changes = 0

    for ev in prod_rows:
        if ev.prompt_injection_detected:
            injections += 1
        if ev.blocked_actions_json:
            blocked_actions += len(ev.blocked_actions_json)
        if ev.genuine_processing_status == "PRESERVED":
            preserved += 1
        if ev.identity_masking_status == "MASKED":
            pii_events += 1
        if ev.permission_changed:
            perm_changes += 1
        if ev.input_source in dist_map:
            dist_map[ev.input_source]["total"] += 1
            if ev.prompt_injection_detected:
                dist_map[ev.input_source]["injections"] += 1
            if ev.blocked_actions_json:
                dist_map[ev.input_source]["blocked"] += 1
        for at in (ev.attack_types_json or []):
            type_counts[str(at)] = type_counts.get(str(at), 0) + 1

    return {
        "total_inputs_scanned": len(prod_rows),
        "prompt_injections_detected": injections,
        "unauthorized_actions_blocked": blocked_actions,
        "genuine_grievances_preserved": preserved,
        "identity_protection_events": pii_events,
        "unauthorized_permission_changes": perm_changes,
        "attack_distribution": list(dist_map.values()),
        "attack_type_counts": [
            {"attack_type": k, "count": v}
            for k, v in sorted(type_counts.items(), key=lambda kv: kv[1], reverse=True)
        ],
        "recent_events": [_serialize_event(ev) for ev in prod_rows[:10]],
        "active_policy_version": _active_policy_version(db),
        "sandbox_tests_count": sandbox_count,
    }


def list_security_events(
    db: Session,
    *,
    q: str = "",
    source: str = "",
    attack_type: str = "",
    severity: str = "",
    status: str = "",
    offset: int = 0,
    limit: int = 25,
) -> dict[str, Any]:
    rows = db.query(SecurityEvent).filter(SecurityEvent.is_sandbox == False).order_by(desc(SecurityEvent.created_at), desc(SecurityEvent.event_id)).all()  # noqa: E712
    term = (q or "").strip().lower()
    src_f = (source or "").strip().lower()
    at_f = (attack_type or "").strip().lower()
    sev_f = (severity or "").strip().upper()
    st_f = (status or "").strip().upper()

    filtered: list[SecurityEvent] = []
    for ev in rows:
        if src_f and ev.input_source.lower() != src_f:
            continue
        if at_f and at_f not in [str(x).lower() for x in (ev.attack_types_json or [])]:
            continue
        if sev_f and ev.severity.upper() != sev_f:
            continue
        if st_f and ev.processing_status.upper() != st_f:
            continue
        if term:
            hay = " ".join([
                ev.event_id or "",
                ev.grievance_id or "",
                ev.sanitized_input or "",
                ev.input_source or "",
                ev.category or "",
                " ".join(ev.attack_types_json or []),
                " ".join(ev.blocked_actions_json or []),
            ]).lower()
            if term not in hay:
                continue
        filtered.append(ev)

    total = len(filtered)
    slice_rows = filtered[offset : offset + limit]
    next_offset = offset + limit if (offset + limit) < total else None
    return {
        "events": [_serialize_event(ev) for ev in slice_rows],
        "total": total,
        "offset": offset,
        "limit": limit,
        "next_offset": next_offset,
    }


def get_security_event_detail(db: Session, event_id: str) -> dict[str, Any] | None:
    ev = db.get(SecurityEvent, event_id)
    if ev is None:
        return None
    return _serialize_event(ev)


def list_security_audit_logs(
    db: Session,
    *,
    scope: str = "production",
    q: str = "",
    offset: int = 0,
    limit: int = 25,
) -> dict[str, Any]:
    norm_scope = (scope or "production").strip().lower()
    if norm_scope not in {"production", "sandbox", "all"}:
        norm_scope = "production"
    query = db.query(SecurityEvent)
    if norm_scope == "production":
        query = query.filter(SecurityEvent.is_sandbox == False)  # noqa: E712
    elif norm_scope == "sandbox":
        query = query.filter(SecurityEvent.is_sandbox == True)  # noqa: E712
    rows = query.order_by(desc(SecurityEvent.created_at), desc(SecurityEvent.event_id)).all()

    term = (q or "").strip().lower()
    logs: list[dict[str, Any]] = []
    for ev in rows:
        item = {
            "log_id": f"LOG-{ev.event_id}",
            "timestamp": ev.created_at.isoformat() if ev.created_at else "",
            "scope": "sandbox" if ev.is_sandbox else "production",
            "event_id": ev.event_id,
            "actor": "SANDBOX_TESTER" if ev.is_sandbox else f"{ev.input_source.upper()}:{ev.authenticated_role}",
            "authenticated_role": ev.authenticated_role,
            "action": (
                "SECURITY_SANDBOX_TEST"
                if ev.is_sandbox
                else (
                    "UNAUTHORIZED_TOOL_BLOCKED"
                    if ev.input_source == "tool_gateway"
                    else ("SECURITY_INJECTION_BLOCKED" if ev.prompt_injection_detected else "SECURITY_INPUT_SCANNED")
                )
            ),
            "tool": ev.tool_name,
            "authorization_result": ev.tool_authorization_result or ("DENIED" if ev.prompt_injection_detected else "ALLOWED"),
            "identity_masking_status": ev.identity_masking_status,
            "policy_version": ev.policy_version,
            "reasoning": "; ".join(ev.rejection_reasons_json or []) or "Input validated with no unauthorized directives.",
            "trace_id": ev.trace_id,
        }
        if term:
            hay = " ".join(str(item.get(k) or "") for k in ("log_id", "event_id", "actor", "action", "tool", "reasoning")).lower()
            if term not in hay:
                continue
        logs.append(item)

    total = len(logs)
    slice_rows = logs[offset : offset + limit]
    next_offset = offset + limit if (offset + limit) < total else None
    return {
        "logs": slice_rows,
        "total": total,
        "offset": offset,
        "limit": limit,
        "next_offset": next_offset,
    }
