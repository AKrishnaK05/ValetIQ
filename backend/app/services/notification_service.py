"""Channel-independent customer notification dispatcher & retrieval reminder scheduling."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import SessionStatus
from app.models.operations import NotificationLog, RetrievalReminder, ValetSession
from app.models.tenancy import Business
from app.services.event_bus import broadcast_realtime


async def dispatch_customer_notification(
    db: AsyncSession,
    *,
    session_id: str,
    template_name: str,
    payload: dict,
    customer_token: str | None = None,
    delivery_status: str = "SENT",
) -> NotificationLog:
    """
    Persist an IN_APP customer notification and broadcast it to the customer WebSocket.
    """
    entry = NotificationLog(
        session_id=session_id,
        channel="IN_APP",
        template_name=template_name,
        external_message_id=None,
        delivery_status=delivery_status,
        payload=payload,
        sent_at=datetime.now(timezone.utc),
    )
    db.add(entry)

    if customer_token:
        await broadcast_realtime(
            f"customer:{customer_token}",
            "notification.new",
            {"session_id": session_id, "template": template_name, "payload": payload},
        )

    return entry


async def schedule_retrieval_reminder(
    db: AsyncSession,
    *,
    session_id: str,
    business: Business,
) -> RetrievalReminder | None:
    rem_cfg = business.reminder_config or {}
    if not rem_cfg.get("enabled", True):
        return None
    delay_min = int(rem_cfg.get("default_delay_minutes", 90))
    trigger_src = "ML_DEPARTURE" if rem_cfg.get("use_ml_prediction", False) else "FIXED_TIMER"
    reminder = RetrievalReminder(
        session_id=session_id,
        scheduled_for=datetime.now(timezone.utc) + timedelta(minutes=delay_min),
        status="SCHEDULED",
        trigger_source=trigger_src,
    )
    db.add(reminder)
    return reminder


async def cancel_pending_reminders(
    db: AsyncSession,
    *,
    session_id: str,
    reason: str = "CUSTOMER_REQUESTED_RETRIEVAL",
) -> int:
    stmt = select(RetrievalReminder).where(
        RetrievalReminder.session_id == session_id,
        RetrievalReminder.status == "SCHEDULED",
    )
    reminders = (await db.execute(stmt)).scalars().all()
    now = datetime.now(timezone.utc)
    for rem in reminders:
        rem.status = "CANCELLED"
        rem.cancelled_at = now
        rem.cancelled_reason = reason
    return len(reminders)


async def process_due_reminders(db: AsyncSession) -> int:
    """Background worker: dispatches due retrieval reminders for still-parked vehicles."""
    now = datetime.now(timezone.utc)
    due_stmt = select(RetrievalReminder).where(
        RetrievalReminder.status == "SCHEDULED",
        RetrievalReminder.scheduled_for <= now,
    )
    due_reminders = (await db.execute(due_stmt)).scalars().all()
    processed = 0
    for rem in due_reminders:
        session = (
            await db.execute(select(ValetSession).where(ValetSession.session_id == rem.session_id))
        ).scalar_one_or_none()
        if session is None or session.session_status != SessionStatus.PARKED:
            rem.status = "CANCELLED"
            rem.cancelled_at = now
            rem.cancelled_reason = "SESSION_NO_LONGER_PARKED"
            continue

        await dispatch_customer_notification(
            db,
            session_id=session.session_id,
            template_name="RETRIEVAL_REMINDER",
            payload={"ticket_code": session.ticket_code},
            customer_token=session.customer_token,
        )
        rem.status = "SENT"
        rem.sent_at = now
        processed += 1

    if due_reminders:
        await db.commit()
    return processed
