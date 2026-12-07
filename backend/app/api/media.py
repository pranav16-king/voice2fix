"""Media evidence upload (EXIF strip + thumbnail + Cloudinary/local fallback) and file serving."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.media import MediaValidationError, resolve_local_media_path, store_media_attachment
from app.core.rbac import get_optional_user
from app.db.models import User

router = APIRouter(prefix="/api/media", tags=["media"])


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_media(
    file: UploadFile = File(...),
    draft_id: str | None = Form(default=None),
    ticket_id: str | None = Form(default=None),
    work_order_id: str | None = Form(default=None),
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Validate uploaded image, strip EXIF, generate thumbnail, and upload to Cloudinary or local storage."""
    raw_bytes = await file.read()
    try:
        result = store_media_attachment(
            db,
            raw_bytes=raw_bytes,
            original_filename=file.filename or "evidence.jpg",
            content_type=file.content_type,
            uploaded_by=user.user_id if user else None,
            draft_id=draft_id,
            ticket_id=ticket_id,
            work_order_id=work_order_id,
            commit=True,
        )
    except MediaValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return result


@router.get("/file/{filename}")
def get_media_file(filename: str) -> FileResponse:
    """Serve stored local evidence image or thumbnail safely."""
    try:
        path = resolve_local_media_path(filename)
    except MediaValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return FileResponse(path=str(path))
