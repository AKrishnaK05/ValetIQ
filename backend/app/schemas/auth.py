"""Authentication & User Schemas."""

from __future__ import annotations

from pydantic import BaseModel, EmailStr, Field

from app.models.enums import UserRole


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=4)


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    role: UserRole
    business_id: str | None = None
    user_id: str


class UserCreateRequest(BaseModel):
    email: EmailStr
    phone: str = Field(min_length=8, max_length=24)
    password: str = Field(min_length=6)
    role: UserRole
    business_id: str | None = None
    employee_name: str | None = None
    experience_level: str = "MID"


class UserResponse(BaseModel):
    user_id: str
    email: str
    phone: str
    role: UserRole
    business_id: str | None
    is_active: bool
