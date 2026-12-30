"""Multilingual dynamic translation & active language endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from app.core.mongo_orm import Session

from app.core.database import get_db
from app.core.security import decode_token
from app.core.translate import translate_texts
from app.db.models import User

router = APIRouter(prefix="/api", tags=["translate"])
public_router = APIRouter(tags=["translate"])

LANG_COOKIE_NAME = "v2f_lang"


class TranslateRequest(BaseModel):
    text: str | None = None
    texts: list[str] | None = None
    lang: str | None = Field(default=None)
    source: str | None = Field(default=None)
    target: str | None = Field(default=None)
    source_lang: str | None = Field(default=None)
    target_lang: str | None = Field(default=None)


class SetLanguageRequest(BaseModel):
    lang: str = Field(min_length=2, max_length=12)


def _resolve_request_user(request: Request, db: Session) -> User | None:
    auth_header = request.headers.get("authorization") or ""
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if token:
            try:
                payload = decode_token(token)
                uid = payload.get("sub")
                if uid:
                    return db.get(User, uid)
            except Exception:
                return None
    return None


@public_router.get("/get-language")
@router.get("/get-language")
async def get_language(request: Request, db: Session = Depends(get_db)) -> dict[str, str]:
    """Return active language from Starlette session, Bearer user, cookie, or query fallback."""
    session = request.scope.get("session") if isinstance(request.scope, dict) else None
    if isinstance(session, dict) and isinstance(session.get("user"), dict):
        session_lang = str(session["user"].get("language") or "en").strip().lower()
        return {"lang": session_lang or "en"}

    user = _resolve_request_user(request, db)
    if user is not None and user.preferred_language:
        return {"lang": str(user.preferred_language).strip().lower()}

    cookie_lang = (request.cookies.get(LANG_COOKIE_NAME) or request.cookies.get("lang") or "").strip().lower()
    if cookie_lang:
        return {"lang": cookie_lang}

    query_lang = (request.query_params.get("lang") or "").strip().lower()
    if query_lang:
        return {"lang": query_lang}

    return {"lang": "en"}


@public_router.post("/set-language")
@router.post("/set-language")
async def set_language(
    body: SetLanguageRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Persist active UI language to session, authenticated user profile, and cookie."""
    lang = body.lang.strip().lower()
    session = request.scope.get("session") if isinstance(request.scope, dict) else None
    if isinstance(session, dict):
        session.setdefault("user", {})
        if isinstance(session["user"], dict):
            session["user"]["language"] = lang

    user = _resolve_request_user(request, db)
    if user is not None:
        user.preferred_language = lang
        db.commit()

    response.set_cookie(LANG_COOKIE_NAME, lang, max_age=365 * 24 * 3600, samesite="lax")
    return {"lang": lang}


@public_router.post("/translate")
@router.post("/translate")
def translate_endpoint(body: TranslateRequest, db: Session = Depends(get_db)) -> Any:
    """Translate text(s) dynamically using MAX_CHARS-chunked GoogleTranslator + MongoDB Atlas cache."""
    raw_texts: list[str] | None = None
    if body.texts is not None:
        raw_texts = list(body.texts)
    elif body.text is not None:
        raw_texts = [body.text]

    tgt = (body.lang or body.target_lang or body.target or "").strip().lower()
    if not raw_texts or not tgt:
        return JSONResponse({"error": "Missing texts or lang"}, status_code=status.HTTP_400_BAD_REQUEST)

    src = (body.source_lang or body.source or ("en" if body.lang and not body.source and not body.source_lang else "auto")).strip().lower()

    try:
        res = translate_texts(raw_texts, source=src, target=tgt, db=db)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)

    translations = res["translations"]
    return {
        "translated": translations,
        "translated_text": translations[0] if translations else "",
        "translations": translations,
        "source": res["source"],
        "target": res["target"],
        "cache_hits": res["cache_hits"],
        "provider": res["provider"],
    }
