"""Redis-backed fixed-window HTTP rate limiter dependency."""

from __future__ import annotations

from fastapi import HTTPException, Request, status

from app.core.config import get_settings
from app.core.redis_client import RedisError, increment_window


async def enforce_admin_pin_budget(business_id: str) -> None:
    try:
        count = await increment_window(f"rl:venue-pin:{business_id}", 300)
    except RedisError:
        raise HTTPException(503, detail={"code": "RATE_LIMIT_UNAVAILABLE", "message": "Request protection unavailable"}) from None
    if count > 12:
        raise HTTPException(429, detail={"code": "RATE_LIMIT_EXCEEDED", "message": "Venue PIN attempt limit reached"},
                            headers={"Retry-After": "300"})


def rate_limit(scope: str, max_requests: int | None = None, window_sec: int = 60):
    async def _limiter(request: Request) -> None:
        settings = get_settings()
        if not settings.RATE_LIMIT_ENABLED:
            return

        limit = max_requests or settings.RATE_LIMIT_LOGIN_PER_MIN
        client_ip = request.client.host if request.client else "unknown"
        key = f"rl:{scope}:{client_ip}"
        try:
            current = await increment_window(key, window_sec)
        except RedisError:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={"code": "RATE_LIMIT_UNAVAILABLE", "message": "Request protection is temporarily unavailable."},
                headers={"Retry-After": "1"},
            ) from None
        if current > limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail={"code": "RATE_LIMIT_EXCEEDED", "message": f"Too many requests for {scope}. Try again shortly."},
                headers={"Retry-After": str(window_sec)},
            )

    return _limiter
