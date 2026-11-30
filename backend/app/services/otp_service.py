"""CSPRNG Handover OTP & Business Admin Override PIN Verification Service."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.core.config import get_settings
from app.core.exceptions import BadRequestError, ConflictError, ForbiddenError
from app.core.security import generate_otp, hash_otp, verify_otp_hash, verify_password
from app.models.operations import ValetSession
from app.models.tenancy import Business


def issue_handover_otp(session: ValetSession) -> str:
    settings = get_settings()
    otp = generate_otp(settings.OTP_LENGTH)
    session.otp_hash = hash_otp(session.session_id, otp)
    session.otp_expires_at = datetime.now(timezone.utc) + timedelta(seconds=settings.OTP_TTL_SECONDS)
    session.otp_attempts = 0
    return otp


def verify_session_otp(session: ValetSession, otp_input: str) -> None:
    settings = get_settings()
    if not session.otp_hash or not session.otp_expires_at:
        raise BadRequestError("OTP_NOT_ISSUED", "Handover OTP has not been issued for this session")

    now = datetime.now(timezone.utc)
    expires_at = session.otp_expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if now > expires_at:
        raise BadRequestError("OTP_EXPIRED", "Handover OTP has expired; please regenerate OTP")

    if session.otp_attempts >= settings.OTP_MAX_ATTEMPTS:
        raise ConflictError(
            "OTP_LOCKED",
            "Maximum OTP verification attempts exceeded; use Admin Override or regenerate OTP",
        )

    if not verify_otp_hash(session.session_id, otp_input.strip(), session.otp_hash):
        session.otp_attempts += 1
        remaining = max(0, settings.OTP_MAX_ATTEMPTS - session.otp_attempts)
        raise BadRequestError(
            "OTP_INVALID",
            f"Incorrect OTP. {remaining} attempts remaining.",
            {"attempts_remaining": remaining},
        )


def verify_admin_override_pin(business: Business, pin_input: str) -> None:
    if not business.admin_override_pin_hash:
        raise BadRequestError("ADMIN_PIN_NOT_CONFIGURED", "Business Admin override PIN is not configured")
    if not verify_password(pin_input.strip(), business.admin_override_pin_hash):
        raise ForbiddenError("INVALID_ADMIN_PIN", "Invalid Business Admin override PIN")
