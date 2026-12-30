"""WhatsApp Multi-Department Grievance Orchestration Hook.

Keeps single-department WhatsApp flows untouched and fast (zero extra LLM calls
on single-department/normal turns), while intercepting 2+ department complaints
to collect only deduplicated missing policy fields, create a single parent
`GRV-...` grievance with linked work orders, and append per-department tracking
progress when citizens query a multi-department ticket ID.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from app.core.mongo_orm import Session
from app.db.models import CategoryMaster, ChatSession, ChatSessionMessage, Department, Draft, Ticket, User
from app.services.multi_issue_extractor import combine_required_fields, extract_multi_issues
from app.services.orchestrator import (
    OrchestrationError,
    create_or_get_orchestrated_grievance,
    get_active_orchestration_policy,
    get_orchestration_bundle,
)

logger = logging.getLogger("voice2fix.whatsapp.orchestrator_hook")

_PENDING_KEY = "multi_dept_pending"
_CANCEL_RE = re.compile(r"^(cancel|exit|quit|reset|रद्द|रद्द\s*करा|रद्द\s*करें)[!.?\s]*$", re.IGNORECASE)
_SKIP_RE = re.compile(
    r"^(skip|unknown|not\s+sure|don'?t\s+know|dont\s+know|na|n/a|none|proceed|submit|माहित\s+नाही|पता\s+नहीं)[!.?\s]*$",
    re.IGNORECASE,
)


def _last_pending_state(db: Session, session_id: str) -> dict[str, Any] | None:
    rows = (
        db.query(ChatSessionMessage)
        .filter(ChatSessionMessage.session_id == session_id, ChatSessionMessage.sender == "assistant")
        .order_by(ChatSessionMessage.created_at.desc())
        .limit(6)
        .all()
    )
    for row in rows:
        meta = getattr(row, "metadata_json", None)
        if not isinstance(meta, dict):
            continue
        if _PENDING_KEY in meta:
            pending = meta.get(_PENDING_KEY)
            return dict(pending) if isinstance(pending, dict) and pending.get("text") else None
    return None


def _dept_names_for_issues(db: Session, issues: list[dict[str, Any]], policy: dict[str, Any]) -> list[str]:
    cat_by_id = {c.category_id: c for c in db.query(CategoryMaster).all()}
    dept_by_id = {d.department_id: d for d in db.query(Department).all()}
    rules = [r for r in (policy.get("rules") or []) if isinstance(r, dict)]
    names: list[str] = []
    seen: set[str] = set()
    for iss in issues:
        cid = str(iss.get("category_id") or "")
        cat_code = str(iss.get("category") or "").upper()
        matched_rule = next(
            (
                r for r in rules
                if (cid and str(r.get("category_id") or "").upper() == cid.upper())
                or (cat_code and str(r.get("category") or "").upper() == cat_code)
            ),
            None,
        )
        dept_id = str((matched_rule or {}).get("department_id") or "")
        if not dept_id and cid in cat_by_id:
            dept_id = str(cat_by_id[cid].responsible_department_id or "")
        dept_name = (
            dept_by_id[dept_id].department_name
            if dept_id in dept_by_id
            else str((matched_rule or {}).get("department") or (cat_by_id[cid].responsible_department if cid in cat_by_id else "") or "")
        ).strip()
        if dept_name and dept_name not in seen:
            seen.add(dept_name)
            names.append(dept_name)
    return names


def _status_icon(status: str) -> str:
    return {
        "VERIFIED": "✅",
        "IN_PROGRESS": "🛠️",
        "ASSIGNED": "🗂️",
        "READY": "🟢",
        "BLOCKED": "⛔",
        "PENDING_APPROVAL": "🛡️",
        "AWAITING_INFORMATION": "❓",
        "PENDING_VERIFICATION": "👀",
        "REOPENED": "🔄",
        "CANCELLED": "➖",
    }.get(str(status or "").upper(), "📌")


def _format_created_reply(bundle: dict[str, Any], lang: str) -> str:
    tid = str(bundle.get("ticket_id") or "")
    wos = list(bundle.get("work_orders") or [])
    dept_ids = {str(w.get("department_id") or "") for w in wos if w.get("department_id")}
    orch_status = str(bundle.get("orchestration_status") or "")
    is_gated = orch_status == "PENDING_APPROVAL" or bool(bundle.get("sensitive"))
    lines = [
        f"🧩 *Multi-Department Grievance Registered*",
        f"• *Tracking ID:* `{tid}`",
        f"• *Scope:* {len(dept_ids)} departments · {len(wos)} linked tasks",
    ]
    if is_gated:
        lines.append("• *Routing:* 🛡️ *Pending Human Safety Review* (held safely before dispatch)")
    else:
        lines.append(f"• *Routing:* Auto-routed ({orch_status.replace('_', ' ').title()})")
    if wos:
        lines.append("\n*Department Tasks:*")
        for w in wos[:8]:
            st = str(w.get("status") or "READY").upper()
            task = str(w.get("task_type") or "TASK").replace("_", " ").title()
            lines.append(f"{_status_icon(st)} {w.get('department', 'Dept')} — {task} (`{st}`)")
    if lang == "mr":
        lines.append(f"\nसर्व विभागांची प्रगती पाहण्यासाठी कधीही `{tid}` पाठवा.")
    elif lang == "hi":
        lines.append(f"\nसभी विभागों की स्थिति देखने के लिए कभी भी `{tid}` भेजें।")
    else:
        lines.append(f"\nReply `{tid}` anytime to track department-by-department progress.")
    return "\n".join(lines)


def _format_missing_prompt(dept_names: list[str], questions: list[str], lang: str) -> str:
    dept_line = ", ".join(dept_names) if dept_names else "multiple departments"
    q_lines = "\n".join(f"{idx}. {q}" for idx, q in enumerate(questions[:6], start=1))
    if lang == "mr":
        return (
            f"🧩 *बहु-विभागीय तक्रार ओळखली*\n"
            f"संबंधित विभाग: *{dept_line}*\n\n"
            f"सर्व विभागांसाठी फक्त खालील उर्वरित माहिती द्या:\n{q_lines}\n\n"
            f"_सर्व उत्तरे एकाच मेसेजमध्ये पाठवा किंवा वगळण्यासाठी *skip* लिहा._"
        )
    if lang == "hi":
        return (
            f"🧩 *बहु-विभागीय शिकायत पहचानी गई*\n"
            f"संबंधित विभाग: *{dept_line}*\n\n"
            f"कृपया केवल ये शेष जानकारी दें:\n{q_lines}\n\n"
            f"_सभी उत्तर एक ही संदेश में भेजें या छोड़ने के लिए *skip* लिखें।_"
        )
    return (
        f"🧩 *Multi-Department Complaint Detected*\n"
        f"Involved departments: *{dept_line}*\n\n"
        f"To register all tasks under one tracking ID, please share only the missing details:\n{q_lines}\n\n"
        f"_Reply in one message, type *skip* to submit as-is, or *cancel* to exit._"
    )


def try_handle_multi_dept_message(
    db: Session,
    *,
    user: User,
    session: ChatSession,
    draft: Draft | None,
    text: str,
    lang: str,
) -> tuple[str, dict[str, Any]] | None:
    """Handle multi-department complaint detection or follow-up clarification cleanly."""
    clean = (text or "").strip()
    if not clean:
        return None

    policy = get_active_orchestration_policy(db)
    if not policy.get("multi_department_enabled", True):
        return None
    rules = [r for r in (policy.get("rules") or []) if isinstance(r, dict)]
    pending = _last_pending_state(db, session.session_id)

    if pending is not None:
        if _CANCEL_RE.match(clean):
            return (
                "Cancelled your pending multi-department complaint. Send a new message anytime to start again.",
                {_PENDING_KEY: None, "multi_dept_cancelled": True},
            )
        base_text = str(pending.get("text") or "").strip()
        extraction = pending.get("extraction") if isinstance(pending.get("extraction"), dict) else None
        issues = [i for i in ((extraction or {}).get("issues") or []) if isinstance(i, dict)]
        provided_fields = dict(pending.get("provided_fields") or {})
        prev_missing = [str(f) for f in (pending.get("missing_fields") or []) if str(f).strip()]
        skip_now = bool(_SKIP_RE.match(clean))

        if not skip_now:
            combined_text = f"{base_text}\n{clean}".strip()
            refreshed = combine_required_fields(issues, rules, existing_fields=provided_fields, text=combined_text)
            provided_fields.update(refreshed.get("provided_fields") or {})
            still_missing = list(refreshed.get("missing_fields") or [])
            # If citizen answered a single asked field directly without a keyword (e.g., "P-42" or "Shivaji Nagar")
            if len(prev_missing) == 1 and prev_missing[0] in still_missing:
                provided_fields[prev_missing[0]] = clean[:160]
                refreshed = combine_required_fields(issues, rules, existing_fields=provided_fields, text=combined_text)
                still_missing = list(refreshed.get("missing_fields") or [])
        else:
            combined_text = base_text
            refreshed = {"questions": [], "missing_fields": []}
            # Never let "skip" bypass mandatory location/area/district fields.
            still_missing = [f for f in prev_missing if f in {"location", "area", "district"}]

        if still_missing and not skip_now:
            dept_names = _dept_names_for_issues(db, issues, policy)
            reply = _format_missing_prompt(dept_names, list(refreshed.get("questions") or []), lang)
            return reply, {
                _PENDING_KEY: {
                    "text": combined_text,
                    "extraction": extraction,
                    "provided_fields": provided_fields,
                    "missing_fields": still_missing,
                }
            }

        try:
            bundle = create_or_get_orchestrated_grievance(
                db,
                user=user,
                text=combined_text,
                extraction=extraction,
                existing_fields=provided_fields,
                source="whatsapp",
                lang=lang,
                use_llm=False,
            )
        except OrchestrationError as exc:
            logger.warning("WhatsApp multi-dept submission failed: %s", exc.message)
            return None
        reply = _format_created_reply(bundle, lang)
        return reply, {
            _PENDING_KEY: None,
            "ticket_id": bundle.get("ticket_id"),
            "grievance_type": bundle.get("grievance_type"),
            "screen": "multi_dept_submitted",
        }

    # Do not hijack an existing single-department draft with short non-multi-dept replies
    if draft is not None and len(clean) < 25:
        return None

    # Fast deterministic multi-issue check (zero LLM slowdown on normal/single-dept chat)
    extraction = extract_multi_issues(
        db,
        text=clean,
        source="whatsapp",
        user_id=user.user_id,
        authenticated_role=user.role,
        use_llm=False,
        lang=lang,
        security_checked=True,
    )
    issues = [i for i in (extraction.get("issues") or []) if isinstance(i, dict)]
    if len(issues) < 2 or extraction.get("grievance_type") != "MULTI_DEPARTMENT":
        return None

    dept_names = _dept_names_for_issues(db, issues, policy)
    loc = extraction.get("location") if isinstance(extraction.get("location"), dict) else {}
    existing_fields: dict[str, Any] = {}
    if loc.get("district"):
        existing_fields["district"] = loc["district"]
    if loc.get("area"):
        existing_fields["area"] = loc["area"]
    if loc.get("landmark"):
        existing_fields["nearest_landmark"] = loc["landmark"]

    combined = combine_required_fields(issues, rules, existing_fields=existing_fields, text=clean)
    missing_fields = list(combined.get("missing_fields") or [])
    provided_fields = {**existing_fields, **(combined.get("provided_fields") or {})}

    if missing_fields:
        reply = _format_missing_prompt(dept_names, list(combined.get("questions") or []), lang)
        return reply, {
            _PENDING_KEY: {
                "text": clean,
                "extraction": extraction,
                "provided_fields": provided_fields,
                "missing_fields": missing_fields,
            }
        }

    try:
        bundle = create_or_get_orchestrated_grievance(
            db,
            user=user,
            text=clean,
            extraction=extraction,
            existing_fields=provided_fields,
            source="whatsapp",
            lang=lang,
            use_llm=False,
        )
    except OrchestrationError as exc:
        logger.warning("WhatsApp multi-dept creation failed: %s", exc.message)
        return None
    reply = _format_created_reply(bundle, lang)
    return reply, {
        _PENDING_KEY: None,
        "ticket_id": bundle.get("ticket_id"),
        "grievance_type": bundle.get("grievance_type"),
        "screen": "multi_dept_submitted",
    }


def format_multi_dept_tracking(db: Session, ticket: Ticket) -> str | None:
    """Return a compact privacy-safe per-department progress summary for multi-dept tickets."""
    if getattr(ticket, "grievance_type", None) != "MULTI_DEPARTMENT":
        return None
    bundle = get_orchestration_bundle(db, ticket, actor_role="citizen", actor_dept_id=None)
    wos = list(bundle.get("work_orders") or [])
    if not wos:
        return None
    progress = int(bundle.get("progress_pct") or 0)
    orch_status = str(bundle.get("orchestration_status") or "").replace("_", " ").title()
    lines = [
        f"🧩 *Department Progress ({progress}% · {orch_status})*",
    ]
    for w in wos[:10]:
        st = str(w.get("status") or "READY").upper()
        task = str(w.get("task_type") or "TASK").replace("_", " ").title()
        dept = str(w.get("department") or "Department")
        extra = ""
        if st == "BLOCKED":
            waiters = [str(b.get("department") or "") for b in (w.get("waiting_for") or []) if isinstance(b, dict) and b.get("department")]
            if waiters:
                extra = f" — waiting for {', '.join(waiters)}"
        elif st == "VERIFIED":
            extra = " — verified"
        elif st == "PENDING_APPROVAL":
            extra = " — safety review"
        lines.append(f"{_status_icon(st)} *{dept}* ({task}): `{st}`{extra}")
    return "\n".join(lines)
