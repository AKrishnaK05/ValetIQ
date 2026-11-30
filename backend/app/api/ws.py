"""WebSocket endpoints for real-time Valet Staff and Business Admin updates."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import suppress
import json
import logging
import secrets
import time
from typing import Literal

from pydantic import BaseModel, Field
import jwt
from fastapi import APIRouter, Depends, HTTPException, Response, WebSocket, WebSocketDisconnect, status
from fastapi.security import HTTPAuthorizationCredentials
from starlette.websockets import WebSocketState

from app.core.redis_client import InMemoryRedis, RedisError, RedisUnavailable, get_redis
from app.core.customer_access import customer_ticket, ticket_digest, ticket_live
from app.core.dependencies import assert_business_access, bearer_scheme, get_current_user, token_revoked
from app.core.exceptions import ForbiddenError
from app.core.rate_limit import rate_limit
from app.core.resources import ADMIN_ROLES
from app.core.security import decode_token
from app.database.session import AsyncSessionLocal, get_db
from app.models.enums import UserRole
from app.models.operations import ValetSession
from app.models.tenancy import Business
from app.models.users import User, ValetStaff
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

ws_router = APIRouter(tags=["WebSockets"])
logger = logging.getLogger("valetiq.http.security")
PROTOCOL = "valetiq.v1"
TICKET_TTL = 30
REVALIDATE_SECONDS = 3


class StaffSubscription(BaseModel):
    scope: Literal["admin", "valet"]
    business_id: str | None = Field(default=None, max_length=36)


async def _issue_ticket(response: Response, state: dict) -> dict:
    value = secrets.token_urlsafe(32)
    try:
        redis = await get_redis()
        await redis.set(f"socket-ticket:{ticket_digest(value)}", json.dumps(state), ex=TICKET_TTL)
    except RedisError:
        raise HTTPException(503, detail={"code": "REALTIME_UNAVAILABLE", "message": "Realtime temporarily unavailable"}) from None
    response.headers["Cache-Control"] = "private, no-store"
    return {"ticket": value, "expires_in": TICKET_TTL, "protocol": PROTOCOL}


@ws_router.post("/api/v1/ws-ticket", dependencies=[Depends(rate_limit("staff_ws_ticket", max_requests=30))])
async def mint_staff_ticket(
    payload: StaffSubscription,
    response: Response,
    user: User = Depends(get_current_user),
    creds: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
):
    if payload.scope == "admin":
        if user.role not in ADMIN_ROLES or not payload.business_id:
            raise ForbiddenError("REALTIME_SCOPE", "An administrator and selected business are required")
        assert_business_access(user, payload.business_id)
        business = await db.get(Business, payload.business_id)
        if business is None or not business.is_active:
            raise ForbiddenError("REALTIME_SCOPE", "Business subscription unavailable")
        path, channel = f"/ws/admin/{payload.business_id}", f"admin:{payload.business_id}"
    else:
        if user.role != UserRole.VALET or payload.business_id is not None:
            raise ForbiddenError("REALTIME_SCOPE", "Only a valet may subscribe to their assigned queue")
        valet = await db.scalar(select(ValetStaff).where(
            ValetStaff.user_id == user.user_id, ValetStaff.business_id == user.business_id
        ))
        if valet is None:
            raise ForbiddenError("REALTIME_SCOPE", "Valet subscription unavailable")
        path, channel = "/ws/valet", f"valet:{valet.valet_id}"
    try:
        claims = decode_token(creds.credentials)
    except jwt.PyJWTError:
        raise HTTPException(401, detail={"code": "INVALID_TOKEN", "message": "Invalid or expired credential"}) from None
    return await _issue_ticket(response, {
        "path": path, "channel": channel, "actor": user.user_id, "role": user.role.value,
        "tenant": user.business_id, "exp": claims["exp"], "iat": claims["iat"],
    })


@ws_router.post("/api/customer/ws-ticket", dependencies=[Depends(rate_limit("customer_ws_ticket", max_requests=30))])
async def mint_customer_ticket(response: Response, ticket: ValetSession = Depends(customer_ticket)):
    return await _issue_ticket(response, {
        "path": "/ws/customer", "channel": f"customer:{ticket.session_id}",
        "session": ticket.session_id, "digest": ticket.customer_token,
    })


async def _subscription_valid(state: dict) -> bool:
    async with AsyncSessionLocal() as db:
        if "session" in state:
            ticket = await db.get(ValetSession, state["session"])
            return bool(ticket and ticket.customer_token == state["digest"] and ticket_live(ticket))
        if time.time() >= state["exp"]:
            return False
        user = await db.get(User, state["actor"])
        if (not user or not user.is_active or user.role.value != state["role"]
                or user.business_id != state["tenant"] or token_revoked(user, state["iat"])):
            return False
        prefix, resource = state["channel"].split(":", 1)
        if prefix == "admin":
            business = await db.get(Business, resource)
            return bool(business and business.is_active and user.role in ADMIN_ROLES
                        and (user.role == UserRole.SUPER_ADMIN or user.business_id == resource))
        valet = await db.get(ValetStaff, resource)
        business = await db.get(Business, user.business_id)
        return bool(business and business.is_active and valet and user.role == UserRole.VALET
                    and valet.user_id == user.user_id and valet.business_id == user.business_id)



async def _relay_messages(websocket: WebSocket, next_message: Callable[[], Awaitable[str | None]], state: dict) -> None:
    await websocket.accept(subprotocol=PROTOCOL)

    async def send() -> None:
        while True:
            message = await next_message()
            if message is not None:
                await websocket.send_text(message)

    async def receive_until_disconnect() -> None:
        while (await websocket.receive())["type"] != "websocket.disconnect":
            pass

    async def revalidate() -> None:
        while True:
            interval = min(REVALIDATE_SECONDS, max(0.0, state["exp"] - time.time())) if "exp" in state else REVALIDATE_SECONDS
            await asyncio.sleep(interval)
            if not await _subscription_valid(state):
                await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
                return

    tasks = tuple(asyncio.create_task(job()) for job in (send, receive_until_disconnect, revalidate))
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def _relay_channel(websocket: WebSocket) -> None:
    try:
        protocols = websocket.scope.get("subprotocols", [])
        if websocket.scope.get("query_string") or len(protocols) != 2 or protocols[0] != PROTOCOL or len(protocols[1]) != 43:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        redis = await get_redis()
        raw = await redis.getdel(f"socket-ticket:{ticket_digest(protocols[1])}")
        state = json.loads(raw) if raw else None
        if not state or websocket.url.path != state["path"] or not await _subscription_valid(state):
            logger.info("WebSocket subscription declined")
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        channel = state["channel"]
        if isinstance(redis, InMemoryRedis):
            queue = redis.subscribe_local(channel)
            try:
                await _relay_messages(websocket, queue.get, state)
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

            await _relay_messages(websocket, next_message, state)
    except WebSocketDisconnect:
        return
    except (RedisError, SQLAlchemyError, OSError, TimeoutError):
        logger.warning("Realtime dependency unavailable")
        with suppress(WebSocketDisconnect, RuntimeError):
            if websocket.application_state == WebSocketState.CONNECTING:
                await websocket.accept(subprotocol=PROTOCOL)
            await websocket.close(code=status.WS_1013_TRY_AGAIN_LATER)


@ws_router.websocket("/ws/valet")
@ws_router.websocket("/ws/customer")
@ws_router.websocket("/ws/admin/{business_id}")
async def subscribe(websocket: WebSocket):
    await _relay_channel(websocket)
