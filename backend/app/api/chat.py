"""Agent 1 Conversational Intake API Router: chat text/voice, draft patch/polish/confirm/cancel, and attachments."""

from __future__ import annotations

import random
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, StrictBool, model_validator
from app.core.mongo_orm import DuplicateRecordError, Session, func

from app.agents.intake import (
    cancel_draft,
    classify_intent_via_ai,
    confirm_draft_and_run_pipeline,
    create_manual_draft,
    manual_edit_and_polish_draft,
    patch_draft_by_instruction,
    polish_text_for_draft,
    process_intake_message,
    serialize_draft,
    skip_photo_for_draft,
)
from app.agents.intake.agent import prepare_conversational_stream
from app.core.streaming import SentenceChunker
from app.voice.operations import OperationConflictError, mark_committed, mark_failed, reserve_operation
from app.voice.turn.semantic_intent import classify_draft_turn
from app.agents.rag import index_attachment
from app.api.grievances import _serialize_ticket_for_caller
from app.core.audit import log_ai_audit, log_human_audit
from app.core.database import get_db
from app.core.llm import get_llm_client
from app.core.media import MediaValidationError, store_media_attachment
from app.services.civic_vision import analyze_civic_photo
from app.agents.intake.draft_commands import draft_command
from app.core.rbac import STAFF_ROLES, get_current_user
from app.db.models import Attachment, CategoryMaster, ChatSession, ChatSessionMessage, Draft, Ticket, User

router = APIRouter(prefix="/api", tags=["intake"])


class ChatMessageRequest(BaseModel):
    progress_id: str | None = Field(default=None, min_length=1, max_length=100)
    text: str = Field(min_length=1, max_length=1500)
    session_id: str | None = None
    draft_id: str | None = None
    language: str | None = None
    response_language: str | None = Field(default=None, max_length=16)
    verbatim_transcript: str | None = Field(default=None, max_length=1500)
    source_mode: str = Field(default="TEXT")
    intent: str | None = None
    intent_ms: int | None = None
    intent_reason: str | None = None
    voice_session_id: str | None = Field(default=None, max_length=64)
    utterance_id: str | None = Field(default=None, max_length=64)
    generation_id: int | None = Field(default=None, ge=0)
    operation_id: str | None = Field(default=None, max_length=128)
    expected_version: int | None = Field(default=None, ge=1)
    is_final: StrictBool | None = None

    @model_validator(mode="after")
    def reject_partial_speech(self):
        if self.source_mode.upper() == "VOICE":
            self.source_mode = "VOICE"
            if self.is_final is False:
                raise ValueError("Only final speech can enter the intake pipeline.")
        return self


class PatchDraftRequest(BaseModel):
    instruction: str = Field(min_length=1, max_length=800)


class DraftLocationFields(BaseModel):
    broad_location_taluka: str | None = Field(default=None, max_length=120)
    broad_location_locality: str | None = Field(default=None, max_length=160)
    latitude: float | None = Field(default=None, ge=-90, le=90, allow_inf_nan=False)
    longitude: float | None = Field(default=None, ge=-180, le=180, allow_inf_nan=False)

    @model_validator(mode="after")
    def validate_coordinates(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Provide latitude and longitude together.")
        return self


class ManualEditDraftRequest(DraftLocationFields):
    category_id: str | None = None
    category: str | None = None
    subcategory: str | None = None
    location: str | None = Field(default=None, max_length=255)
    ward: str | None = None
    urgency: str | None = None
    affected_households: int | str | None = None
    affected_scope: str | None = Field(default=None, max_length=120)
    description: str | None = None
    missing_details: list[str] | None = None


class ManualCreateDraftRequest(DraftLocationFields):
    category_id: str | None = None
    category: str | None = None
    subcategory: str | None = None
    location: str = Field(default="", max_length=255)
    ward: str | None = None
    urgency: str = Field(default="MEDIUM")
    affected_households: int | str | None = None
    affected_scope: str | None = Field(default=None, max_length=120)
    description: str = Field(min_length=1, max_length=1500)
    session_id: str | None = None
    language: str | None = None


class PolishDraftRequest(BaseModel):
    text: str | None = None
    language: str | None = None
    apply: bool = False


class ConfirmDraftRequest(BaseModel):
    operation_id: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9_.:-]{1,128}$")
    confirmed_by_citizen: StrictBool | None = None
    submit_anyway: bool = True
    expected_version: int | None = Field(default=None, ge=1)


def _ensure_chat_session(db: Session, user: User, requested_id: str | None) -> ChatSession:
    session_id = (requested_id or f"SES-{uuid.uuid4().hex[:16].upper()}").strip()
    if not session_id or len(session_id) > 64:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid chat session id.")
    session = db.get(ChatSession, session_id)
    if session is not None:
        if session.user_id != user.user_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this chat.")
        return session
    session = ChatSession(session_id=session_id, user_id=user.user_id)
    db.add(session)
    try:
        db.commit()
    except DuplicateRecordError:
        db.rollback()
        existing = db.get(ChatSession, session_id)
        if existing is None:
            raise
        if existing.user_id != user.user_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this chat.")
        return existing
    return session


def _persist_chat_turn(
    db: Session,
    *,
    session: ChatSession,
    user_text: str,
    source_mode: str,
    response: dict[str, Any],
) -> None:
    draft = response.get("draft") if isinstance(response.get("draft"), dict) else None
    reply = str(response.get("bot_message") or response.get("reply") or response.get("speak_text") or "").strip()
    user_text = user_text.strip()
    if not session.title and user_text:
        session.title = user_text[:180]
    session.updated_at = datetime.now(timezone.utc)
    db.add(ChatSessionMessage(
        message_id=f"MSG-{uuid.uuid4().hex}", session_id=session.session_id,
        sender="user", kind="text",
        content=user_text, metadata_json={"source_mode": source_mode},
    ))
    if reply:
        db.add(ChatSessionMessage(
            message_id=f"MSG-{uuid.uuid4().hex}", session_id=session.session_id,
            sender="assistant", kind="text", content=reply,
            metadata_json={
                "intent": response.get("intent"),
                "speak_text": response.get("speak_text"),
                "analysis": response.get("analysis"),
                "agent_steps": response.get("agent_steps"),
                "source_mode": source_mode,
            },
        ))
    if draft and draft.get("draft_id"):
        db.add(ChatSessionMessage(
            message_id=f"MSG-{uuid.uuid4().hex}", session_id=session.session_id,
            sender="assistant", kind="draft", content="",
            metadata_json={"draft_id": draft["draft_id"], "version": draft.get("version")},
        ))
    db.commit()


def _serialize_session(session: ChatSession, message_count: int) -> dict[str, Any]:
    return {
        "session_id": session.session_id,
        "title": session.title,
        "created_at": session.created_at.isoformat(),
        "updated_at": session.updated_at.isoformat(),
        "message_count": message_count,
    }


def _get_authorized_draft(db: Session, draft_id: str, user: User) -> Draft:
    draft = db.get(Draft, draft_id)
    if draft is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Draft '{draft_id}' not found.")
    if draft.user_id != user.user_id and user.role not in STAFF_ROLES:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this draft.")
    return draft


@router.post("/chat/intent")
def classify_chat_intent(
    body: ChatMessageRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Fast AI intent classification ('query' vs 'grievance') prior to heavy grievance UI."""
    try:
        return classify_intent_via_ai(
            db,
            user=user,
            text=body.text,
            session_id=body.session_id,
            draft_id=body.draft_id,
            language_hint=body.language,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.get("/chat/progress")
def chat_progress(
    progress_id: str = Query(min_length=1, max_length=100),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    from app.agents.intake.progress import snapshot

    return snapshot(user.user_id, progress_id)


def _draft_action(db: Session, user: User, session: ChatSession, body: ChatMessageRequest):
    draft_id = body.draft_id
    voice = body.source_mode == "VOICE"
    action = None if voice else draft_command(body.text)
    if action == "new_grievance":
        return {"intent": "draft_action", "draft_action": action, "action_draft_id": None}
    if not draft_id or (not voice and not action):
        return None
    draft = _get_authorized_draft(db, draft_id, user)
    if draft.session_id != session.session_id or draft.status in {"CANCELLED", "SUBMITTED", "CONFIRMED"}:
        raise HTTPException(status_code=409, detail="Please select an open draft in this chat.")
    if body.expected_version is not None and body.expected_version != draft.version:
        raise HTTPException(status_code=409, detail="Please review the current draft version.")
    if voice:
        decision = classify_draft_turn(body.text, body.language)
        if decision is None:
            # A legacy command must never enter the edit path on provider failure.
            if not draft_command(body.text):
                return None
        elif decision.action in {"none", "create_draft", "patch_draft"} and decision.intent in {"query", "grievance"}:
            return None
        # Without a verified echo-free playback route, even a confident model
        # cannot authorize a mutation. Keep the existing citizen controls.
        msg = "Please review the current draft and use its buttons to confirm any changes."
        return {
            "intent": "grievance", "is_grievance": True, "draft": serialize_draft(db, draft),
            "bot_message": msg, "speak_text": msg, "requires_confirmation": True,
            "analysis": {"intent": "grievance", "detected_language": draft.language},
            "agent_steps": [], "agent_emotion": "neutral",
        }
    if action == "polish":
        res = polish_text_for_draft(db, user=user, draft=draft, apply_to_draft=True)
        return {
            "intent": "grievance",
            "is_grievance": True,
            "draft": res["draft"],
            "bot_message": f"I polished draft {draft.draft_id} (v{res['draft']['version']}). Please review and say 'Submit grievance' to submit.",
            "speak_text": f"I polished your grievance description. Please review and say Submit grievance if it looks right.",
            "analysis": {"intent": "grievance", "detected_language": draft.language},
            "agent_steps": [],
            "agent_emotion": "happy",
        }
    if action == "review":
        serialized = serialize_draft(db, draft)
        msg = (
            f"Draft {draft.draft_id} (v{draft.version}): {draft.category} > {draft.subcategory}, Location: {draft.location or 'Missing'}. "
            + ("Say 'Submit grievance' to submit, or tell me what to change." if serialized.get("can_submit") else "Please provide the incident location before submitting.")
        )
        return {
            "intent": "grievance",
            "is_grievance": True,
            "draft": serialized,
            "bot_message": msg,
            "speak_text": msg,
            "analysis": {"intent": "grievance", "detected_language": draft.language},
            "agent_steps": [],
            "agent_emotion": "neutral",
        }
    return {"intent": "draft_action", "draft_action": action, "action_draft_id": draft_id, "action_draft_version": draft.version}


@router.post("/chat/message")
def chat_message(
    body: ChatMessageRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Process citizen text query or grievance into Q&A response or structured editable Draft."""
    try:
        src_mode = body.source_mode if body.source_mode in {"TEXT", "VOICE"} else "TEXT"
        session = _ensure_chat_session(db, user, body.session_id)
        response = _draft_action(db, user, session, body) or process_intake_message(
            db,
            user=user,
            text=body.text,
            session_id=session.session_id,
            draft_id=body.draft_id,
            language_hint=body.language,
            response_language=body.response_language,
            verbatim_transcript=body.verbatim_transcript,
            source_mode=src_mode,
            intent_hint=body.intent,
            intent_ms=body.intent_ms,
            intent_reason=body.intent_reason,
            progress_id=body.progress_id,
        )
        _persist_chat_turn(
            db, session=session, user_text=body.text,
            source_mode=src_mode,
            response=response,
        )
        response["session_id"] = session.session_id
        return response
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.post("/chat/stream")
def chat_stream(
    body: ChatMessageRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Real-time NDJSON streaming endpoint for conversational AI replies ONLY.

    Grievance draft generation and open-draft updates are NEVER streamed as prose;
    they execute the full existing 6-agent pipeline and return a single `final` frame.
    """
    import json

    def _ndjson(obj: dict[str, Any]) -> str:
        return json.dumps(obj, ensure_ascii=False) + "\n"

    session = _ensure_chat_session(db, user, body.session_id)
    src_mode = body.source_mode if body.source_mode in {"TEXT", "VOICE"} else "TEXT"

    # Draft actions, open drafts, and explicit grievance turns stay strictly on the 6-agent path.
    draft_action = _draft_action(db, user, session, body)
    # Check BOTH explicit draft_id AND any open draft in this session so follow-up
    # voice details are NEVER misrouted to prose Q&A streaming.
    has_open_draft = False
    if body.draft_id:
        d_row = db.get(Draft, body.draft_id)
        if d_row is not None and d_row.user_id == user.user_id and d_row.status not in {"CANCELLED", "SUBMITTED", "CONFIRMED"}:
            has_open_draft = True
    if not has_open_draft:
        sess_draft = (
            db.query(Draft)
            .filter(
                Draft.user_id == user.user_id,
                Draft.session_id == session.session_id,
                Draft.status.notin_(["CANCELLED", "SUBMITTED", "CONFIRMED"]),
            )
            .order_by(Draft.updated_at.desc())
            .first()
        )
        if sess_draft is not None:
            has_open_draft = True

    intent_hint = (body.intent or "").strip().lower()
    is_query_turn = False
    if not draft_action and not has_open_draft and intent_hint != "grievance":
        if intent_hint == "query":
            is_query_turn = True
        else:
            cls = classify_intent_via_ai(
                db,
                user=user,
                text=body.text,
                session_id=session.session_id,
                draft_id=body.draft_id,
                language_hint=body.language,
            )
            is_query_turn = str(cls.get("intent") or "").strip().lower() == "query"

    if not is_query_turn:
        response = draft_action or process_intake_message(
            db,
            user=user,
            text=body.text,
            session_id=session.session_id,
            draft_id=body.draft_id,
            language_hint=body.language,
            response_language=body.response_language,
            verbatim_transcript=body.verbatim_transcript,
            source_mode=src_mode,
            intent_hint="grievance" if not draft_action and not has_open_draft else body.intent,
            intent_ms=body.intent_ms,
            intent_reason=body.intent_reason,
            progress_id=body.progress_id,
        )
        _persist_chat_turn(db, session=session, user_text=body.text, source_mode=src_mode, response=response)
        response["session_id"] = session.session_id
        return StreamingResponse(
            iter([_ndjson({"type": "final", "data": response})]),
            media_type="application/x-ndjson",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    ctx = prepare_conversational_stream(
        db,
        user=user,
        text=body.text,
        session_id=session.session_id,
        language_hint=body.language,
        response_language=body.response_language,
        source_mode=src_mode,
    )
    reply_lang = ctx["reply_language"]
    det_lang = ctx["detected_language"]
    sess_id = session.session_id
    user_id = user.user_id
    db.commit()

    def _event_gen():
        t0 = time.perf_counter()
        chunker = SentenceChunker()
        parts: list[str] = []
        delta_seq = 0
        sent_seq = 0
        used_model = "stream"
        yield _ndjson({
            "type": "start",
            "session_id": sess_id,
            "intent": "query",
            "language": reply_lang,
            "detected_language": det_lang,
        })
        llm = get_llm_client("intake")
        stream_error: str | None = None
        if hasattr(llm, "stream_text_events"):
            event_iter = llm.stream_text_events(
                ctx["system_prompt"],
                ctx.get("user_prompt") or ctx["cleaned_text"],
                temperature=0.25,
                max_tokens=320,
                fallback_text_fn=ctx["fallback_text_fn"],
            )
            completed = False
            try:
                for kind, payload, model_name in event_iter:
                    if kind == "delta":
                        if not payload:
                            continue
                        used_model = model_name
                        payload, sentences = chunker.push_visible(payload)
                        if not payload:
                            continue
                        parts.append(payload)
                        delta_seq += 1
                        yield _ndjson({"type": "delta", "seq": delta_seq, "text": payload})
                        for seg in sentences:
                            sent_seq += 1
                            yield _ndjson({
                                "type": "sentence",
                                "seq": sent_seq,
                                "text": seg,
                                "language": reply_lang,
                            })
                    elif kind == "error":
                        used_model = model_name or used_model
                        stream_error = "provider_stream_error"
                        break
                    elif kind == "done":
                        completed = True
                        break
            except Exception:
                stream_error = "provider_stream_error"
            finally:
                close = getattr(event_iter, "close", None)
                if callable(close):
                    close()
            if not completed and stream_error is None:
                stream_error = "incomplete_stream"
        else:
            for delta, model_name in llm.stream_text(
                ctx["system_prompt"],
                ctx.get("user_prompt") or ctx["cleaned_text"],
                temperature=0.25,
                max_tokens=320,
                fallback_text_fn=ctx["fallback_text_fn"],
            ):
                if not delta:
                    continue
                used_model = model_name
                delta, sentences = chunker.push_visible(delta)
                if not delta:
                    continue
                parts.append(delta)
                delta_seq += 1
                yield _ndjson({"type": "delta", "seq": delta_seq, "text": delta})
                for seg in sentences:
                    sent_seq += 1
                    yield _ndjson({
                        "type": "sentence",
                        "seq": sent_seq,
                        "text": seg,
                        "language": reply_lang,
                    })

        if stream_error is not None:
            elapsed_ms = int((time.perf_counter() - t0) * 1000)
            yield _ndjson({
                "type": "error",
                "session_id": sess_id,
                "error": stream_error,
                "partial": bool(parts),
                "incomplete": True,
                "sentence_count": sent_seq,
                "elapsed_ms": elapsed_ms,
                "model": used_model,
            })
            return

        trailing = chunker.finish_visible()
        if trailing:
            parts.append(trailing)
            delta_seq += 1
            yield _ndjson({"type": "delta", "seq": delta_seq, "text": trailing})
        for tail in chunker.flush():
            sent_seq += 1
            yield _ndjson({
                "type": "sentence",
                "seq": sent_seq,
                "text": tail,
                "language": reply_lang,
            })

        full_text = "".join(parts).strip()
        if not full_text:
            full_text = ctx["fallback_text_fn"]()
            sent_seq += 1
            yield _ndjson({"type": "delta", "seq": delta_seq + 1, "text": full_text})
            yield _ndjson({"type": "sentence", "seq": sent_seq, "text": full_text, "language": reply_lang})

        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        response = {
            "session_id": sess_id,
            "intent": "query",
            "reply": full_text,
            "bot_message": full_text,
            "speak_text": full_text,
            "agent_emotion": "happy" if ctx["ticket_count"] else "neutral",
            "streamed": True,
            "incomplete": False,
            "sentence_count": sent_seq,
            "elapsed_ms": elapsed_ms,
            "model": used_model,
            "analysis": {
                "intent": "query",
                "detected_language": det_lang,
                "detected_speech_language": det_lang,
                "confirmed_speech_language": det_lang,
                "response_language": reply_lang,
                "model": used_model,
            },
        }
        # Persist once on its own short session so DB connections never stay pinned during streaming.
        from app.core.database import get_session_factory
        with get_session_factory()() as write_db:
            w_sess = write_db.get(ChatSession, sess_id)
            if w_sess is not None and w_sess.user_id == user_id:
                _persist_chat_turn(write_db, session=w_sess, user_text=body.text, source_mode=src_mode, response=response)
        yield _ndjson({"type": "done", "data": response})

    return StreamingResponse(
        _event_gen(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/chat/sessions")
def list_chat_sessions(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    known_ids = set(db.mongo_db[ChatSession.__collection__].distinct("session_id", {"user_id": user.user_id}))
    legacy_drafts = (
        db.query(Draft)
        .filter(Draft.user_id == user.user_id, Draft.session_id.notin_(list(known_ids)))
        .order_by(Draft.updated_at.desc())
        .all()
    )
    for draft in legacy_drafts:
        if draft.session_id in known_ids:
            continue
        db.add(ChatSession(
            session_id=draft.session_id,
            user_id=user.user_id,
            title=(draft.description or "")[:180],
            created_at=draft.created_at,
            updated_at=draft.updated_at,
        ))
        known_ids.add(draft.session_id)
    if legacy_drafts:
        db.commit()
    rows = (
        db.query(ChatSession)
        .filter(ChatSession.user_id == user.user_id)
        .order_by(ChatSession.updated_at.desc())
        .limit(50)
        .all()
    )
    session_ids = [row.session_id for row in rows]
    counts: dict[str, int] = {sid: 0 for sid in session_ids}
    if session_ids:
        grouped = db.mongo_db[ChatSessionMessage.__collection__].aggregate([
            {"$match": {"session_id": {"$in": session_ids}}},
            {"$group": {"_id": "$session_id", "count": {"$sum": 1}}},
        ])
        counts.update((row["_id"], row["count"]) for row in grouped)
    return {"sessions": [_serialize_session(row, counts.get(row.session_id, 0)) for row in rows]}


@router.get("/chat/sessions/{session_id}")
def get_chat_session(
    session_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    session = db.get(ChatSession, session_id)
    if session is None or session.user_id != user.user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found.")
    messages = (
        db.query(ChatSessionMessage)
        .filter(ChatSessionMessage.session_id == session_id)
        .order_by(ChatSessionMessage.created_at.asc(), ChatSessionMessage.message_id.asc())
        .all()
    )
    drafts = (
        db.query(Draft)
        .filter(Draft.session_id == session_id, Draft.user_id == user.user_id)
        .order_by(Draft.created_at.asc())
        .all()
    )
    ticket_ids = [
        str((m.metadata_json or {}).get("ticket_id") or m.content or "").strip()
        for m in messages
        if m.kind == "ticket"
    ]
    live_tickets_by_id: dict[str, dict[str, Any]] = {}
    if ticket_ids:
        for t_row in db.query(Ticket).filter(Ticket.ticket_id.in_(ticket_ids)).all():
            if t_row.user_id == user.user_id or user.role in STAFF_ROLES:
                live_tickets_by_id[t_row.ticket_id] = _serialize_ticket_for_caller(
                    t_row, user.role, user.user_id, db=db
                )

    return {
        "session": _serialize_session(session, len(messages)),
        "messages": [
            {
                "id": message.message_id,
                "sender": message.sender,
                "kind": message.kind,
                "text": message.content,
                "metadata": message.metadata_json or {},
                **(
                    {"live_ticket": live_tickets_by_id[str((message.metadata_json or {}).get("ticket_id") or message.content or "").strip()]}
                    if message.kind == "ticket"
                    and str((message.metadata_json or {}).get("ticket_id") or message.content or "").strip()
                    in live_tickets_by_id
                    else {}
                ),
                "created_at": message.created_at.isoformat(),
            }
            for message in messages
        ],
        "drafts": [serialize_draft(db, draft) for draft in drafts],
    }


@router.post("/drafts/manual", status_code=status.HTTP_201_CREATED)
def create_draft_manual(
    body: ManualCreateDraftRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Create a structured grievance Draft directly from manual form submission with AI verification."""
    try:
        session = _ensure_chat_session(db, user, body.session_id)
        response = create_manual_draft(
            db,
            user=user,
            category_id=body.category_id,
            category=body.category,
            subcategory=body.subcategory,
            location=body.location,
            broad_location_taluka=body.broad_location_taluka,
            broad_location_locality=body.broad_location_locality,
            latitude=body.latitude,
            longitude=body.longitude,
            ward=body.ward,
            urgency=body.urgency,
            affected_households=body.affected_households,
            affected_scope=body.affected_scope,
            description=body.description,
            session_id=session.session_id,
            language_hint=body.language,
        )
        _persist_chat_turn(
            db, session=session, user_text=body.description,
            source_mode="TEXT", response=response,
        )
        response["session_id"] = session.session_id
        return response
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.get("/drafts")
def list_drafts(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """List drafts belonging to current citizen (or all for admin)."""
    q = db.query(Draft)
    if user.role not in STAFF_ROLES:
        q = q.filter(Draft.user_id == user.user_id)
    rows = q.order_by(Draft.updated_at.desc()).limit(50).all()
    return {"drafts": [serialize_draft(db, d) for d in rows], "total": len(rows)}


@router.get("/drafts/{draft_id}")
def get_draft(
    draft_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Fetch a single draft with version history and attachments."""
    draft = _get_authorized_draft(db, draft_id, user)
    return {"draft": serialize_draft(db, draft)}


@router.post("/drafts/{draft_id}/patch")
def patch_draft(
    draft_id: str,
    body: PatchDraftRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Modify specific fields on an open draft via natural language chat instruction."""
    draft = _get_authorized_draft(db, draft_id, user)
    try:
        session = _ensure_chat_session(db, user, draft.session_id)
        response = patch_draft_by_instruction(db, user=user, draft=draft, instruction=body.instruction)
        _persist_chat_turn(
            db, session=session, user_text=body.instruction,
            source_mode="TEXT", response=response,
        )
        return response
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.put("/drafts/{draft_id}")
def edit_draft_manual(
    draft_id: str,
    body: ManualEditDraftRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Save manual edit form changes and return Polish Agent before/after suggestion."""
    draft = _get_authorized_draft(db, draft_id, user)
    try:
        return manual_edit_and_polish_draft(
            db,
            user=user,
            draft=draft,
            updates=body.model_dump(exclude_none=True),
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.post("/drafts/{draft_id}/polish")
def polish_draft_endpoint(
    draft_id: str,
    body: PolishDraftRequest | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """On-demand Polish Agent: improve grammar/clarity while preserving citizen's language and facts."""
    draft = _get_authorized_draft(db, draft_id, user)
    req = body or PolishDraftRequest()
    return polish_text_for_draft(
        db,
        user=user,
        draft=draft,
        text=req.text,
        language=req.language,
        apply_to_draft=req.apply,
    )


@router.post("/drafts/{draft_id}/confirm")
def confirm_draft_endpoint(
    draft_id: str,
    body: ConfirmDraftRequest | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Citizen Confirm Gate: converts DRF-... into GRV-... and executes all 6 cooperative agents."""
    draft = _get_authorized_draft(db, draft_id, user)
    req = body or ConfirmDraftRequest()
    oid = req.operation_id
    if req.confirmed_by_citizen is False or (oid and (not req.confirmed_by_citizen or not req.expected_version)):
        raise HTTPException(422, "Confirm the reviewed draft version before submitting.")
    if oid:
        try:
            reservation = reserve_operation(
                user.user_id, oid, operation_type="confirm_draft", draft_version=req.expected_version,
                payload={"draft_id": draft_id, "submit_anyway": req.submit_anyway},
            )
        except OperationConflictError as exc:
            raise HTTPException(409, "This confirmation belongs to another draft or version.") from exc
        except RuntimeError as exc:
            raise HTTPException(503, "Confirmation storage unavailable.") from exc
        if reservation["is_duplicate"]:
            # Reconcile a lost response even if the worker stopped after the ticket commit.
            ticket = db.query(Ticket).filter(Ticket.draft_id == draft_id, Ticket.user_id == user.user_id).first()
            if ticket is None:
                raise HTTPException(409, "Confirmation pending or failed. Refresh the draft before retrying.")
            mark_committed(user.user_id, oid, result={"ticket_id": ticket.ticket_id})
            return {
                "already_submitted": True, "ticket_id": ticket.ticket_id, "department": ticket.department,
                "status": ticket.status, "trace_id": ticket.trace_id,
                "ticket": _serialize_ticket_for_caller(ticket, user.role, user.user_id, db=db),
            }
    try:
        response = confirm_draft_and_run_pipeline(
            db,
            user=user,
            draft=draft,
            submit_anyway=req.submit_anyway,
            expected_version=req.expected_version,
        )
        session_id = draft.session_id
        session = _ensure_chat_session(db, user, session_id)
        ticket_id = str(response.get("ticket_id") or "").strip()
        if oid and ticket_id:
            mark_committed(user.user_id, oid, result={"ticket_id": ticket_id})
        existing_ticket_msg = (
            db.query(ChatSessionMessage)
            .filter(
                ChatSessionMessage.session_id == session.session_id,
                ChatSessionMessage.kind == "ticket",
                ChatSessionMessage.content == ticket_id,
            )
            .first()
        )
        if existing_ticket_msg is None and ticket_id:
            db.add(ChatSessionMessage(
                message_id=f"MSG-{uuid.uuid4().hex}", session_id=session.session_id,
                sender="assistant", kind="ticket", content=ticket_id,
                metadata_json={
                    "ticket_id": ticket_id,
                    "status": response.get("status"),
                    "department": response.get("department"),
                },
            ))
            session.updated_at = datetime.now(timezone.utc)
            db.commit()
        return response
    except PermissionError as exc:
        if oid:
            mark_failed(user.user_id, oid, error_code="confirmation_rejected")
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        if oid:
            mark_failed(user.user_id, oid, error_code="confirmation_rejected")
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.post("/drafts/{draft_id}/skip-photo")
def skip_draft_photo_endpoint(
    draft_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Allow citizen to continue without optional photo evidence cleanly."""
    draft = _get_authorized_draft(db, draft_id, user)
    try:
        return {"ok": True, "draft": skip_photo_for_draft(db, user=user, draft=draft)}
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.post("/drafts/{draft_id}/cancel")
def cancel_draft_endpoint(
    draft_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Mark draft CANCELLED without deleting (audit integrity)."""
    draft = _get_authorized_draft(db, draft_id, user)
    try:
        response = {"draft": cancel_draft(db, user=user, draft=draft)}
        session = _ensure_chat_session(db, user, draft.session_id)
        db.add(ChatSessionMessage(
            message_id=f"MSG-{uuid.uuid4().hex}", session_id=session.session_id,
            sender="system", kind="text", content=f"Draft {draft.draft_id} cancelled.",
            metadata_json={"draft_id": draft.draft_id, "status": "CANCELLED"},
        ))
        session.updated_at = datetime.now(timezone.utc)
        db.commit()
        return response
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.post("/drafts/{draft_id}/attachments", status_code=status.HTTP_201_CREATED)
async def attach_draft_photo(
    draft_id: str,
    file: UploadFile = File(...),
    analyse: bool = Query(default=True),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Attach optional photo evidence (max 3 per draft, EXIF stripped, optional unverified AI note)."""
    draft = _get_authorized_draft(db, draft_id, user)
    existing_cnt = db.query(Attachment).filter(Attachment.draft_id == draft.draft_id).count()
    if existing_cnt >= 3:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Maximum 3 photos per draft.")

    raw_bytes = await file.read()
    try:
        stored = store_media_attachment(
            db,
            raw_bytes=raw_bytes,
            original_filename=file.filename or "evidence.jpg",
            content_type=file.content_type,
            uploaded_by=user.user_id,
            draft_id=draft.draft_id,
            commit=False,
        )
    except MediaValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    att = db.get(Attachment, stored["att_id"])
    ai_note: dict[str, Any] | None = None
    if analyse and att is not None:
        ai_note = analyze_civic_photo(
            db,
            att,
            draft_context=draft.description_en or draft.description,
            original_image_bytes=raw_bytes,
            location_context={
                "location_id": str(draft.location_id or ""),
                "taluka": str(draft.broad_location_taluka or ""),
                "locality": str(draft.broad_location_locality or ""),
            },
        )
        att.vision_note_json = ai_note
        att.contains_faces = bool((att.privacy_redaction_json or {}).get("faces_blurred")) or bool(
            ai_note.get("contains_faces", False)
        )
        log_ai_audit(
            db,
            agent="intake",
            model=str(ai_note.get("model") or "vision-fallback"),
            confidence=float(ai_note.get("confidence", 0.5)),
            reasoning=f"AI photo note (unverified) for {att.att_id}: {ai_note.get('observation')}",
            action="IMAGE_ANALYSED",
            output_ref=f"attachments/{att.att_id}",
            trace_id=draft.trace_id,
        )
        index_attachment(
            db,
            att,
            category=draft.category or "",
            subcategory=draft.subcategory or "",
            restricted=bool(draft.is_possibly_sensitive),
            trace_id=draft.trace_id,
        )

    # Clear optional photo prompt from missing_details
    missing = [m for m in (draft.missing_details_json or []) if m != "photo_optional"]
    draft.missing_details_json = missing
    log_human_audit(
        db,
        actor="CITIZEN",
        actor_id=user.user_id,
        action="IMAGE_ATTACHED",
        reasoning=f"Attached photo {stored['att_id']} to draft {draft.draft_id}.",
        output_ref=f"attachments/{stored['att_id']}",
        trace_id=draft.trace_id,
        commit=True,
    )
    return {"attachment": {**stored, "ai_note": ai_note}, "draft": serialize_draft(db, draft)}


@router.delete("/drafts/{draft_id}/attachments/{att_id}")
def remove_draft_photo(
    draft_id: str,
    att_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Detach a photo from an open draft (audit logged)."""
    draft = _get_authorized_draft(db, draft_id, user)
    att = db.get(Attachment, att_id)
    if att is None or att.draft_id != draft.draft_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attachment not found on draft.")
    att.draft_id = None
    log_human_audit(
        db,
        actor="CITIZEN",
        actor_id=user.user_id,
        action="IMAGE_REMOVED",
        reasoning=f"Removed photo {att_id} from draft {draft.draft_id}.",
        output_ref=f"attachments/{att_id}",
        trace_id=draft.trace_id,
        commit=True,
    )
    return {"ok": True, "draft": serialize_draft(db, draft)}
