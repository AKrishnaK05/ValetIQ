"""FastAPI authentication, RBAC, and multi-tenant isolation dependencies."""

from __future__ import annotations

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenError
from app.core.security import decode_token
from app.database.session import get_db
from app.models.enums import UserRole
from app.models.users import User

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if creds is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "NOT_AUTHENTICATED", "message": "Missing bearer token"},
        )
    try:
        payload = decode_token(creds.credentials)
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN", "message": f"Invalid or expired token: {exc}"},
        ) from exc

    if payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN_TYPE", "message": "Access token required"},
        )

    user_id = payload.get("sub")
    res = await db.execute(select(User).where(User.user_id == user_id, User.is_active.is_(True)))
    user = res.scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "USER_NOT_FOUND", "message": "User inactive or not found"},
        )
    return user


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
    if user.business_id != target_business_id:
        raise ForbiddenError("TENANT_ISOLATION_VIOLATION", "Access restricted to your assigned business")
