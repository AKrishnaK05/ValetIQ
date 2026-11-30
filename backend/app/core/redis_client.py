"""Shared Redis connections and the explicit single-process development substitute."""

from __future__ import annotations

import asyncio
from collections import defaultdict
import time

from app.core.config import get_settings

try:
    from redis.asyncio import Redis
    from redis.asyncio.retry import Retry
    from redis.backoff import NoBackoff
    from redis.exceptions import RedisError
except ImportError:
    Redis = None

    class RedisError(Exception):
        pass


class RedisUnavailable(RedisError):
    """The configured Redis dependency cannot be used."""


_INCREMENT_WINDOW = """
local count = redis.call('INCR', KEYS[1])
if redis.call('TTL', KEYS[1]) == -1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
return count
"""


class InMemoryRedis:
    """Single-event-loop substitute for tests and explicitly Redis-free development."""

    def __init__(self) -> None:
        self._windows: dict[str, tuple[int, float]] = {}
        self._credentials: dict[str, tuple[str, float]] = {}
        self._subscribers: dict[str, set[asyncio.Queue[str]]] = defaultdict(set)

    async def increment_window(self, key: str, seconds: int) -> int:
        now = time.monotonic()
        count, expiry = self._windows.get(key, (0, now))
        if expiry <= now:
            count, expiry = 0, now + seconds
        self._windows[key] = (count + 1, expiry)
        return count + 1

    async def publish(self, channel: str, message: str) -> int:
        queues = self._subscribers.get(channel, set())
        for queue in queues:
            queue.put_nowait(message)
        return len(queues)

    def subscribe_local(self, channel: str) -> asyncio.Queue[str]:
        queue: asyncio.Queue[str] = asyncio.Queue()
        self._subscribers[channel].add(queue)
        return queue

    def unsubscribe_local(self, channel: str, queue: asyncio.Queue[str]) -> None:
        self._subscribers[channel].discard(queue)
        if not self._subscribers[channel]:
            del self._subscribers[channel]

    async def ping(self) -> bool:
        return True

    async def set(self, key: str, value: str, *, ex: int, nx: bool = False) -> bool:
        now = time.monotonic()
        self._credentials = {k: item for k, item in self._credentials.items() if item[1] > now}
        if nx and key in self._credentials:
            return False
        self._credentials[key] = (value, now + ex)
        return True

    async def getdel(self, key: str) -> str | None:
        item = self._credentials.pop(key, None)
        return item[0] if item is not None and item[1] > time.monotonic() else None


_redis_instance: Redis | InMemoryRedis | None = None
_redis_override: InMemoryRedis | None = None


async def get_redis() -> Redis | InMemoryRedis:
    global _redis_instance
    settings = get_settings()
    local_mode = settings.APP_ENV.lower() in {"development", "test"}
    if _redis_override is not None and local_mode:
        return _redis_override
    if settings.REDIS_MODE == "memory":
        if not local_mode:
            raise RedisUnavailable("In-memory Redis is disabled in this environment.")
        if _redis_instance is None:
            _redis_instance = InMemoryRedis()
    elif _redis_instance is None or isinstance(_redis_instance, InMemoryRedis):
        if Redis is None:
            raise RedisUnavailable("The Redis client package is unavailable.")
        try:
            _redis_instance = Redis.from_url(
                settings.REDIS_URL,
                decode_responses=True,
                socket_connect_timeout=1,
                socket_timeout=1,
                health_check_interval=15,
                # A timed-out write may have succeeded. Let the next request reconnect.
                retry=Retry(NoBackoff(), 0),
            )
        except (TypeError, ValueError) as error:
            raise RedisUnavailable("The Redis connection configuration is invalid.") from error
    return _redis_instance


async def increment_window(key: str, seconds: int) -> int:
    client = await get_redis()
    if isinstance(client, InMemoryRedis):
        return await client.increment_window(key, seconds)
    return int(await client.eval(_INCREMENT_WINDOW, 1, key, seconds))


async def close_redis() -> None:
    global _redis_instance
    instance, _redis_instance = _redis_instance, None
    if instance is not None and not isinstance(instance, InMemoryRedis):
        await instance.aclose()


def set_redis_override(client: InMemoryRedis | None) -> None:
    global _redis_override
    _redis_override = client
