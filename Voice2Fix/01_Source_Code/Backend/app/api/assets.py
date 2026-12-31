"""Data Assets, Category Master, Department Directory, Jurisdictions, and History Search endpoints."""

from __future__ import annotations

import csv
import io
import secrets
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field, field_validator, model_validator
from app.core.mongo_orm import Session, func, or_

from app.core.audit import log_human_audit
from app.core.config import get_settings
from app.core.database import get_db
from app.core.emailer import send_email
from app.core.rbac import (
    DEPARTMENT_AND_STAFF_ROLES,
    SENSITIVE_ROLES,
    get_current_user,
    get_optional_user,
    invalidate_user_cache,
    require_admin,
)
from app.core.redact import mask_email
from app.core.security import hash_password, normalize_email
from app.db.models import CategoryMaster, DataAsset, Department, GrievanceHistory, Ticket, User, WorkOrder
from app.services.vector import get_vector_store

router = APIRouter(prefix="/api", tags=["assets"])


class DefaultCategoryInput(BaseModel):
    category: str = Field(min_length=2, max_length=120)
    subcategory: str = Field(min_length=2, max_length=160)
    sla_days: int = Field(default=5, ge=1, le=90)
    sensitive: bool = False
    identity_hiding: bool = False
    default_priority: str = Field(default="MEDIUM")
    auto_resolution_allowed: bool = True
    policy_note: str = Field(
        default="AI may recommend routing; closure must follow configured policy and human/customer confirmation."
    )


class CreateDepartmentRequest(BaseModel):
    department_id: str | None = Field(default=None, max_length=32)
    department_name: str = Field(min_length=2, max_length=160)
    contact_email: str
    service_scope: str = Field(default="", max_length=500)
    jurisdiction_type: str = Field(default="District-wide", max_length=64)
    jurisdictions: list[str] = Field(default_factory=list)
    contact_channel: str = Field(default="Email + Webhook", max_length=128)
    notes: str = Field(default="", max_length=500)
    initial_password: str | None = Field(default=None, min_length=8, max_length=128)
    default_category: DefaultCategoryInput | None = None

    @field_validator("contact_email")
    @classmethod
    def _clean_email(cls, v: str) -> str:
        return normalize_email(v)


class UpdateDepartmentEmailRequest(BaseModel):
    contact_email: str | None = None
    email: str | None = None

    @model_validator(mode="after")
    def _clean_email(self) -> "UpdateDepartmentEmailRequest":
        raw = self.contact_email or self.email or ""
        self.contact_email = normalize_email(raw)
        return self


def _serialize_department(
    dept: Department,
    *,
    mask_contacts: bool = False,
    expose_contact_email: bool | None = None,
    active_tickets_count: int | None = None,
    open_workorders_count: int | None = None,
) -> dict[str, Any]:
    if expose_contact_email is None:
        contact_email_value = mask_email(dept.contact_email) if mask_contacts else dept.contact_email
    elif expose_contact_email:
        contact_email_value = dept.contact_email
    else:
        contact_email_value = "" if not (dept.contact_email or "").strip() else mask_email(dept.contact_email)
    out: dict[str, Any] = {
        "department_id": dept.department_id,
        "department_name": dept.department_name,
        "service_scope": dept.service_scope,
        "jurisdiction_type": dept.jurisdiction_type,
        "jurisdiction_mapping": dept.jurisdiction_mapping,
        "jurisdictions": dept.jurisdictions_json,
        "contact_email": contact_email_value,
        "contact_channel": dept.contact_channel,
        "mock_webhook_id": "" if mask_contacts else dept.mock_webhook_id,
        "is_real_contact": dept.is_real_contact,
        "notes": dept.notes,
        "supervisor_id": None if mask_contacts else dept.supervisor_id,
        "working_hours": dept.working_hours,
        "is_active": dept.is_active,
    }
    if active_tickets_count is not None:
        out["active_tickets_count"] = active_tickets_count
    if open_workorders_count is not None:
        out["open_workorders_count"] = open_workorders_count
    return out


def _serialize_category(cat: CategoryMaster) -> dict[str, Any]:
    return {
        "category_id": cat.category_id,
        "category": cat.category,
        "subcategory": cat.subcategory,
        "responsible_department_id": cat.responsible_department_id,
        "responsible_department": cat.responsible_department,
        "default_assignee": cat.default_assignee,
        "sla_days": cat.sla_days,
        "sensitive": cat.sensitive,
        "identity_hiding": cat.identity_hiding,
        "default_priority": cat.default_priority,
        "auto_resolution_allowed": cat.auto_resolution_allowed,
        "policy_note": cat.policy_note,
        "master_version": cat.master_version,
    }


def _serialize_history(row: GrievanceHistory) -> dict[str, Any]:
    return {
        "grievance_id": row.grievance_id,
        "complaint_text": row.text_scrubbed,
        "category_id": row.category_id,
        "category": row.category,
        "subcategory": row.subcategory,
        "department_id": row.department_id,
        "broad_location_taluka": row.broad_location_taluka,
        "broad_location_locality": row.broad_location_locality,
        "location_id": row.location_id,
        "submission_date": row.submission_date.isoformat() if row.submission_date else None,
        "resolution_date": row.resolution_date.isoformat() if row.resolution_date else None,
        "resolution_days": row.resolution_days,
        "status": row.status,
        "resolution_text": row.resolution_text,
        "citizen_feedback": row.citizen_feedback,
        "priority": row.priority,
        "sla_days": row.sla_days,
        "breached": row.breached,
        "sensitive": row.sensitive,
        "identity_hiding": row.identity_hiding,
        "resolution_actor": row.resolution_actor,
        "ai_auto_closed": row.ai_auto_closed,
        "data_origin": row.data_origin,
    }


@router.get("/assets")
def list_assets(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Return seeded data asset manifests and live table/vector counts."""
    manifests = db.query(DataAsset).order_by(DataAsset.asset_name.asc()).all()
    vs_status = get_vector_store().status()
    vs_client = get_vector_store().get_client()
    collection_counts: dict[str, int] = {}
    for col_name in ("departments_v1", "category_master_v1", vs_status["collection"]):
        try:
            collection_counts[col_name] = (
                int(vs_client.count(collection_name=col_name, exact=True).count)
                if vs_client.collection_exists(col_name)
                else 0
            )
        except Exception:
            collection_counts[col_name] = -1
    vs_status = {**vs_status, "collections": collection_counts}
    return {
        "assets": [
            {
                "asset_name": a.asset_name,
                "filename": a.filename,
                "sha256": a.sha256,
                "row_count": a.row_count,
                "master_version": a.master_version,
                "loaded_at": a.loaded_at.isoformat() if a.loaded_at else None,
                "quality_report": a.quality_report_json,
            }
            for a in manifests
        ],
        "live_counts": {
            "departments": db.query(Department).count(),
            "category_master": db.query(CategoryMaster).count(),
            "grievance_history": db.query(GrievanceHistory).count(),
        },
        "vector_store": vs_status,
    }


@router.get("/assets/{name}/quality")
def get_asset_quality(name: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Return quality report for a named data asset."""
    asset = db.get(DataAsset, name)
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Asset '{name}' not found.")
    return {
        "asset_name": asset.asset_name,
        "filename": asset.filename,
        "sha256": asset.sha256,
        "row_count": asset.row_count,
        "master_version": asset.master_version,
        "loaded_at": asset.loaded_at.isoformat() if asset.loaded_at else None,
        "quality_report": asset.quality_report_json,
    }


@router.get("/categories")
@router.get("/master/categories")
def get_master_categories(
    department_id: str | None = Query(default=None),
    sensitive: bool | None = Query(default=None),
    format: str = Query(default="json"),
    db: Session = Depends(get_db),
) -> Any:
    """Return Category Master rows (source of truth) as JSON or CSV."""
    from app.core.redis_cache import cache_get_json, cache_set_json

    cat_cache_key = f"{department_id or 'all'}:{sensitive if sensitive is not None else 'all'}"
    if format.lower() != "csv":
        cached_cats = cache_get_json("master_categories", cat_cache_key)
        if isinstance(cached_cats, dict) and "categories" in cached_cats:
            return cached_cats

    query = db.query(CategoryMaster)
    if department_id:
        query = query.filter(CategoryMaster.responsible_department_id == department_id)
    if sensitive is not None:
        query = query.filter(CategoryMaster.sensitive.is_(sensitive))
    rows = query.order_by(CategoryMaster.category_id.asc()).all()

    if format.lower() == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "category_id",
                "category",
                "subcategory",
                "responsible_department_id",
                "responsible_department",
                "default_assignee",
                "sla_days",
                "sensitive",
                "identity_hiding",
                "default_priority",
                "auto_resolution_allowed",
                "policy_note",
            ]
        )
        for r in rows:
            writer.writerow(
                [
                    r.category_id,
                    r.category,
                    r.subcategory,
                    r.responsible_department_id,
                    r.responsible_department,
                    r.default_assignee,
                    r.sla_days,
                    r.sensitive,
                    r.identity_hiding,
                    r.default_priority,
                    r.auto_resolution_allowed,
                    r.policy_note,
                ]
            )
        return Response(content=buf.getvalue(), media_type="text/csv")

    payload = {"categories": [_serialize_category(r) for r in rows], "total": len(rows)}
    cache_set_json("master_categories", cat_cache_key, payload, ttl_s=600)
    return payload


_DEPARTMENTS_CACHE_NS = "directory_departments"
_DEPARTMENTS_CACHE_TTL_S = 30
_DEPARTMENTS_CACHE_KEYS = (
    "active=0:mask=0:email=1",
    "active=0:mask=1:email=0",
    "active=0:mask=1:email=1",
    "active=1:mask=0:email=1",
    "active=1:mask=1:email=0",
    "active=1:mask=1:email=1",
)


def _should_bypass_dept_cache(db: Session) -> bool:
    if get_settings().app_env.strip().lower() == "test":
        return True
    raw_db = getattr(db, "_db", None)
    if raw_db is not None and "mongomock" in type(raw_db).__module__:
        return True
    return bool(getattr(db, "_new", None) or getattr(db, "_deleted_pks", None))


def invalidate_departments_cache(dept_id: str | None = None) -> None:
    """Invalidate cached department directory responses and department portal context cache."""
    from app.core.redis_cache import cache_delete

    cache_delete(_DEPARTMENTS_CACHE_NS, *_DEPARTMENTS_CACHE_KEYS)
    try:
        from app.api.department_portal import invalidate_department_context_cache

        invalidate_department_context_cache(dept_id)
    except Exception:
        pass


def _can_parallel_assets_read(db: Session) -> bool:
    raw_db = getattr(db, "_db", None)
    if raw_db is None or "mongomock" in type(raw_db).__module__:
        return False
    if getattr(db, "_new", None) or getattr(db, "_deleted_pks", None):
        return False
    has_dirty = getattr(db, "_has_dirty", None)
    return not (callable(has_dirty) and has_dirty())


@router.get("/directory/departments")
def list_departments(
    active_only: bool = Query(default=True),
    for_login: bool = Query(default=False),
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return department directory entries (masked by default for unauth/citizen; desk emails only when for_login=true and unauth)."""
    from app.core.redis_cache import cache_get_json, cache_set_json

    mask_contacts = user is None or user.role == "citizen"
    expose_desk_email = (not mask_contacts) or (user is None and for_login)
    bypass_cache = _should_bypass_dept_cache(db)
    cache_key = f"active={1 if active_only else 0}:mask={1 if mask_contacts else 0}:email={1 if expose_desk_email else 0}"
    if not bypass_cache:
        cached = cache_get_json(_DEPARTMENTS_CACHE_NS, cache_key)
        if isinstance(cached, dict) and "departments" in cached:
            return cached

    if _can_parallel_assets_read(db):
        raw_db = db._db

        def _fetch_depts() -> list[Department]:
            s = Session(raw_db)
            q = s.query(Department)
            if active_only:
                q = q.filter(Department.is_active.is_(True))
            return q.order_by(Department.department_id.asc()).all()

        def _fetch_ticket_counts() -> dict[Any, int]:
            rows_agg = raw_db["tickets"].aggregate([
                {"$match": {"status": {"$nin": ["CLOSED", "CLOSED_AUTO"]}}},
                {"$group": {"_id": "$department_id", "n": {"$sum": 1}}},
            ])
            return {r["_id"]: int(r["n"]) for r in rows_agg}

        def _fetch_wo_counts() -> dict[Any, int]:
            rows_agg = raw_db["work_orders"].aggregate([
                {"$match": {"status": {"$nin": ["RESOLVED", "COMPLETED", "CANCELLED"]}}},
                {"$group": {"_id": "$department_id", "n": {"$sum": 1}}},
            ])
            return {r["_id"]: int(r["n"]) for r in rows_agg}

        with ThreadPoolExecutor(max_workers=3) as ex:
            f_depts = ex.submit(_fetch_depts)
            f_tcnt = ex.submit(_fetch_ticket_counts)
            f_wcnt = ex.submit(_fetch_wo_counts)
            rows = f_depts.result()
            ticket_counts = f_tcnt.result()
            wo_counts = f_wcnt.result()
    else:
        query = db.query(Department)
        if active_only:
            query = query.filter(Department.is_active.is_(True))
        rows = query.order_by(Department.department_id.asc()).all()
        ticket_counts = dict(
            db.query(Ticket.department_id, func.count(Ticket.ticket_id))
            .filter(Ticket.status.notin_(("CLOSED", "CLOSED_AUTO")))
            .group_by(Ticket.department_id)
            .all()
        )
        wo_counts = dict(
            db.query(WorkOrder.department_id, func.count(WorkOrder.work_order_id))
            .filter(WorkOrder.status.notin_(("RESOLVED", "COMPLETED", "CANCELLED")))
            .group_by(WorkOrder.department_id)
            .all()
        )

    restricted_emails: set[str] = set()
    if mask_contacts and expose_desk_email:
        dept_emails = [
            (d.contact_email or "").strip().lower()
            for d in rows
            if (d.contact_email or "").strip()
        ]
        if dept_emails:
            non_dept_users = (
                db.query(User.email)
                .filter(User.email.in_(dept_emails), User.role != "department")
                .all()
            )
            restricted_emails = {
                str(r[0]).strip().lower() for r in non_dept_users if r and r[0]
            }

    payload = {
        "departments": [
            _serialize_department(
                d,
                mask_contacts=mask_contacts,
                expose_contact_email=(
                    (
                        bool((d.contact_email or "").strip())
                        and (d.contact_email or "").strip().lower() not in restricted_emails
                    )
                    if (mask_contacts and expose_desk_email)
                    else None
                ),
                active_tickets_count=int(ticket_counts.get(d.department_id, 0)),
                open_workorders_count=int(wo_counts.get(d.department_id, 0)),
            )
            for d in rows
        ],
        "total": len(rows),
    }
    if not bypass_cache:
        cache_set_json(_DEPARTMENTS_CACHE_NS, cache_key, payload, ttl_s=_DEPARTMENTS_CACHE_TTL_S)
    return payload


def _next_department_id(db: Session) -> str:
    existing = [r[0] for r in db.query(Department.department_id).all()]
    max_num = 0
    for did in existing:
        if did.startswith("D") and did[1:].isdigit():
            max_num = max(max_num, int(did[1:]))
    return f"D{max_num + 1:03d}"


def _next_category_id(db: Session) -> str:
    existing = [r[0] for r in db.query(CategoryMaster.category_id).all()]
    max_num = 0
    for cid in existing:
        if cid.startswith("C") and cid[1:].isdigit():
            max_num = max(max_num, int(cid[1:]))
    return f"C{max_num + 1:03d}"


@router.post("/directory/departments", status_code=status.HTTP_201_CREATED)
def create_department(
    body: CreateDepartmentRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Admin-only endpoint creating a new department, login user, optional default category, and setup email."""
    dept_id = (body.department_id or _next_department_id(db)).strip().upper()
    if db.get(Department, dept_id) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Department '{dept_id}' already exists.")
    if db.query(Department).filter(Department.department_name == body.department_name.strip()).first() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Department name already exists.")
    if db.query(User).filter(User.email == body.contact_email).first() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Contact email already registered to a user.")

    jurisdictions = [j.strip() for j in body.jurisdictions if j.strip()]
    if not jurisdictions:
        jurisdictions = ["Nanded"]
    mapping_str = f"Jurisdictions: {'; '.join(jurisdictions)}"

    dept = Department(
        department_id=dept_id,
        department_name=body.department_name.strip(),
        service_scope=body.service_scope.strip(),
        jurisdiction_type=body.jurisdiction_type.strip(),
        jurisdiction_mapping=mapping_str,
        jurisdictions_json=jurisdictions,
        contact_email=body.contact_email,
        contact_channel=body.contact_channel.strip(),
        mock_webhook_id=f"MOCK-WEBHOOK-{dept_id}",
        is_real_contact=not body.contact_email.endswith(".invalid"),
        notes=body.notes.strip() or "Created via Admin Command Centre.",
        supervisor_id=f"SUP-{dept_id}",
        is_active=True,
    )
    db.add(dept)
    db.flush()

    raw_password = body.initial_password or f"V2F-{secrets.token_urlsafe(9)}"
    dept_user = User(
        user_id=f"USR-DEPT-{dept_id}",
        full_name=f"{dept.department_name} Desk",
        email=body.contact_email,
        mobile_number=None,
        password_hash=hash_password(raw_password),
        role="department",
        department_id=dept_id,
        pseudonym=f"DEPT-{dept_id}",
        preferred_language="en",
        is_active=True,
        email_verified=False,
    )
    db.add(dept_user)
    db.flush()

    created_cat: CategoryMaster | None = None
    if body.default_category is not None:
        dc = body.default_category
        if (
            db.query(CategoryMaster)
            .filter(CategoryMaster.category == dc.category.strip(), CategoryMaster.subcategory == dc.subcategory.strip())
            .first()
            is not None
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Default category/subcategory pair already exists in Category Master.",
            )
        cat_id = _next_category_id(db)
        auto_allowed = False if (dc.sensitive or dc.identity_hiding) else dc.auto_resolution_allowed
        created_cat = CategoryMaster(
            category_id=cat_id,
            category=dc.category.strip(),
            subcategory=dc.subcategory.strip(),
            responsible_department_id=dept_id,
            responsible_department=dept.department_name,
            default_assignee=f"{dept.department_name} - Duty Officer",
            sla_days=dc.sla_days,
            sensitive=dc.sensitive,
            identity_hiding=dc.identity_hiding,
            default_priority=dc.default_priority.upper(),
            auto_resolution_allowed=auto_allowed,
            policy_note=dc.policy_note,
            master_version=1,
        )
        db.add(created_cat)
        db.flush()

    email_result = send_email(
        db,
        to_email=dept.contact_email,
        to_name=dept.department_name,
        subject=f"Voice2Fix Department Portal Account Provisioned ({dept_id})",
        html_body=(
            f"<p>Department <b>{dept.department_name}</b> ({dept_id}) has been registered on Voice2Fix.</p>"
            f"<p>Login Email: <b>{dept.contact_email}</b></p>"
            f"<p>Use your configured department password or request a password reset to sign in.</p>"
        ),
        text_body=f"Department {dept.department_name} ({dept_id}) provisioned for {dept.contact_email}.",
        event_type="department.provisioned",
        user_id=dept_user.user_id,
        commit=False,
    )

    audit_row = log_human_audit(
        db,
        actor="HUMAN",
        actor_id=admin_user.user_id,
        action="DEPARTMENT_CREATED",
        reasoning=(
            f"Admin created department {dept_id} ({dept.department_name}) with login user "
            f"{dept_user.user_id}" + (f" and default category {created_cat.category_id}" if created_cat else "")
        ),
        output_ref=f"departments/{dept_id}",
        commit=True,
    )
    invalidate_departments_cache(dept_id)

    return {
        "department": _serialize_department(dept),
        "department_user": {
            "user_id": dept_user.user_id,
            "email": dept_user.email,
            "role": dept_user.role,
            "department_id": dept_user.department_id,
        },
        "default_category": _serialize_category(created_cat) if created_cat else None,
        "email_delivery": email_result,
        "audit_id": audit_row.audit_id,
    }


@router.put("/directory/departments/{dept_id}/email")
def update_department_email(
    dept_id: str,
    body: UpdateDepartmentEmailRequest,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Admin-only endpoint updating department contact email, linked user email, and dispatching Brevo verification."""
    dept = db.get(Department, dept_id)
    if dept is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Department '{dept_id}' not found.")

    dept_user = (
        db.query(User)
        .filter(User.department_id == dept_id, User.role == "department")
        .first()
    )
    conflict_query = db.query(User).filter(User.email == body.contact_email)
    if dept_user is not None:
        conflict_query = conflict_query.filter(User.user_id != dept_user.user_id)
    if conflict_query.first() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already in use by another account.")

    old_email = dept.contact_email
    dept.contact_email = body.contact_email
    dept.is_real_contact = not body.contact_email.endswith(".invalid")

    if dept_user is not None:
        dept_user.email = body.contact_email
        dept_user.email_verified = False

    email_result = send_email(
        db,
        to_email=body.contact_email,
        to_name=dept.department_name,
        subject=f"Voice2Fix Department Contact Email Verification ({dept_id})",
        html_body=(
            f"<p>Hello {dept.department_name},</p>"
            f"<p>Your department contact email has been updated to <b>{body.contact_email}</b>.</p>"
        ),
        text_body=f"Department {dept.department_name} contact email updated to {body.contact_email}.",
        event_type="department.email_updated",
        user_id=dept_user.user_id if dept_user else None,
        commit=False,
    )

    audit_row = log_human_audit(
        db,
        actor="HUMAN",
        actor_id=admin_user.user_id,
        action="DEPARTMENT_EMAIL_UPDATED",
        reasoning=f"Updated department {dept_id} email from {mask_email(old_email)} to {mask_email(body.contact_email)}.",
        output_ref=f"departments/{dept_id}",
        commit=True,
    )
    invalidate_departments_cache(dept_id)
    if dept_user is not None:
        invalidate_user_cache(dept_user.user_id)

    return {
        "department": _serialize_department(dept),
        "contact_email": dept.contact_email,
        "verification_sent": True,
        "message": f"Department contact email updated to {dept.contact_email} and verification dispatched.",
        "email_delivery": email_result,
        "audit_id": audit_row.audit_id,
    }


@router.get("/directory/jurisdiction")
@router.get("/directory/jurisdictions")
def list_jurisdictions(
    q: str | None = Query(default=None),
    location: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return talukas, localities, and matching department routing coverage."""
    depts = db.query(Department).filter(Department.is_active.is_(True)).order_by(Department.department_id.asc()).all()
    taluka_set: set[str] = set()
    for d in depts:
        for t in d.jurisdictions_json or []:
            taluka_set.add(t)

    hist_rows = (
        db.query(GrievanceHistory.broad_location_taluka, GrievanceHistory.broad_location_locality)
        .distinct()
        .all()
    )
    locality_map: dict[str, list[str]] = {}
    for taluka, locality in hist_rows:
        if taluka:
            taluka_set.add(taluka)
            if locality:
                locality_map.setdefault(taluka, [])
                if locality not in locality_map[taluka]:
                    locality_map[taluka].append(locality)

    talukas = sorted(taluka_set)
    search_term = (q or location or "").strip().lower()
    matched_talukas = [t for t in talukas if search_term in t.lower()] if search_term else talukas
    matched_localities = [
        {"taluka": tal, "locality": loc, "location_id": f"TALUKA-{tal.upper().replace(' ', '_')}"}
        for tal, locs in sorted(locality_map.items())
        for loc in sorted(locs)
        if not search_term or search_term in loc.lower() or search_term in tal.lower()
    ]

    return {
        "talukas": matched_talukas,
        "localities": matched_localities,
        "departments_count": len(depts),
    }


@router.get("/history/search")
def search_history(
    q: str = Query(default=""),
    category: str | None = Query(default=None),
    category_id: str | None = Query(default=None),
    department_id: str | None = Query(default=None),
    taluka: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Search historical grievances (department/staff only; sensitive rows hidden from non-privileged roles)."""
    if user.role not in DEPARTMENT_AND_STAFF_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Historical grievance archive requires department or staff authorization.",
        )
    can_view_sensitive = user.role in SENSITIVE_ROLES
    cleaned_q = q.strip()
    if cleaned_q:
        filters: dict[str, Any] = {}
        if category:
            filters["category"] = category
        if category_id:
            filters["category_id"] = category_id
        if department_id:
            filters["department_id"] = department_id
        if taluka:
            filters["broad_location_taluka"] = taluka
        if status_filter:
            filters["status"] = status_filter

        vs = get_vector_store()
        search_limit = limit if can_view_sensitive else min(100, limit * 2)
        hits = vs.search(cleaned_q, limit=search_limit, filters=filters or None)
        case_ids = [h["case_id"] for h in hits if h.get("case_id")]
        rows_by_id = {
            r.grievance_id: r
            for r in db.query(GrievanceHistory).filter(GrievanceHistory.grievance_id.in_(case_ids)).all()
        } if case_ids else {}

        results = []
        for h in hits:
            cid = h.get("case_id")
            row = rows_by_id.get(cid)
            if row is not None:
                if not can_view_sensitive and (row.sensitive or row.identity_hiding):
                    continue
                item = _serialize_history(row)
                item["similarity_score"] = h["score"]
                results.append(item)
            else:
                payload = dict(h["payload"])
                if not can_view_sensitive and (
                    bool(payload.get("sensitive")) or bool(payload.get("identity_hiding"))
                ):
                    continue
                payload["similarity_score"] = h["score"]
                results.append(payload)
            if len(results) >= limit:
                break

        return {
            "query": cleaned_q,
            "mode": f"qdrant_{vs.mode}",
            "total": len(results),
            "results": results,
        }

    query = db.query(GrievanceHistory)
    if not can_view_sensitive:
        query = query.filter(
            GrievanceHistory.sensitive.is_(False),
            GrievanceHistory.identity_hiding.is_(False),
        )
    if category:
        query = query.filter(GrievanceHistory.category == category)
    if category_id:
        query = query.filter(GrievanceHistory.category_id == category_id)
    if department_id:
        query = query.filter(GrievanceHistory.department_id == department_id)
    if taluka:
        query = query.filter(GrievanceHistory.broad_location_taluka == taluka)
    if status_filter:
        query = query.filter(GrievanceHistory.status == status_filter)

    total = query.count()
    rows = query.order_by(GrievanceHistory.grievance_id.asc()).offset(offset).limit(limit).all()
    return {
        "query": "",
        "mode": "mongodb_atlas",
        "total": total,
        "results": [_serialize_history(r) for r in rows],
    }


@router.get("/history/{case_id}")
def get_history_case(
    case_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return a single historical grievance precedent record (department/staff only)."""
    if user.role not in DEPARTMENT_AND_STAFF_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Historical grievance archive requires department or staff authorization.",
        )
    row = db.get(GrievanceHistory, case_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"History case '{case_id}' not found.")
    if (row.sensitive or row.identity_hiding) and user.role not in SENSITIVE_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Restricted historical case requires Sensitive Cell, Supervisor, or Admin authorization.",
        )
    return {"case": _serialize_history(row)}
