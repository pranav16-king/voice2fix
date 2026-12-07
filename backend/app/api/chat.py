"""Agent 1 Conversational Intake API Router: chat text/voice, draft patch/polish/confirm/cancel, and attachments."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.intake import (
    cancel_draft,
    confirm_draft_and_run_pipeline,
    manual_edit_and_polish_draft,
    patch_draft_by_instruction,
    polish_text_for_draft,
    process_intake_message,
    serialize_draft,
)
from app.agents.rag import index_attachment
from app.core.audit import log_ai_audit, log_human_audit
from app.core.database import get_db
from app.core.llm import get_llm_client
from app.core.media import MediaValidationError, store_media_attachment
from app.core.rbac import STAFF_ROLES, get_current_user
from app.db.models import Attachment, CategoryMaster, Draft, User

router = APIRouter(prefix="/api", tags=["intake"])


class ChatMessageRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1500)
    session_id: str | None = None
    draft_id: str | None = None
    language: str | None = None
    source_mode: str = Field(default="TEXT")


class PatchDraftRequest(BaseModel):
    instruction: str = Field(min_length=1, max_length=800)


class ManualEditDraftRequest(BaseModel):
    category_id: str | None = None
    category: str | None = None
    subcategory: str | None = None
    location: str | None = None
    urgency: str | None = None
    description: str | None = None


class PolishDraftRequest(BaseModel):
    text: str | None = None
    language: str | None = None


class ConfirmDraftRequest(BaseModel):
    submit_anyway: bool = True


def _get_authorized_draft(db: Session, draft_id: str, user: User) -> Draft:
    draft = db.get(Draft, draft_id)
    if draft is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Draft '{draft_id}' not found.")
    if draft.user_id != user.user_id and user.role not in STAFF_ROLES:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this draft.")
    return draft


@router.post("/chat/message")
def chat_message(
    body: ChatMessageRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Process citizen text grievance into a structured, editable Draft (never creates ticket directly)."""
    try:
        return process_intake_message(
            db,
            user=user,
            text=body.text,
            session_id=body.session_id,
            draft_id=body.draft_id,
            language_hint=body.language,
            source_mode=body.source_mode if body.source_mode in {"TEXT", "VOICE"} else "TEXT",
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.post("/chat/voice")
async def chat_voice(
    file: UploadFile = File(...),
    session_id: str | None = Form(default=None),
    draft_id: str | None = Form(default=None),
    language_hint: str | None = Form(default=None),
    transcript_hint: str | None = Form(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Transcribe citizen voice complaint (Groq Whisper / Gemini / fallback) and generate Draft."""
    audio_bytes = await file.read()
    llm = get_llm_client("intake")
    try:
        stt = llm.transcribe_audio(
            audio_bytes,
            filename=file.filename or "voice.webm",
            content_type=file.content_type or "audio/webm",
            language_hint=language_hint or user.preferred_language,
            fallback_transcript=transcript_hint,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    res = process_intake_message(
        db,
        user=user,
        text=stt["transcript"],
        session_id=session_id,
        draft_id=draft_id,
        language_hint=stt.get("language") or language_hint,
        source_mode="VOICE",
        stt_info=stt,
    )
    res["transcript"] = stt["transcript"]
    res["stt"] = stt
    return res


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
        return patch_draft_by_instruction(db, user=user, draft=draft, instruction=body.instruction)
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
    return polish_text_for_draft(db, user=user, draft=draft, text=req.text, language=req.language)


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
    try:
        return confirm_draft_and_run_pipeline(
            db,
            user=user,
            draft=draft,
            submit_anyway=req.submit_anyway,
        )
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
        return {"draft": cancel_draft(db, user=user, draft=draft)}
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
        cats = [
            {"category": c.category, "subcategory": c.subcategory}
            for c in db.query(CategoryMaster).all()
        ]
        ai_note = get_llm_client().analyze_image(
            raw_bytes,
            content_type=stored["content_type"],
            draft_context=draft.description_en or draft.description,
            mode="intake",
            categories=cats,
        )
        att.vision_note_json = ai_note
        att.contains_faces = bool(ai_note.get("contains_faces", False))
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
