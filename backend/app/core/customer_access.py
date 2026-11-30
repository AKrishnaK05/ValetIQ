"""Account-free ticket credential verification."""

from datetime import datetime, timedelta, timezone
from hashlib import sha256
import secrets

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.dependencies import bearer_scheme
from app.core.resources import locked_session
from app.database.session import get_db
from app.models.enums import SessionStatus
from app.models.operations import ValetSession


def ticket_digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def new_ticket_token() -> str:
    return secrets.token_urlsafe(32)


def ticket_live(session: ValetSession) -> bool:
    if not session.customer_token or session.session_status == SessionStatus.CANCELLED:
        return False
    if session.session_status != SessionStatus.COMPLETED:
        return True
    completed = session.handover_timestamp
    return bool(completed and datetime.now(timezone.utc) <
                completed.replace(tzinfo=completed.tzinfo or timezone.utc)
                + timedelta(hours=get_settings().CUSTOMER_FEEDBACK_HOURS))


def invalid_ticket() -> HTTPException:
    return HTTPException(401, detail={"code": "TICKET_UNAVAILABLE", "message": "Ticket credential unavailable or expired"})


async def customer_ticket(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> ValetSession:
    if creds is None:
        raise invalid_ticket()
    session = await db.scalar(select(ValetSession).where(
        ValetSession.customer_token == ticket_digest(creds.credentials)
    ))
    if session is None or not ticket_live(session):
        raise invalid_ticket()
    return session


async def locked_ticket(db: AsyncSession, ticket: ValetSession) -> ValetSession:
    digest = ticket.customer_token
    session = await locked_session(db, ticket.session_id)
    if session.customer_token != digest or not ticket_live(session):
        raise invalid_ticket()
    return session
