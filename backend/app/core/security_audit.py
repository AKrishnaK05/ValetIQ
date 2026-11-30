"""Redacted operational security audit events."""

from contextvars import ContextVar

from app.models.operations import AuditLog

request_id: ContextVar[str | None] = ContextVar("security_request_id", default=None)


def audit(db, action: str, *, actor_type: str, actor_id: str, business_id=None, session_id=None, **details) -> None:
    db.add(AuditLog(
        action=action, actor_type=actor_type, actor_id=actor_id,
        business_id=business_id, session_id=session_id, details={**details, "request_id": request_id.get()},
    ))
