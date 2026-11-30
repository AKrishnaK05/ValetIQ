"""Redis client abstraction with graceful in-memory fallback for local/test execution."""

from __future__ import annotations

import asyncio
from collections import defaultdict
import time
from typing import Any

from app.core.config import get_settings

try:
    import redis.asyncio as aioredis  # type: ignore
except ImportError:
    aioredis = None


class InMemoryRedis:
    """Thread/async-safe subset of Redis commands for tests and Redis-free dev runs."""

    def __init__(self) -> None:
        self._store: dict[str, tuple[Any, float | None]] = {}
        self._subscribers: dict[str, list[asyncio.Queue]] = defaultdict(list)

    async def get(self, key: str) -> str | None:
        item = self._store.get(key)
        if item is None:
            return None
        val, exp = item
        if exp is not None and time.monotonic() > exp:
            self._store.pop(key, None)
            return None
        return val

    async def set(self, key: str, value: str, ex: int | None = None, nx: bool = False) -> bool:
        if nx and await self.get(key) is not None:
            return False
        exp = (time.monotonic() + ex) if ex else None
        self._store[key] = (value, exp)
        return True

    async def delete(self, *keys: str) -> int:
        removed = 0
        for k in keys:
            if k in self._store:
                self._store.pop(k, None)
                removed += 1
        return removed

    async def incr(self, key: str) -> int:
        cur = await self.get(key)
        nxt = int(cur or 0) + 1
        exp = self._store.get(key, (None, None))[1]
        self._store[key] = (str(nxt), exp)
        return nxt

    async def expire(self, key: str, seconds: int) -> bool:
        val = await self.get(key)
        if val is None:
            return False
        self._store[key] = (val, time.monotonic() + seconds)
        return True

    async def publish(self, channel: str, message: str) -> int:
        queues = self._subscribers.get(channel, [])
        for q in queues:
            await q.put(message)
        return len(queues)

    def subscribe_local(self, channel: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue()
        self._subscribers[channel].append(q)
        return q

    def unsubscribe_local(self, channel: str, q: asyncio.Queue) -> None:
        if channel in self._subscribers and q in self._subscribers[channel]:
            self._subscribers[channel].remove(q)

    async def ping(self) -> bool:
        return True


_redis_instance: Any = None


async def get_redis() -> Any:
    global _redis_instance
    if _redis_instance is not None:
        return _redis_instance

    settings = get_settings()
    if aioredis is not None:
        try:
            client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
            await client.ping()
            _redis_instance = client
            return _redis_instance
        except Exception:
            pass

    _redis_instance = InMemoryRedis()
    return _redis_instance


def set_redis_override(client: Any) -> None:
    global _redis_instance
    _redis_instance = client
