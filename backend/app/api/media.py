"""Media evidence upload (auth, size-cap, EXIF strip, Cloudinary/local fallback) and protected download."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from app.core.mongo_orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.media import MediaValidationError, resolve_local_media_path, store_media_attachment
from app.core.rbac import SENSITIVE_ROLES, STAFF_ROLES, get_current_user
from app.db.models import Attachment, Draft, Ticket, User, WorkOrder

router = APIRouter(prefix="/api/media", tags=["media"])


def _authorize_ticket_access(ticket: Ticket, user: User) -> None:
    if ticket.user_id == user.user_id:
        return
    if ticket.restricted or ticket.sensitive or ticket.identity_hiding:
        if user.role in SENSITIVE_ROLES:
            return
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Restricted attachment access denied.")
    if user.role in STAFF_ROLES:
        return
    if user.role == "department" and user.department_id and user.department_id == ticket.department_id:
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to access this ticket's media.")


def _authorize_draft_access(draft: Draft, user: User) -> None:
    if draft.user_id == user.user_id:
        return
    if draft.is_possibly_sensitive:
        if user.role in SENSITIVE_ROLES:
            return
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Restricted draft media access denied.")
    if user.role in STAFF_ROLES:
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to access this draft's media.")


def _authorize_work_order_access(db: Session, wo: WorkOrder, user: User) -> None:
    ticket = db.get(Ticket, wo.ticket_id) if wo.ticket_id else None
    if ticket is not None and (ticket.restricted or ticket.sensitive or ticket.identity_hiding):
        if ticket.user_id != user.user_id and user.role not in SENSITIVE_ROLES:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Restricted attachment access denied.")
    if user.role in STAFF_ROLES:
        return
    if user.role == "department" and user.department_id and user.department_id == wo.department_id:
        return
    if ticket is not None and ticket.user_id == user.user_id:
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Not authorized to access this work order's media.",
    )


def _authorize_targets(
    db: Session,
    user: User,
    *,
    draft_id: str | None = None,
    ticket_id: str | None = None,
    work_order_id: str | None = None,
) -> None:
    if draft_id:
        draft = db.get(Draft, draft_id)
        if draft is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Draft not found.")
        _authorize_draft_access(draft, user)
    if ticket_id:
        ticket = db.get(Ticket, ticket_id)
        if ticket is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
        _authorize_ticket_access(ticket, user)
    if work_order_id:
        wo = db.get(WorkOrder, work_order_id)
        if wo is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Work order not found.")
        _authorize_work_order_access(db, wo, user)


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_media(
    file: UploadFile = File(...),
    draft_id: str | None = Form(default=None),
    ticket_id: str | None = Form(default=None),
    work_order_id: str | None = Form(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Validate uploaded image, enforce auth & size cap, strip EXIF, and persist attachment."""
    _authorize_targets(db, user, draft_id=draft_id, ticket_id=ticket_id, work_order_id=work_order_id)
    max_bytes = get_settings().max_upload_bytes
    raw_bytes = await file.read(max_bytes + 1)
    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Image exceeds max size of {max_bytes // (1024 * 1024)} MB.",
        )
    try:
        result = store_media_attachment(
            db,
            raw_bytes=raw_bytes,
            original_filename=file.filename or "evidence.jpg",
            content_type=file.content_type,
            uploaded_by=user.user_id,
            draft_id=draft_id,
            ticket_id=ticket_id,
            work_order_id=work_order_id,
            commit=True,
        )
    except MediaValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return result


@router.get("/file/{filename}")
def get_media_file(
    filename: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Serve stored local evidence image or thumbnail only to authorized callers."""
    try:
        path = resolve_local_media_path(filename)
    except MediaValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    att = (
        db.query(Attachment)
        .filter(
            (Attachment.filename == filename)
            | (Attachment.thumbnail_uri == f"/api/media/file/{filename}")
        )
        .first()
    )
    if att is None:
        if user.role not in SENSITIVE_ROLES:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to access this file.")
        return FileResponse(path=str(path))

    if att.ticket_id or att.work_order_id or att.draft_id:
        _authorize_targets(
            db,
            user,
            draft_id=att.draft_id,
            ticket_id=att.ticket_id,
            work_order_id=att.work_order_id,
        )
    elif att.uploaded_by != user.user_id and user.role not in STAFF_ROLES:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to access this file.")

    return FileResponse(path=str(path))
