"""Business Management, QR Code Payload, Config, and Admin Override PIN endpoints."""

from __future__ import annotations

import secrets
from urllib.parse import quote
from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.dependencies import assert_business_access, get_current_user, require_roles
from app.core.exceptions import ConflictError, NotFoundError
from app.core.rate_limit import enforce_admin_pin_budget, rate_limit
from app.core.resources import lock_business
from app.core.security import hash_password
from app.core.security_audit import audit
from app.database.session import get_db
from app.models.enums import UserRole
from app.models.tenancy import Business
from app.models.users import User
from app.schemas.customer import BusinessQrStatusUpdate
from app.schemas.tenancy import AdminPinUpdate, BusinessConfigUpdate, BusinessCreate
from app.services.otp_service import verify_admin_override_pin

router = APIRouter(prefix="/businesses", tags=["Businesses"])


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_business(
    payload: BusinessCreate,
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    existing = (await db.execute(select(Business).where(Business.business_code == payload.business_code))).scalar_one_or_none()
    if existing:
        raise ConflictError("BUSINESS_CODE_EXISTS", f"Business code {payload.business_code} already exists")

    biz = Business(
        business_code=payload.business_code,
        business_name=payload.business_name,
        business_type=payload.business_type,
        address=payload.address,
        latitude=payload.latitude,
        longitude=payload.longitude,
        operating_hours=payload.operating_hours,
        pricing_configuration=payload.pricing_configuration,
        reminder_config=payload.reminder_config,
        admin_override_pin_hash=hash_password(payload.admin_override_pin) if payload.admin_override_pin else None,
    )
    db.add(biz)
    await db.commit()
    await db.refresh(biz)
    return {
        "business_id": biz.business_id,
        "business_code": biz.business_code,
        "business_name": biz.business_name,
        "business_type": biz.business_type.value,
        "address": biz.address,
    }


@router.get("")
async def list_businesses(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Business).where(Business.is_active.is_(True))
    if current_user.role != UserRole.SUPER_ADMIN and current_user.business_id:
        stmt = stmt.where(Business.business_id == current_user.business_id)
    rows = (await db.execute(stmt)).scalars().all()
    return [
        {
            "business_id": b.business_id,
            "business_code": b.business_code,
            "business_name": b.business_name,
            "business_type": b.business_type.value,
            "address": b.address,
            "pricing_configuration": b.pricing_configuration,
            "reminder_config": b.reminder_config,
        }
        for b in rows
    ]


def _build_qr_payload(biz: Business, request: Request) -> dict:
    base = (get_settings().PUBLIC_BASE_URL or str(request.base_url)).rstrip("/")
    identifier = biz.qr_token or biz.business_code
    qr_url = f"{base}/valet/{quote(identifier)}"
    return {
        "business_id": biz.business_id,
        "business_code": biz.business_code,
        "business_name": biz.business_name,
        "qr_token": identifier,
        "qr_active": biz.qr_active,
        "qr_url": qr_url,
    }


@router.get("/{business_id}/qr")
async def get_business_qr(
    business_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    assert_business_access(current_user, business_id)
    biz = (await db.execute(select(Business).where(Business.business_id == business_id))).scalar_one_or_none()
    if biz is None:
        raise NotFoundError("BUSINESS_NOT_FOUND", "Business not found")
    if not biz.qr_token:
        biz.qr_token = secrets.token_urlsafe(16)
        await db.commit()
        await db.refresh(biz)
    return _build_qr_payload(biz, request)


@router.post("/{business_id}/qr/regenerate")
async def regenerate_business_qr(
    business_id: str,
    request: Request,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.BUSINESS_ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    assert_business_access(current_user, business_id)
    biz = (await db.execute(select(Business).where(Business.business_id == business_id))).scalar_one_or_none()
    if biz is None:
        raise NotFoundError("BUSINESS_NOT_FOUND", "Business not found")
    biz.qr_token = secrets.token_urlsafe(16)
    await db.commit()
    await db.refresh(biz)
    return _build_qr_payload(biz, request)


@router.patch("/{business_id}/qr/status")
async def update_business_qr_status(
    business_id: str,
    payload: BusinessQrStatusUpdate,
    request: Request,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.BUSINESS_ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    assert_business_access(current_user, business_id)
    biz = (await db.execute(select(Business).where(Business.business_id == business_id))).scalar_one_or_none()
    if biz is None:
        raise NotFoundError("BUSINESS_NOT_FOUND", "Business not found")
    biz.qr_active = payload.qr_active
    await db.commit()
    await db.refresh(biz)
    return _build_qr_payload(biz, request)


@router.patch("/{business_id}/config")
async def update_business_config(
    business_id: str,
    payload: BusinessConfigUpdate,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.BUSINESS_ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    assert_business_access(current_user, business_id)
    biz = (await db.execute(select(Business).where(Business.business_id == business_id))).scalar_one_or_none()
    if biz is None:
        raise NotFoundError("BUSINESS_NOT_FOUND", "Business not found")

    if payload.pricing_configuration is not None:
        biz.pricing_configuration = payload.pricing_configuration
    if payload.reminder_config is not None:
        biz.reminder_config = payload.reminder_config
    if payload.operating_hours is not None:
        biz.operating_hours = payload.operating_hours

    await db.commit()
    return {
        "business_id": biz.business_id,
        "pricing_configuration": biz.pricing_configuration,
        "reminder_config": biz.reminder_config,
        "operating_hours": biz.operating_hours,
    }


@router.put("/{business_id}/admin-pin", dependencies=[Depends(rate_limit("admin_pin_update", max_requests=8))])
async def set_admin_override_pin(
    business_id: str,
    payload: AdminPinUpdate,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.BUSINESS_ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    assert_business_access(current_user, business_id)
    biz = await lock_business(db, business_id)
    await enforce_admin_pin_budget(business_id)
    if len(payload.reason.strip()) < 5:
        raise ConflictError("REASON_REQUIRED", "A reason is required for PIN changes")
    if biz.admin_override_pin_hash:
        verify_admin_override_pin(biz, payload.current_pin or "")
    biz.admin_override_pin_hash = hash_password(payload.new_pin)
    audit(db, "ADMIN_PIN_CHANGED", actor_type="ADMIN", actor_id=current_user.user_id, business_id=business_id)
    await db.commit()
    return {"business_id": biz.business_id, "admin_pin_configured": True}
