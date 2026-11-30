"""CSPRNG Handover OTP & Business Admin Override PIN Verification Service."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hmac
import secrets

from app.core.config import get_settings
from app.core.exceptions import BadRequestError, ConflictError, ForbiddenError
from app.core.security import hash_otp, verify_otp_hash, verify_password
from app.models.enums import SessionStatus
from app.models.operations import ValetSession
from app.models.tenancy import Business


def issue_handover_otp(session: ValetSession) -> str:
    settings = get_settings()
    previous_nonce = (session.otp_hash or "").partition(":")[0]
    previous = _derive_otp(session.session_id, previous_nonce)
    while True:
        nonce = secrets.token_hex(16)
        otp = _derive_otp(session.session_id, nonce)
        if otp != previous:
            break
    session.otp_hash = f"{nonce}:{hash_otp(session.session_id, otp)}"
    session.otp_expires_at = datetime.now(timezone.utc) + timedelta(seconds=settings.OTP_TTL_SECONDS)
    session.otp_attempts = 0
    return otp


def _derive_otp(session_id: str, nonce: str) -> str:
    settings = get_settings()
    digest = hmac.digest(settings.OTP_HMAC_SECRET.encode(), f"presentation:{session_id}:{nonce}".encode(), "sha256")
    return str(int.from_bytes(digest, "big") % (10 ** settings.OTP_LENGTH)).zfill(settings.OTP_LENGTH)


def present_handover_otp(session: ValetSession) -> str:
    if session.session_status != SessionStatus.READY_FOR_PICKUP:
        raise ConflictError("INVALID_STATE", "Handover code is available only during pickup")
    nonce, _ = _usable_verifier(session)
    return _derive_otp(session.session_id, nonce)


def _usable_verifier(session: ValetSession) -> tuple[str, str]:
    settings = get_settings()
    nonce, _, verifier = (session.otp_hash or "").partition(":")
    if not verifier or not session.otp_expires_at:
        raise BadRequestError("OTP_NOT_ISSUED", "Handover OTP has not been issued for this session")

    now = datetime.now(timezone.utc)
    expires_at = session.otp_expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if now >= expires_at:
        raise BadRequestError("OTP_EXPIRED", "Handover OTP has expired; please regenerate OTP")

    if session.otp_attempts >= settings.OTP_MAX_ATTEMPTS:
        raise ConflictError(
            "OTP_LOCKED",
            "Maximum OTP verification attempts exceeded; use Admin Override or regenerate OTP",
        )
    return nonce, verifier


def verify_session_otp(session: ValetSession, otp_input: str) -> None:
    _, verifier = _usable_verifier(session)
    if not verify_otp_hash(session.session_id, otp_input.strip(), verifier):
        session.otp_attempts += 1
        remaining = max(0, get_settings().OTP_MAX_ATTEMPTS - session.otp_attempts)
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
