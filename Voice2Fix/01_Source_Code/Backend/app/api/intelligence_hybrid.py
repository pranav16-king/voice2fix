"""FastAPI routes for the Hybrid NLP + LLM Grievance Intelligence Engine."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.core.database import get_db
from app.core.mongo_orm import Session
from app.core.rbac import SENSITIVE_ROLES, get_current_user, require_staff
from app.db.models import Ticket, User
from app.services.hybrid_intelligence import (
    analyze_grievance_hybrid,
    hybrid_health,
    mask_hybrid_result_for_role,
)

router = APIRouter(prefix="/api/intelligence/hybrid", tags=["hybrid-intelligence"])


class HybridAnalyzeRequest(BaseModel):
    text: str = Field(min_length=1, max_length=6000)
    source: str = Field(default="mobile", max_length=32)
    existing_fields: dict[str, Any] | None = None
    lang: str | None = Field(default=None, max_length=12)
    use_llm: bool = True


class HybridTicketRunRequest(BaseModel):
    use_llm: bool = True


def _authorize_ticket_read(ticket: Ticket, user: User) -> None:
    role = str(user.role or "").strip().lower()
    if role == "citizen":
        if ticket.user_id != user.user_id:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Not authorized for this grievance.")
        return
    if role == "department":
        if not user.department_id or ticket.department_id != user.department_id:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Not authorized for this grievance.")
    if (ticket.sensitive or ticket.restricted or ticket.identity_hiding) and role not in SENSITIVE_ROLES and ticket.user_id != user.user_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Restricted case.")


def _analyze_ticket_readonly(db: Session, ticket: Ticket, user: User, *, use_llm: bool) -> dict[str, Any]:
    text = ticket.description_scrubbed or ticket.description or ticket.summary_en or ""
    existing_fields: dict[str, Any] = {}
    if ticket.location:
        existing_fields["location"] = ticket.location
    if ticket.broad_location_locality:
        existing_fields["area"] = ticket.broad_location_locality
    result = analyze_grievance_hybrid(
        db,
        text=text,
        source="web",
        user_id=user.user_id,
        authenticated_role=user.role,
        existing_fields=existing_fields or None,
        lang=ticket.language or None,
        use_llm=use_llm,
        security_checked=True,
        cache_allowed=not bool(ticket.sensitive or ticket.restricted),
    )
    return mask_hybrid_result_for_role(result, user.role)


@router.get("/health")
def get_hybrid_health(_staff: User = Depends(require_staff)) -> dict[str, Any]:
    """Return honest Hybrid NLP/LLM telemetry, spaCy mode, and feature flags."""
    return hybrid_health()


@router.post("/analyze")
def analyze_hybrid_input(
    body: HybridAnalyzeRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Run centralized 10-stage hybrid analysis without mutating tickets/work orders."""
    res = analyze_grievance_hybrid(
        db,
        text=body.text,
        source=body.source,
        user_id=user.user_id,
        authenticated_role=user.role,
        existing_fields=body.existing_fields,
        lang=body.lang,
        use_llm=body.use_llm,
    )
    return mask_hybrid_result_for_role(res, user.role)


@router.get("/ticket/{ticket_id}")
def get_ticket_hybrid_analysis(
    ticket_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Read-only deterministic hybrid analysis for an existing grievance (no LLM latency on load)."""
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found.")
    _authorize_ticket_read(ticket, user)
    return _analyze_ticket_readonly(db, ticket, user, use_llm=False)


@router.post("/ticket/{ticket_id}")
def run_ticket_hybrid_analysis(
    ticket_id: str,
    body: HybridTicketRunRequest | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Explicitly run full Hybrid NLP + LLM analysis on an existing grievance (read-only)."""
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found.")
    _authorize_ticket_read(ticket, user)
    use_llm = True if body is None else bool(body.use_llm)
    return _analyze_ticket_readonly(db, ticket, user, use_llm=use_llm)
