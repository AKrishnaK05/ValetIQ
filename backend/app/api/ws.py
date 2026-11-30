"""WebSocket endpoints for real-time Valet Staff and Business Admin updates."""

from __future__ import annotations

import asyncio
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status
import jwt

from app.core.redis_client import InMemoryRedis, get_redis
from app.core.security import decode_token
from app.database.session import AsyncSessionLocal
from app.models.operations import ValetSession
from app.models.users import ValetStaff
from sqlalchemy import select

ws_router = APIRouter(tags=["WebSockets"])


async def _relay_channel(websocket: WebSocket, channel: str) -> None:
    await websocket.accept()
    redis = await get_redis()

    if isinstance(redis, InMemoryRedis):
        q = redis.subscribe_local(channel)
        try:
            while True:
                msg = await q.get()
                await websocket.send_text(msg)
        except WebSocketDisconnect:
            redis.unsubscribe_local(channel, q)
    else:
        pubsub = redis.pubsub()
        await pubsub.subscribe(channel)
        try:
            while True:
                message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if message and message.get("data"):
                    await websocket.send_text(str(message["data"]))
                await asyncio.sleep(0.05)
        except WebSocketDisconnect:
            await pubsub.unsubscribe(channel)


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
