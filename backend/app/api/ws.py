"""WebSocket endpoints for real-time Valet Staff and Business Admin updates."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import suppress
import logging
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status
from starlette.websockets import WebSocketState
import jwt

from app.core.redis_client import InMemoryRedis, RedisError, RedisUnavailable, get_redis
from app.core.security import decode_token
from app.database.session import AsyncSessionLocal
from app.models.operations import ValetSession
from app.models.users import ValetStaff
from sqlalchemy import select

ws_router = APIRouter(tags=["WebSockets"])
logger = logging.getLogger(__name__)


async def _relay_messages(websocket: WebSocket, next_message: Callable[[], Awaitable[str | None]]) -> None:
    await websocket.accept()

    async def send() -> None:
        while True:
            message = await next_message()
            if message is not None:
                await websocket.send_text(message)

    async def receive_until_disconnect() -> None:
        while (await websocket.receive())["type"] != "websocket.disconnect":
            pass

    tasks = (asyncio.create_task(send()), asyncio.create_task(receive_until_disconnect()))
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def _relay_channel(websocket: WebSocket, channel: str) -> None:
    try:
        redis = await get_redis()
        if isinstance(redis, InMemoryRedis):
            queue = redis.subscribe_local(channel)
            try:
                await _relay_messages(websocket, queue.get)
            finally:
                redis.unsubscribe_local(channel, queue)
            return

        async with redis.pubsub() as pubsub:
            await pubsub.subscribe(channel)
            ack = await pubsub.get_message(timeout=0.75)
            if not ack or ack.get("type") != "subscribe":
                raise RedisUnavailable("Redis did not acknowledge subscription.")

            async def next_message() -> str | None:
                message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=0.5)
                return str(message["data"]) if message else None

            await _relay_messages(websocket, next_message)
    except WebSocketDisconnect:
        return
    except RedisError:
        logger.warning("Redis WebSocket subscription unavailable")
        with suppress(WebSocketDisconnect, RuntimeError):
            if websocket.application_state == WebSocketState.CONNECTING:
                await websocket.accept()
            await websocket.close(code=status.WS_1013_TRY_AGAIN_LATER)


@ws_router.websocket("/ws/valet")
async def valet_ws(websocket: WebSocket, token: str):
    try:
        claims = decode_token(token)
    except jwt.PyJWTError:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    async with AsyncSessionLocal() as db:
        valet = (await db.execute(select(ValetStaff).where(ValetStaff.user_id == claims.get("sub")))).scalar_one_or_none()
    if valet is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    valet_channel = f"valet:{valet.valet_id}"
    await _relay_channel(websocket, valet_channel)


@ws_router.websocket("/ws/admin/{business_id}")
async def admin_ws(websocket: WebSocket, business_id: str, token: str):
    try:
        claims = decode_token(token)
    except jwt.PyJWTError:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    if claims.get("role") != "SUPER_ADMIN" and claims.get("business_id") != business_id:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    await _relay_channel(websocket, f"admin:{business_id}")


@ws_router.websocket("/ws/customer/{token}")
async def customer_ws(websocket: WebSocket, token: str):
    async with AsyncSessionLocal() as db:
        session = (
            await db.execute(select(ValetSession).where(ValetSession.customer_token == token))
        ).scalar_one_or_none()
    if session is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    await _relay_channel(websocket, f"customer:{token}")
