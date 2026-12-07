"""Multilingual translation API router (EN / MR / HI)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.translate import SUPPORTED_LANGUAGES, SUPPORTED_SOURCES, translate_texts

router = APIRouter(prefix="/api", tags=["translate"])


class TranslateRequest(BaseModel):
    text: str | None = None
    texts: list[str] | None = None
    source: str | None = Field(default=None)
    target: str | None = Field(default=None)
    source_lang: str | None = Field(default=None)
    target_lang: str | None = Field(default=None)


@router.post("/translate")
def translate_endpoint(body: TranslateRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Translate single text or batch of texts between English, Marathi, and Hindi."""
    src = (body.source_lang or body.source or "auto").strip().lower()
    tgt = (body.target_lang or body.target or "en").strip().lower()
    if src not in SUPPORTED_SOURCES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unsupported source language '{body.source}'. Allowed: auto, en, mr, hi.",
        )
    if tgt not in SUPPORTED_LANGUAGES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unsupported target language '{body.target}'. Allowed: en, mr, hi.",
        )

    batch: list[str] = []
    if body.texts is not None:
        batch = list(body.texts)
    elif body.text is not None:
        batch = [body.text]
    else:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Either 'text' or 'texts' must be provided.",
        )

    res = translate_texts(batch, source=src, target=tgt, db=db)
    translations = res["translations"]
    return {
        "translated_text": translations[0] if translations else "",
        "translations": translations,
        "source": res["source"],
        "target": res["target"],
        "cache_hits": res["cache_hits"],
        "provider": res["provider"],
    }
