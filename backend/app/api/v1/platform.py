"""Platform-wide, read-only streaming health for SUPER_ADMIN."""
import asyncio
from datetime import datetime, timezone
import json
import os
from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.api.v1.warehouse import warehouse_status
from app.core.dependencies import require_roles
from app.core.redis_client import RedisError, get_redis
from app.database.session import get_db
from app.models.enums import UserRole
from app.models.operations import OutboxEvent

router = APIRouter(prefix="/platform", tags=["Platform"])


def snapshot(component, enabled, now):
    if not enabled:
        return {"status": "not_configured"}
    try:
        path = Path(os.environ.get("STREAM_STATUS_DIR", "/status")) / (component + ".json")
        data = json.loads(path.read_text(encoding="utf-8"))
        age = (now - datetime.fromisoformat(data["observed_at"])).total_seconds()
    except (OSError, ValueError, TypeError, KeyError):
        return {"status": "unknown"}
    return data if 0 <= age <= 60 else {"status": "unknown", "observed_at": data["observed_at"]}


@router.get("/health", dependencies=[Depends(require_roles(UserRole.SUPER_ADMIN))])
async def platform_health(db: AsyncSession = Depends(get_db)):
    now = datetime.now(timezone.utc)
    enabled = os.environ.get("STREAMING_ENABLED", "").lower() == "true"
    event = OutboxEvent
    pending = event.published_at.is_(None) & event.failed_at.is_(None)
    confirmed = event.kafka_offset.is_not(None)
    oldest, backlog, terminal, retries, last, legacy = (await db.execute(select(
        func.min(case((pending, event.created_at))),
        func.count().filter(pending),
        func.count().filter(event.failed_at.is_not(None)),
        func.coalesce(func.sum(event.retry_count), 0),
        func.max(case((confirmed, event.published_at))),
        func.count().filter(event.published_at.is_not(None) & ~confirmed),
    ).select_from(event))).one()
    if oldest is not None and oldest.tzinfo is None:
        oldest = oldest.replace(tzinfo=timezone.utc)
    redis_status = "not_configured"
    if get_settings().REDIS_MODE == "server":
        try:
            redis = await get_redis()
            redis_status = "healthy" if await asyncio.wait_for(redis.ping(), 2) else "unavailable"
        except (RedisError, TimeoutError):
            redis_status = "unavailable"
    relay = snapshot("relay", enabled, now)
    available = relay.get("kafka_available")
    return {
        "version": 1, "observed_at": now, "database": "healthy", "redis": redis_status,
        "kafka": ("healthy" if available is True else "unavailable" if available is False else
                  "unknown" if enabled else "not_configured"),
        "relay": relay, "spark": snapshot("spark", enabled, now), "warehouse": await warehouse_status(db),
        "outbox": {"pending": backlog, "terminal": terminal, "retry_count": retries,
                   "last_confirmed_publication_at": last, "legacy_unconfirmed": legacy,
                   "oldest_pending_age_seconds": max(0, (now - oldest).total_seconds()) if oldest else None},
    }
