"""FastAPI authentication, RBAC, and multi-tenant isolation dependencies."""

from __future__ import annotations

from datetime import timezone
import time
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenError
from app.core.security import decode_token
from app.database.session import get_db
from app.models.enums import UserRole
from app.models.tenancy import Business
from app.models.users import User

bearer_scheme = HTTPBearer(auto_error=False)


def token_revoked(user: User, issued_at: float) -> bool:
    revoked = user.auth_revoked_at
    return bool(revoked and issued_at <= revoked.replace(tzinfo=revoked.tzinfo or timezone.utc).timestamp())


async def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if creds is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "NOT_AUTHENTICATED", "message": "Missing bearer token"},
        )
    user, _ = await authenticated_user(db, creds.credentials)
    request.state.security_actor = {"actor_id": user.user_id, "business_id": user.business_id, "role": user.role.value}
    return user


async def authenticated_user(
    db: AsyncSession, token: str, *, kind: str = "access", lock_account: bool = False,
) -> tuple[User, dict]:
    try:
        payload = decode_token(token)
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN", "message": "Invalid or expired credential"},
        ) from None

    if payload.get("type") != kind:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN_TYPE", "message": f"{kind.capitalize()} token required"},
        )

    user_id = payload.get("sub")
    query = select(User).where(User.user_id == user_id, User.is_active.is_(True))
    if lock_account:
        query = query.with_for_update().execution_options(populate_existing=True)
    user = await db.scalar(query)
    if time.time() >= payload["exp"]:
        raise HTTPException(401, detail={"code": "INVALID_TOKEN", "message": "Invalid or expired credential"})
    if (user is None or user.role.value != payload.get("role") or user.business_id != payload.get("business_id")
            or token_revoked(user, float(payload["iat"]))):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "ACCOUNT_CHANGED", "message": "Account is unavailable or its scope has changed"},
        )
    if user.role != UserRole.SUPER_ADMIN and (
        not user.business_id or not await db.scalar(select(Business.is_active).where(Business.business_id == user.business_id))
    ):
        raise ForbiddenError("TENANT_REQUIRED", "An active business membership is required")
    return user, payload


def require_roles(*allowed_roles: UserRole):
    async def _guard(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed_roles:
            raise ForbiddenError("ROLE_FORBIDDEN", f"Role {user.role.value} is not authorized for this action")
        return user

    return _guard


def assert_business_access(user: User, target_business_id: str) -> None:
    """Enforce tenant isolation: only SUPER_ADMIN can access across businesses."""
    if user.role == UserRole.SUPER_ADMIN:
        return
    if not user.business_id or user.business_id != target_business_id:
        raise ForbiddenError("TENANT_ISOLATION_VIOLATION", "Access restricted to your assigned business")
