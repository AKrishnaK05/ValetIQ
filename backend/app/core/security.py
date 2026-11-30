"""Security primitives: bcrypt password/PIN hashing, JWT issuance/verification, CSPRNG OTP."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
import bcrypt
import jwt

from app.core.config import get_settings


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


def create_token(
    subject: str,
    role: str,
    business_id: str | None,
    token_type: str = "access",
    expires_delta: timedelta | None = None,
) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    if expires_delta is None:
        expires_delta = (
            timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
            if token_type == "access"
            else timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
        )
    payload = {
        "sub": subject,
        "role": role,
        "business_id": business_id,
        "type": token_type,
        "jti": secrets.token_hex(16),
        "iat": now.timestamp(),
        "exp": int((now + expires_delta).timestamp()),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str) -> dict:
    settings = get_settings()
    return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM],
                      options={"require": ["exp", "iat", "sub", "type"]})


def generate_otp(length: int = 6) -> str:
    digits = "0123456789"
    return "".join(secrets.choice(digits) for _ in range(length))


def hash_otp(session_id: str, otp: str) -> str:
    settings = get_settings()
    msg = f"{session_id}:{otp}".encode("utf-8")
    return hmac.new(settings.OTP_HMAC_SECRET.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def verify_otp_hash(session_id: str, otp: str, expected_hash: str) -> bool:
    candidate = hash_otp(session_id, otp)
    return hmac.compare_digest(candidate, expected_hash)
