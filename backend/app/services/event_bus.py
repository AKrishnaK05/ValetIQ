"""Transactional Outbox writer, Audit Logger, and Real-time Redis Pub/Sub broadcaster."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import uuid
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redis_client import RedisError, get_redis
from app.core.security_audit import request_id
from app.models.operations import AuditLog, OutboxEvent
from data_engineering.event_contract import make_event

logger = logging.getLogger(__name__)


def stage_realtime(db: AsyncSession, channel: str, event_type: str, data: dict) -> None:
    db.info.setdefault("realtime", []).append((channel, event_type, data))


async def commit_with_realtime(db: AsyncSession) -> None:
    pending = db.info.pop("realtime", [])
    await db.commit()
    for channel, event_type, data in pending:
        await broadcast_realtime(channel, event_type, data)

async def record_domain_event(
    db: AsyncSession,
    *,
    aggregate_type: str,
    aggregate_id: str,
    event_type: str,
    business_id: str,
    session_id: str | None,
    payload: dict,
    source_system: str = "valetiq-backend",
    actor_type: str = "SYSTEM",
    actor_id: str = "system",
    audit_action: str | None = None,
) -> OutboxEvent:
    now = datetime.now(timezone.utc)
    event_id = str(uuid.uuid4())
    if aggregate_type != "valet_session" or session_id != aggregate_id or source_system != "valetiq-backend":
        raise ValueError("invalid_operational_event_source")
    envelope = make_event(
        event_id=event_id, event_type=event_type, business_id=business_id,
        aggregate_id=aggregate_id, event_timestamp=now.isoformat(),
        recorded_at=now.isoformat(), payload=payload,
    )
    ev = OutboxEvent(
        event_id=event_id,
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        event_type=event_type,
        payload=envelope,
        created_at=now,
    )
    db.add(ev)

    if audit_action:
        db.add(
            AuditLog(
                actor_type=actor_type,
                actor_id=actor_id,
                business_id=business_id,
                session_id=session_id,
                action=audit_action,
                details={**payload, "request_id": request_id.get()},
                created_at=now,
            )
        )

    return ev


async def broadcast_realtime(channel: str, event_type: str, data: dict) -> None:
    try:
        redis = await get_redis()
        msg = json.dumps({"type": event_type, "data": data}, default=str)
        await redis.publish(channel, msg)
    except RedisError:
        # WebSocket updates are best effort. Persisted operations remain authoritative.
        logger.warning("Redis realtime delivery unavailable")
