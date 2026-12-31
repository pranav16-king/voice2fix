"""Image evidence validation, EXIF stripping, thumbnail generation (Pillow), and Cloudinary/local storage."""

from __future__ import annotations

import hashlib
import io
import logging
import uuid
from functools import lru_cache
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import get_settings
from app.services import evidence_storage
from app.core.mongo_orm import Session
from app.db.models import Attachment

logger = logging.getLogger(__name__)

ALLOWED_IMAGE_CONTENT_TYPES: dict[str, tuple[str, str]] = {
    "image/jpeg": ("JPEG", "jpg"),
    "image/jpg": ("JPEG", "jpg"),
    "image/png": ("PNG", "png"),
    "image/webp": ("WEBP", "webp"),
}


class MediaValidationError(ValueError):
    """Raised when uploaded media fails format, integrity, or size validation."""


@lru_cache(maxsize=2)
def _privacy_cascade(name: str) -> cv2.CascadeClassifier | None:
    path = Path(cv2.data.haarcascades) / name
    classifier = cv2.CascadeClassifier(str(path))
    return None if classifier.empty() else classifier


def _redact_identity_regions(image: Image.Image) -> tuple[Image.Image, dict[str, Any]]:
    """Blur detected faces and vehicle plates in the public image copy."""
    rgb = np.asarray(image.convert("RGB"), dtype=np.uint8).copy()
    height, width = rgb.shape[:2]
    scale = min(1.0, 1600.0 / max(width, height))
    scan = cv2.resize(rgb, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else rgb
    gray = cv2.cvtColor(scan, cv2.COLOR_RGB2GRAY)
    faces: list[tuple[int, int, int, int]] = []
    plates: list[tuple[int, int, int, int]] = []
    missing: list[str] = []
    for name, cascade_file, target in (
        ("faces", "haarcascade_frontalface_default.xml", faces),
        ("plates", "haarcascade_russian_plate_number.xml", plates),
    ):
        cascade = _privacy_cascade(cascade_file)
        if cascade is None:
            missing.append(name)
            continue
        min_size = (24, 24) if name == "faces" else (48, 16)
        found = cascade.detectMultiScale(gray, scaleFactor=1.12, minNeighbors=5 if name == "faces" else 3, minSize=min_size)
        for x, y, w, h in found:
            pad_x, pad_y = int(w * 0.12), int(h * 0.12)
            x0, y0 = max(0, int((x - pad_x) / scale)), max(0, int((y - pad_y) / scale))
            x1, y1 = min(width, int((x + w + pad_x) / scale)), min(height, int((y + h + pad_y) / scale))
            target.append((x0, y0, x1 - x0, y1 - y0))
    for x, y, w, h in faces + plates:
        if w <= 0 or h <= 0:
            continue
        kernel = max(9, min(51, (min(w, h) // 2) | 1))
        rgb[y:y + h, x:x + w] = cv2.GaussianBlur(rgb[y:y + h, x:x + w], (kernel, kernel), 0)
    status = "PARTIAL" if missing else "BLURRED" if faces or plates else "SCANNED_NO_MATCH"
    return Image.fromarray(rgb, mode="RGB"), {
        "status": status, "method": "opencv-haar", "faces_blurred": len(faces),
        "plates_blurred": len(plates), "detectors_unavailable": missing,
        "note": "Automatic detection can miss faces or plates; review before public release.",
    }


def process_and_strip_image(
    raw_bytes: bytes,
    *,
    content_type: str | None = None,
    max_bytes: int | None = None,
    thumb_max_size: tuple[int, int] = (400, 400),
) -> dict[str, Any]:
    """Validate an image, orient pixels, strip ALL EXIF/metadata, and generate a thumbnail."""
    settings = get_settings()
    limit = max_bytes or settings.max_upload_bytes
    if not raw_bytes:
        raise MediaValidationError("Uploaded image file is empty.")
    if len(raw_bytes) > limit:
        raise MediaValidationError(f"Image exceeds max size of {limit // (1024 * 1024)} MB.")

    normalized_ct = (content_type or "").split(";")[0].strip().lower()
    if normalized_ct and normalized_ct not in ALLOWED_IMAGE_CONTENT_TYPES:
        raise MediaValidationError(f"Unsupported image type '{normalized_ct}'. Allowed: JPEG, PNG, WEBP.")

    try:
        with Image.open(io.BytesIO(raw_bytes)) as probe:
            probe.verify()
        with Image.open(io.BytesIO(raw_bytes)) as img:
            fmt_upper = (img.format or "").upper()
            if fmt_upper not in {"JPEG", "PNG", "WEBP"}:
                raise MediaValidationError(f"Unsupported decoded image format '{fmt_upper}'.")
            oriented = ImageOps.exif_transpose(img)
            oriented, privacy_redaction = _redact_identity_regions(oriented)
            if fmt_upper == "JPEG" and oriented.mode not in ("RGB", "L"):
                oriented = oriented.convert("RGB")
            elif fmt_upper in {"PNG", "WEBP"} and oriented.mode not in ("RGB", "RGBA", "L"):
                oriented = oriented.convert("RGBA")

            width, height = oriented.size

            # Re-encode clean image without EXIF/metadata
            clean_buf = io.BytesIO()
            save_kwargs: dict[str, Any] = {}
            if fmt_upper == "JPEG":
                save_kwargs = {"quality": 86, "optimize": True}
            elif fmt_upper == "WEBP":
                save_kwargs = {"quality": 84}
            oriented.save(clean_buf, format=fmt_upper, **save_kwargs)
            clean_bytes = clean_buf.getvalue()

            # Generate compact thumbnail without EXIF
            thumb_img = oriented.copy()
            thumb_img.thumbnail(thumb_max_size, Image.Resampling.LANCZOS)
            if thumb_img.mode not in ("RGB", "L"):
                thumb_img = thumb_img.convert("RGB")
            thumb_buf = io.BytesIO()
            thumb_img.save(thumb_buf, format="JPEG", quality=80, optimize=True)
            thumb_bytes = thumb_buf.getvalue()
    except MediaValidationError:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise MediaValidationError(f"Invalid or corrupted image file: {exc}") from exc

    sha256 = hashlib.sha256(clean_bytes).hexdigest()
    ext = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}[fmt_upper]
    mime = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}[fmt_upper]

    return {
        "clean_bytes": clean_bytes,
        "thumb_bytes": thumb_bytes,
        "sha256": sha256,
        "format": fmt_upper,
        "ext": ext,
        "content_type": mime,
        "width": width,
        "height": height,
        "size_bytes": len(clean_bytes),
        "privacy_redaction": privacy_redaction,
    }


def _save_local(filename: str, data: bytes) -> Path:
    settings = get_settings()
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    target = settings.uploads_dir / filename
    target.write_bytes(data)
    return target


def _upload_cloudinary(data: bytes, public_id: str) -> dict[str, Any] | None:
    settings = get_settings()
    if not settings.cloudinary_configured:
        return None
    try:
        import cloudinary
        import cloudinary.uploader

        if settings.cloudinary_cloud_name and settings.cloudinary_api_key and settings.cloudinary_api_secret:
            cloudinary.config(
                cloud_name=settings.cloudinary_cloud_name,
                api_key=settings.cloudinary_api_key,
                api_secret=settings.cloudinary_api_secret,
                secure=True,
            )
        res = cloudinary.uploader.upload(
            io.BytesIO(data),
            public_id=public_id,
            folder="voice2fix/evidence",
            resource_type="image",
            overwrite=True,
            timeout=10,
        )
        if res and res.get("secure_url"):
            return res
    except Exception as exc:
        logger.warning("Cloudinary upload unavailable (%s); using local disk fallback.", exc)
    return None


def store_media_attachment(
    db: Session,
    *,
    raw_bytes: bytes,
    original_filename: str,
    content_type: str | None = None,
    uploaded_by: str | None = None,
    draft_id: str | None = None,
    ticket_id: str | None = None,
    work_order_id: str | None = None,
    commit: bool = True,
) -> dict[str, Any]:
    """Validate, strip EXIF, create thumbnail, upload to Cloudinary (or local fallback), and persist DB record."""
    processed = process_and_strip_image(raw_bytes, content_type=content_type)
    att_id = f"ATT-{uuid.uuid4().hex[:12].upper()}"
    short_hash = processed["sha256"][:12]
    main_filename = f"{att_id}_{short_hash}.{processed['ext']}"
    thumb_filename = f"{att_id}_{short_hash}_thumb.jpg"

    # Always write local fallback copy or write on Cloudinary failure?
    # Save locally as well so /api/media/file/{filename} works seamlessly even offline or for local previews.
    _save_local(main_filename, processed["clean_bytes"])
    _save_local(thumb_filename, processed["thumb_bytes"])

    storage_backend = "local"
    file_uri = f"/api/media/file/{main_filename}"
    thumbnail_uri = f"/api/media/file/{thumb_filename}"
    cloudinary_public_id: str | None = None

    cloud_main = _upload_cloudinary(processed["clean_bytes"], f"{att_id}_{short_hash}")
    # The complaint and field photos must survive a redeploy, so keep them whatever the host.
    evidence_storage.put(main_filename, processed["clean_bytes"])
    evidence_storage.put(thumb_filename, processed["thumb_bytes"])

    if cloud_main is not None:
        storage_backend = "cloudinary"
        file_uri = str(cloud_main["secure_url"])
        cloudinary_public_id = str(cloud_main.get("public_id") or "")
        cloud_thumb = _upload_cloudinary(processed["thumb_bytes"], f"{att_id}_{short_hash}_thumb")
        if cloud_thumb is not None:
            thumbnail_uri = str(cloud_thumb["secure_url"])

    row = Attachment(
        att_id=att_id,
        draft_id=draft_id,
        ticket_id=ticket_id,
        work_order_id=work_order_id,
        filename=main_filename,
        content_type=processed["content_type"],
        size_bytes=processed["size_bytes"],
        sha256=processed["sha256"],
        file_uri=file_uri,
        thumbnail_uri=thumbnail_uri,
        cloudinary_public_id=cloudinary_public_id,
        storage_backend=storage_backend,
        contains_faces=bool(processed["privacy_redaction"].get("faces_blurred")),
        privacy_redaction_json=processed["privacy_redaction"],
        uploaded_by=uploaded_by,
    )
    db.add(row)
    if commit:
        db.commit()
        db.refresh(row)
    else:
        db.flush()

    return {
        "att_id": row.att_id,
        "filename": row.filename,
        "original_filename": original_filename,
        "content_type": row.content_type,
        "size_bytes": row.size_bytes,
        "width": processed["width"],
        "height": processed["height"],
        "sha256": row.sha256,
        "file_uri": row.file_uri,
        "thumbnail_uri": row.thumbnail_uri,
        "local_fallback_uri": f"/api/media/file/{main_filename}",
        "storage_backend": row.storage_backend,
        "cloudinary_public_id": row.cloudinary_public_id,
        "exif_stripped": True,
        "privacy_redaction": processed["privacy_redaction"],
    }


def resolve_local_media_path(filename: str) -> Path:
    """Safely resolve a stored upload filename under uploads_dir, blocking path traversal."""
    if not filename or "/" in filename or "\\" in filename or ".." in filename:
        raise MediaValidationError("Invalid media filename.")
    settings = get_settings()
    uploads_root = settings.uploads_dir.resolve()
    target = (uploads_root / filename).resolve()
    if target.parent == uploads_root and not target.is_file():
        data = evidence_storage.get(filename)
        if data is not None:
            _save_local(filename, data)
    if target.parent != uploads_root or not target.is_file():
        raise FileNotFoundError(f"Media file '{filename}' not found.")
    return target


def collect_ticket_attachments(db: Session, ticket: Any) -> list[Attachment]:
    """Return deduplicated Attachment rows linked to a ticket or its originating draft."""
    rows: list[Attachment] = []
    seen: set[str] = set()
    ticket_id = getattr(ticket, "ticket_id", None)
    draft_id = getattr(ticket, "draft_id", None)
    if ticket_id:
        for att in (
            db.query(Attachment)
            .filter(Attachment.ticket_id == ticket_id)
            .order_by(Attachment.created_at.asc())
            .all()
        ):
            if att.att_id not in seen:
                seen.add(att.att_id)
                rows.append(att)
    if draft_id:
        for att in (
            db.query(Attachment)
            .filter(Attachment.draft_id == draft_id)
            .order_by(Attachment.created_at.asc())
            .all()
        ):
            if att.att_id not in seen:
                seen.add(att.att_id)
                rows.append(att)
    rows.sort(key=lambda a: a.created_at.isoformat() if a.created_at else "")
    return rows


def resolve_attachment_sources(
    db: Session,
    ticket: Any,
    atts: list[Attachment],
) -> dict[str, str]:
    """Resolve honest attachment channel provenance from real AuditLog and ownership records."""
    if not atts:
        return {}
    from app.db.models import AuditLog

    refs = [f"attachments/{a.att_id}" for a in atts if a.att_id]
    wa_refs: set[str] = set()
    if refs:
        for row in (
            db.query(AuditLog)
            .filter(AuditLog.action == "IMAGE_ATTACHED", AuditLog.output_ref.in_(refs))
            .all()
        ):
            if "whatsapp" in str(row.reasoning or "").lower():
                wa_refs.add(str(row.output_ref))

    citizen_id = getattr(ticket, "user_id", None)
    sources: dict[str, str] = {}
    for att in atts:
        ref = f"attachments/{att.att_id}"
        if ref in wa_refs:
            sources[att.att_id] = "WhatsApp"
        elif att.work_order_id and att.uploaded_by != citizen_id:
            sources[att.att_id] = "Field officer"
        elif att.uploaded_by and citizen_id and att.uploaded_by != citizen_id:
            sources[att.att_id] = "Staff upload"
        elif att.draft_id and citizen_id and att.uploaded_by == citizen_id:
            sources[att.att_id] = "Mobile app"
        else:
            sources[att.att_id] = "Citizen upload"
    return sources
