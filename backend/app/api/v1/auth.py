"""Authentication, Token Refresh, and RBAC User Management endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
import logging
import time
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.customer_access import ticket_digest
from app.core.dependencies import assert_business_access, authenticated_user, get_current_user, require_roles
from app.core.exceptions import ConflictError
from app.core.rate_limit import rate_limit
from app.core.redis_client import RedisError, get_redis
from app.core.security_audit import audit
from app.core.security import create_token, hash_password, verify_password
from app.database.session import get_db
from app.models.enums import UserRole
from app.models.users import User, ValetStaff
from app.schemas.auth import (
    LoginRequest,
    RefreshRequest,
    TokenResponse,
    UserCreateRequest,
    UserResponse,
)

router = APIRouter(prefix="/auth", tags=["Auth"])
logger = logging.getLogger("valetiq.http.security")


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(rate_limit("auth_login", max_requests=20, window_sec=60))])
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)):
    user = (await db.execute(select(User).where(User.email == payload.email))).scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash) or not user.is_active:
        logger.info("Authentication failed")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_CREDENTIALS", "message": "Invalid email or password"},
        )

    access = create_token(user.user_id, user.role.value, user.business_id, token_type="access")
    refresh = create_token(user.user_id, user.role.value, user.business_id, token_type="refresh")
    return TokenResponse(
        access_token=access,
        refresh_token=refresh,
        role=user.role,
        business_id=user.business_id,
        user_id=user.user_id,
    )


@router.post("/refresh", response_model=TokenResponse, dependencies=[Depends(rate_limit("auth_refresh", max_requests=30))])
async def refresh_token(payload: RefreshRequest, db: AsyncSession = Depends(get_db)):
    user, claims = await authenticated_user(db, payload.refresh_token, kind="refresh", lock_account=True)
    try:
        redis = await get_redis()
        unused = await redis.set(f"refresh-used:{ticket_digest(payload.refresh_token)}", "1",
                                 ex=max(1, int(claims["exp"] - time.time()) + 1), nx=True)
    except RedisError:
        raise HTTPException(503, detail={"code": "AUTH_UNAVAILABLE", "message": "Token renewal temporarily unavailable"}) from None
    if not unused:
        logger.info("Refresh credential reuse declined")
        raise HTTPException(401, detail={"code": "REFRESH_REPLAY", "message": "Refresh credential was already used"})

    access = create_token(user.user_id, user.role.value, user.business_id, token_type="access")
    refresh = create_token(user.user_id, user.role.value, user.business_id, token_type="refresh")
    await db.commit()
    return TokenResponse(
        access_token=access,
        refresh_token=refresh,
        role=user.role,
        business_id=user.business_id,
        user_id=user.user_id,
    )


@router.get("/me", response_model=UserResponse)
async def me(current_user: User = Depends(get_current_user)):
    return UserResponse(
        user_id=current_user.user_id,
        email=current_user.email,
        phone=current_user.phone,
        role=current_user.role,
        business_id=current_user.business_id,
        is_active=current_user.is_active,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    locked_user = await db.scalar(select(User).where(User.user_id == user.user_id)
                                  .with_for_update().execution_options(populate_existing=True))
    if locked_user is None:
        return
    locked_user.auth_revoked_at = datetime.now(timezone.utc)
    audit(db, "STAFF_TOKENS_REVOKED", actor_type="STAFF", actor_id=locked_user.user_id, business_id=locked_user.business_id)
    await db.commit()


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: UserCreateRequest,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.BUSINESS_ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role == UserRole.BUSINESS_ADMIN:
        if payload.role == UserRole.SUPER_ADMIN:
            raise HTTPException(status_code=403, detail={"code": "FORBIDDEN", "message": "Cannot create SUPER_ADMIN"})
        target_biz = payload.business_id or current_user.business_id
        if target_biz:
            assert_business_access(current_user, target_biz)
    else:
        target_biz = payload.business_id
    if payload.role != UserRole.SUPER_ADMIN and not target_biz:
        raise HTTPException(400, detail={"code": "BUSINESS_REQUIRED", "message": "Staff must belong to a business"})

    existing = (await db.execute(select(User).where((User.email == payload.email) | (User.phone == payload.phone)))).scalar_one_or_none()
    if existing is not None:
        raise ConflictError("USER_EXISTS", "Email or phone already registered")

    user = User(
        email=payload.email,
        phone=payload.phone,
        password_hash=hash_password(payload.password),
        role=payload.role,
        business_id=target_biz,
    )
    db.add(user)
    await db.flush()

    if payload.role == UserRole.VALET:
        if not target_biz:
            raise HTTPException(status_code=400, detail={"code": "BUSINESS_REQUIRED", "message": "Valet must belong to a business"})
        db.add(
            ValetStaff(
                user_id=user.user_id,
                business_id=target_biz,
                employee_name=payload.employee_name or payload.email.split("@")[0],
                experience_level=payload.experience_level,
            )
        )

    audit(db, "STAFF_CREATED", actor_type="STAFF", actor_id=current_user.user_id,
          business_id=target_biz, user_id=user.user_id, role=user.role.value)
    await db.commit()
    await db.refresh(user)
    return UserResponse(
        user_id=user.user_id,
        email=user.email,
        phone=user.phone,
        role=user.role,
        business_id=user.business_id,
        is_active=user.is_active,
    )
