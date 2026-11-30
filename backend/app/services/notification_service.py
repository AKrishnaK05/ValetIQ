"""Channel-independent customer notification dispatcher & retrieval reminder scheduling."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import logging
from uuid import NAMESPACE_URL, uuid5
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import SessionStatus
from app.models.operations import NotificationLog, RetrievalReminder, ValetSession
from app.models.tenancy import Business
from app.services.event_bus import commit_with_realtime, stage_realtime

logger = logging.getLogger("valetiq.http.reminders")
MAX_REMINDER_ATTEMPTS = 5


async def dispatch_customer_notification(
    db: AsyncSession,
    *,
    session_id: str,
    template_name: str,
    payload: dict,
    delivery_status: str = "SENT",
    notification_id: str | None = None,
) -> NotificationLog:
    """
    Persist an IN_APP customer notification and broadcast it to the customer WebSocket.
    """
    entry = NotificationLog(
        **({"notification_id": notification_id} if notification_id is not None else {}),
        session_id=session_id,
        channel="IN_APP",
        template_name=template_name,
        external_message_id=None,
        delivery_status=delivery_status,
        payload=payload,
        sent_at=datetime.now(timezone.utc),
    )
    db.add(entry)

    stage_realtime(db, f"customer:{session_id}", "notification.new",
                   {"session_id": session_id, "template": template_name})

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
    """Claim and persist in-app delivery inside a short transaction per reminder."""
    now = datetime.now(timezone.utc)
    due_stmt = select(RetrievalReminder.reminder_id, ValetSession.business_id).join(
        ValetSession, ValetSession.session_id == RetrievalReminder.session_id
    ).where(
        RetrievalReminder.status == "SCHEDULED",
        RetrievalReminder.scheduled_for <= now,
    ).order_by(RetrievalReminder.scheduled_for, RetrievalReminder.reminder_id).limit(50)
    due_reminders = (await db.execute(due_stmt)).all()
    processed = 0
    for reminder_id, business_id in due_reminders:
        owner = await db.scalar(select(Business.business_id).where(Business.business_id == business_id)
                                .with_for_update(skip_locked=True))
        if not owner:
            await db.rollback()
            continue
        reminder = await db.scalar(select(RetrievalReminder).where(
            RetrievalReminder.reminder_id == reminder_id,
            RetrievalReminder.status == "SCHEDULED", RetrievalReminder.scheduled_for <= now,
        ).with_for_update(skip_locked=True).execution_options(populate_existing=True))
        if reminder is None:
            await db.rollback()
            continue
        session = await db.get(ValetSession, reminder.session_id, populate_existing=True)
        if session is None or session.session_status != SessionStatus.PARKED:
            reminder.status = "CANCELLED"
            reminder.cancelled_at = now
            reminder.cancelled_reason = "SESSION_NO_LONGER_PARKED"
        else:
            try:
                async with db.begin_nested():
                    await dispatch_customer_notification(
                        db, session_id=session.session_id, template_name="RETRIEVAL_REMINDER",
                        payload={"ticket_code": session.ticket_code},
                        notification_id=str(uuid5(NAMESPACE_URL, f"valetiq:reminder:{reminder_id}")),
                    )
                    reminder.status = "SENT"
                    reminder.sent_at = now
                processed += 1
            except Exception as error:
                db.info.pop("realtime", None)
                reminder = await db.get(RetrievalReminder, reminder_id, populate_existing=True)
                reminder.retry_count += 1
                if reminder.retry_count >= MAX_REMINDER_ATTEMPTS:
                    reminder.status = "CANCELLED"
                    reminder.cancelled_at = now
                    reminder.cancelled_reason = "RETRY_EXHAUSTED"
                else:
                    reminder.scheduled_for = now + timedelta(seconds=30 * (2 ** (reminder.retry_count - 1)))
                logger.warning("Reminder delivery deferred (%s)", type(error).__name__)
        await commit_with_realtime(db)
    return processed
