"""Standalone controlled process for durable in-app retrieval reminders."""

import asyncio
import logging

from app.core.config import get_settings
from app.core.redis_client import close_redis
from app.database.session import AsyncSessionLocal, engine
from app.services.notification_service import process_due_reminders


async def run() -> None:
    settings = get_settings()
    settings.validate_deployment()
    if not settings.ENABLE_BACKGROUND_WORKERS:
        raise SystemExit("Enable reminders explicitly before starting the worker.")
    try:
        while True:
            try:
                async with AsyncSessionLocal() as db:
                    await process_due_reminders(db)
            except Exception as error:
                logging.warning("Reminder iteration failed (%s)", type(error).__name__)
            await asyncio.sleep(settings.REMINDER_POLL_INTERVAL_SEC)
    finally:
        await close_redis()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run())
