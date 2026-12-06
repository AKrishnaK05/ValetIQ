"""Security regressions against the disposable PostgreSQL, Redis and gateway."""

from __future__ import annotations

import asyncio
from base64 import b64decode
from datetime import datetime, timedelta, timezone
import secrets

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidStatus

from app.core.config import get_settings
from app.core.customer_access import ticket_digest
from app.core.resources import ACTIVE_ASSIGNMENT
from app.core.security import create_token, hash_password
from app.models import Business, Customer, NotificationLog, ParkingAssignment, RetrievalReminder, User, ValetAssignment, ValetSession, ValetStaff, Vehicle
from app.models.enums import BusinessType, SessionStatus, UserRole
from app.models.operations import AuditLog, OutboxEvent
from app.services import event_bus, notification_service

pytestmark = pytest.mark.anyio
PHOTO = b64decode("iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAC0lEQVR4nGNgQAYAAA4AAamRc7EAAAAASUVORK5CYII=")
RATING = {name: 5 for name in ("overall_rating", "waiting_time_rating", "staff_behavior_rating",
                               "vehicle_handling_rating", "communication_rating")}


def headers(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def realm(integration_settings):
    engine = create_async_engine(integration_settings.DATABASE_URL)
    database = async_sessionmaker(engine, expire_on_commit=False)
    suffix = secrets.token_hex(4)
    password = secrets.token_hex(18)

    async def add_user(db, role, label, business_id=None):
        user = User(
            email=f"p3-{label}-{suffix}@example.com", phone=f"+1555{secrets.randbelow(10**8):08}",
            password_hash=hash_password(password), role=role, business_id=business_id,
        )
        db.add(user)
        await db.flush()
        return user

    try:
        async with database.begin() as db:
            superuser = await add_user(db, UserRole.SUPER_ADMIN, "root")
            venues = []
            for label in ("a", "b"):
                biz = Business(business_code=f"P3-{suffix}-{label}".upper(), business_name=f"Venue {label}",
                               address="Synthetic street", business_type=BusinessType.CAFE,
                               admin_override_pin_hash=hash_password("7329"))
                db.add(biz)
                await db.flush()
                admin = await add_user(db, UserRole.BUSINESS_ADMIN, f"admin-{label}", biz.business_id)
                valet = await add_user(db, UserRole.VALET, f"valet-{label}", biz.business_id)
                db.add(ValetStaff(user_id=valet.user_id, business_id=biz.business_id,
                                  employee_name=f"Valet {label}", availability_status="AVAILABLE"))
                venues.append((biz, admin, valet))
        async with httpx.AsyncClient(base_url="http://admin_dashboard", timeout=25, trust_env=False) as client:
            yield client, database, superuser, venues, password
    finally:
        await engine.dispose()


async def call(client, method, path, code, **kwargs):
    result = await client.request(method, path, **kwargs)
    assert result.status_code == code, (method, result.status_code, code, result.headers.get("X-Request-ID"))
    return result


async def login(client, user, password):
    return (await call(client, "POST", "/api/v1/auth/login", 200,
                       json={"email": user.email, "password": password})).json()


async def facility(client, admin, name):
    return (await call(client, "POST", "/api/v1/facilities", 201, headers=admin,
                       json={"facility_name": name, "address": "Synthetic lot", "total_capacity": 4})).json()["facility_id"]


async def link(client, admin, biz, facility_id):
    await call(client, "POST", "/api/v1/facilities/link", 201, headers=admin, json={
        "business_id": biz.business_id, "facility_id": facility_id, "distance_meters": 100,
        "walking_time_sec": 60, "driving_time_sec": 30,
    })


async def intake(client, biz, plate, *, label="Guest", key=None, code=201):
    return (await call(client, "POST", "/api/customer/requests", code, json={
        "business_identifier": biz.business_code, "registration_number": plate,
        "vehicle_model": "Synthetic hatchback", "vehicle_type": "SEDAN",
        "customer_name": label, "customer_phone": "+15550119999",
    }, headers={"Idempotency-Key": key} if key else {})).json()


async def prepare_pickup(client, path, staff, guest):
    await call(client, "POST", f"{path}/collect", 200, headers=staff, json={"fuel_level_pct": 50})
    await call(client, "POST", f"{path}/confirm-parked", 200, headers=staff, json={})
    requests = await asyncio.gather(*(client.post("/api/customer/ticket/retrieve", headers=guest) for _ in range(2)))
    assert sorted(result.status_code for result in requests) == [200, 409]
    await call(client, "POST", f"{path}/retrieval-progress", 409, headers=staff, json={"stage": "READY_FOR_PICKUP"})
    for stage in ("RETRIEVING", "ON_THE_WAY", "READY_FOR_PICKUP"):
        await call(client, "POST", f"{path}/retrieval-progress", 200, headers=staff, json={"stage": stage})


async def test_two_tenant_physical_handover_and_private_media(realm):
    client, database, root, venues, password = realm
    (a, administrator_a, valet_a), (b, administrator_b, valet_b) = venues
    platform = headers((await login(client, root, password))["access_token"])
    admin_a = headers((await login(client, administrator_a, password))["access_token"])
    admin_b = headers((await login(client, administrator_b, password))["access_token"])
    staff_a = headers((await login(client, valet_a, password))["access_token"])
    staff_b = headers((await login(client, valet_b, password))["access_token"])
    private_a = await facility(client, admin_a, "Private A")
    private_b = await facility(client, admin_b, "Private B")
    shared = await facility(client, platform, "Shared lot")
    for admin, biz, private in ((admin_a, a, private_a), (admin_b, b, private_b)):
        await link(client, admin, biz, private)
        await link(client, platform, biz, shared)
        await call(client, "POST", f"/api/v1/facilities/{private}/spaces/bulk", 201, headers=admin,
                   json={"zone": "A", "row_label": "1", "start_slot": 1, "end_slot": 2})
    await call(client, "GET", f"/api/v1/facilities/{private_b}/occupancy", 403, headers=admin_a)
    await call(client, "GET", f"/api/v1/facilities/{shared}/occupancy", 200, headers=admin_a)
    shared_spaces = f"/api/v1/facilities/{shared}/spaces"
    await call(client, "POST", f"{shared_spaces}/bulk", 201, headers=platform,
               json={"zone": "Shared", "row_label": "1", "start_slot": 1, "end_slot": 1})
    for admin in (admin_a, admin_b):
        roster = (await call(client, "GET", shared_spaces, 200, headers=admin)).json()
        assert [(bay["facility_id"], bay["zone"], bay["slot_number"]) for bay in roster] == [
            (shared, "Shared", "01"),
        ]
    await call(client, "GET", f"/api/v1/facilities/{private_b}/spaces", 403, headers=admin_a)
    await call(client, "GET", shared_spaces, 403, headers=staff_a)
    for forbidden in (private_b, shared):
        await call(client, "POST", f"/api/v1/facilities/{forbidden}/spaces/bulk", 403, headers=admin_a,
                   json={"zone": "A", "row_label": "1", "start_slot": 1, "end_slot": 2})

    key = secrets.token_urlsafe(24)
    ticket_a, duplicate = await asyncio.gather(
        intake(client, a, "PHASE3A", label="Guest A", key=key),
        intake(client, a, "PHASE3A", label="Guest A", key=key),
    )
    assert duplicate["ticket_code"] == ticket_a["ticket_code"] and duplicate["customer_token"] == ticket_a["customer_token"]
    await intake(client, a, "PHASE3OTHER", key=key, code=409)
    ticket_b = await intake(client, b, "PHASE3B", label="Guest B")
    guest_a, guest_b = headers(ticket_a["customer_token"]), headers(ticket_b["customer_token"])
    async with database() as db:
        s_a = await db.scalar(select(ValetSession).where(ValetSession.ticket_code == ticket_a["ticket_code"]))
        s_b = await db.scalar(select(ValetSession).where(ValetSession.ticket_code == ticket_b["ticket_code"]))
        assert s_a.customer_token == ticket_digest(ticket_a["customer_token"])
        assert s_a.customer_id != s_b.customer_id
        assert (await db.get(Customer, s_a.customer_id)).business_id == a.business_id
        assert (await db.get(Customer, s_b.customer_id)).business_id == b.business_id
    path_a, path_b = f"/api/v1/sessions/{s_a.session_id}", f"/api/v1/sessions/{s_b.session_id}"
    await call(client, "GET", path_b, 403, headers=admin_a)
    await call(client, "GET", "/api/v1/sessions", 403, headers=admin_a, params={"business_id": b.business_id})
    await call(client, "POST", f"{path_b}/request-retrieval", 403, headers=guest_a)
    await call(client, "POST", f"{path_a}/collect", 403, headers=staff_b, json={})

    await call(client, "POST", f"{path_a}/photos", 400, headers=staff_a,
               files={"file": ("sample.png", b"not an image", "image/png")})
    await call(client, "POST", f"{path_a}/photos", 400, headers=staff_a,
               files={"file": ("large.png", b"x" * (get_settings().MAX_PHOTO_SIZE_BYTES + 1), "image/png")})
    uploaded = (await call(client, "POST", f"{path_a}/photos", 200, headers=staff_a,
                           files={"file": ("sample.png", PHOTO, "image/png")})).json()["photo_url"]
    photo_name = uploaded.rsplit("/", 1)[1]
    await call(client, "GET", uploaded, 401)
    await call(client, "GET", f"/uploads/{s_a.session_id}/{photo_name}", 401)
    await call(client, "GET", uploaded, 403, headers=admin_b)
    await call(client, "GET", f"{path_a}/photos/missing.png", 404, headers=admin_a)
    await call(client, "GET", f"{path_a}/photos/%2e%2e%2fapplication.py", 404, headers=admin_a)
    stored = await call(client, "GET", uploaded, 200, headers=admin_a)
    assert stored.headers["cache-control"] == "private, no-store" and stored.headers["content-type"] == "image/png"

    await prepare_pickup(client, path_a, staff_a, guest_a)
    await prepare_pickup(client, path_b, staff_b, guest_b)
    await call(client, "POST", f"{path_a}/cancel", 409, headers=admin_a, json={"reason": "Vehicle is in custody"})
    original = (await call(client, "GET", "/api/customer/ticket/handover-code", 200, headers=guest_a)).json()["otp"]
    await call(client, "POST", f"{path_a}/handover-code/regenerate", 200, headers=staff_a)
    code = (await call(client, "GET", "/api/customer/ticket/handover-code", 200, headers=guest_a)).json()["otp"]
    assert original != code
    await call(client, "POST", f"{path_a}/verify-handover", 401, headers=guest_a, json={"otp": code})
    await call(client, "POST", f"{path_a}/verify-handover", 403, headers=staff_b, json={"otp": code})
    await call(client, "POST", f"{path_a}/verify-handover", 400, headers=staff_a, json={"otp": original})
    code_b = (await call(client, "GET", "/api/customer/ticket/handover-code", 200, headers=guest_b)).json()["otp"]
    if code == code_b:
        await call(client, "POST", f"{path_b}/handover-code/regenerate", 200, headers=staff_b)
    await call(client, "POST", f"{path_b}/verify-handover", 400, headers=staff_b, json={"otp": code})
    async with database.begin() as db:
        expired = await db.get(ValetSession, s_b.session_id)
        expired.otp_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    await call(client, "POST", f"{path_b}/verify-handover", 400, headers=staff_b, json={"otp": code_b})
    await call(client, "POST", f"{path_b}/admin-override-handover", 403, headers=admin_a,
               json={"admin_pin": "7329", "override_reason": "Verified synthetic claimant"})
    await call(client, "POST", f"{path_b}/admin-override-handover", 200, headers=admin_b,
               json={"admin_pin": "7329", "override_reason": "Verified synthetic claimant"})
    await call(client, "GET", "/api/customer/ticket", 200, headers=guest_b)
    incident = {"admin_pin": "7329", "reason": "Verified synthetic credential incident"}
    await call(client, "POST", f"{path_b}/customer-credential", 409, headers=admin_b,
               json={**incident, "action": "rotate"})
    await call(client, "POST", f"{path_b}/customer-credential", 200, headers=admin_b,
               json={**incident, "action": "revoke"})
    await call(client, "GET", "/api/customer/ticket", 401, headers=guest_b)

    completed = await asyncio.gather(*(client.post(f"{path_a}/verify-handover", headers=staff_a,
                                                   json={"otp": code}) for _ in range(2)))
    assert sorted(item.status_code for item in completed) == [200, 409]
    await call(client, "POST", "/api/customer/ticket/review", 201, headers=guest_a, json=RATING)
    await call(client, "POST", "/api/customer/ticket/review", 409, headers=guest_a, json=RATING)
    async with database.begin() as db:
        ended = await db.get(ValetSession, s_a.session_id)
        assert ended.session_status == SessionStatus.COMPLETED and ended.otp_hash is None
        revoked = await db.get(ValetSession, s_b.session_id)
        assert revoked.session_status == SessionStatus.COMPLETED and revoked.customer_token is None
        assert await db.scalar(select(func.count()).select_from(OutboxEvent).where(
            OutboxEvent.aggregate_id == ended.session_id, OutboxEvent.event_type == "vehicle.handed_over",
        )) == 1
        assigned = await db.scalar(select(ValetStaff).where(ValetStaff.user_id == valet_a.user_id))
        assert assigned.active_assignment_count == 0
        assert await db.scalar(select(func.count()).select_from(AuditLog).where(
            AuditLog.session_id == ended.session_id, AuditLog.action == "OTP_HANDOVER_COMPLETED",
        )) == 1
        logs = (await db.scalars(select(NotificationLog).where(NotificationLog.session_id == ended.session_id))).all()
        assert all("otp" not in entry.payload for entry in logs)
        ended.handover_timestamp = datetime.now(timezone.utc) - timedelta(hours=get_settings().CUSTOMER_FEEDBACK_HOURS + 1)
        disabled = await db.get(User, administrator_a.user_id)
        disabled.is_active = False
    await call(client, "GET", "/api/customer/ticket", 401, headers=guest_a)
    await call(client, "GET", uploaded, 401, headers=admin_a)


async def staff_socket(client, credential, biz):
    result = await call(client, "POST", "/api/v1/ws-ticket", 200, headers=headers(credential),
                        json={"scope": "admin", "business_id": biz.business_id})
    claim = result.json()
    return [claim["protocol"], claim["ticket"]]


async def test_socket_scope_single_use_and_revocation(realm):
    client, database, _, venues, password = realm
    (a, admin_a, valet), (b, admin_b, _) = venues
    auth_a = await login(client, admin_a, password)
    auth_b = await login(client, admin_b, password)
    access, refresh = auth_a["access_token"], auth_a["refresh_token"]
    expired = create_token(admin_a.user_id, str(admin_a.role.value), a.business_id,
                           expires_delta=timedelta(seconds=-1))
    for credential in (refresh, expired):
        await call(client, "POST", "/api/v1/ws-ticket", 401, headers=headers(credential),
                   json={"scope": "admin", "business_id": a.business_id})
    await call(client, "POST", "/api/v1/ws-ticket", 403, headers=headers(access),
               json={"scope": "admin", "business_id": b.business_id})
    valet_token = (await login(client, valet, password))["access_token"]
    await call(client, "POST", "/api/v1/ws-ticket", 403, headers=headers(valet_token),
               json={"scope": "admin", "business_id": a.business_id})
    url_a, url_b = f"ws://admin_dashboard/ws/admin/{a.business_id}", f"ws://admin_dashboard/ws/admin/{b.business_id}"
    short_access = create_token(admin_a.user_id, admin_a.role.value, a.business_id,
                                expires_delta=timedelta(seconds=5))
    short_protocols = await staff_socket(client, short_access, a)
    async with connect(url_a, subprotocols=short_protocols, proxy=None) as short:
        with pytest.raises(ConnectionClosed) as expired_socket:
            await asyncio.wait_for(short.recv(), timeout=10)
        assert expired_socket.value.rcvd.code == 1008
    with pytest.raises(InvalidStatus):
        await connect(url_a, proxy=None)
    wrong_path = await staff_socket(client, access, a)
    with pytest.raises(InvalidStatus):
        await connect(url_b, subprotocols=wrong_path, proxy=None)
    protocols = await staff_socket(client, access, a)
    protocols_b = await staff_socket(client, auth_b["access_token"], b)
    async with connect(url_a, subprotocols=protocols, proxy=None) as ws_a, connect(
        url_b, subprotocols=protocols_b, proxy=None,
    ) as ws_b:
        with pytest.raises(InvalidStatus):
            await connect(url_a, subprotocols=protocols, proxy=None)
        ticket = await intake(client, a, "SOCKET3A")
        assert '"session.updated"' in await asyncio.wait_for(ws_a.recv(), timeout=5)
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(ws_b.recv(), timeout=0.4)
        customer = headers(ticket["customer_token"])
        claim = (await call(client, "POST", "/api/customer/ws-ticket", 200, headers=customer)).json()
        async with database() as db:
            session_id = await db.scalar(select(ValetSession.session_id).where(ValetSession.ticket_code == ticket["ticket_code"]))
        async with connect("ws://admin_dashboard/ws/customer", subprotocols=[claim["protocol"], claim["ticket"]], proxy=None) as guest:
            await call(client, "POST", f"/api/v1/sessions/{session_id}/customer-credential", 200, headers=headers(access),
                       json={"action": "revoke", "admin_pin": "7329", "reason": "Verified synthetic credential incident"})
            with pytest.raises(ConnectionClosed) as closed:
                await asyncio.wait_for(guest.recv(), timeout=8)
            assert closed.value.rcvd.code == 1008
        await call(client, "GET", "/api/customer/ticket", 401, headers=customer)
        fresh = await call(client, "POST", "/api/v1/auth/refresh", 200, json={"refresh_token": refresh})
        await call(client, "POST", "/api/v1/auth/refresh", 401, json={"refresh_token": refresh})
        await call(client, "POST", "/api/v1/auth/logout", 204, headers=headers(fresh.json()["access_token"]))
        with pytest.raises(ConnectionClosed) as closed:
            await asyncio.wait_for(ws_a.recv(), timeout=8)
        assert closed.value.rcvd.code == 1008
        async with database.begin() as db:
            changed = await db.get(User, admin_b.user_id)
            changed.role = UserRole.FACILITY_MANAGER
        with pytest.raises(ConnectionClosed) as changed_socket:
            await asyncio.wait_for(ws_b.recv(), timeout=8)
        assert changed_socket.value.rcvd.code == 1008
    await call(client, "GET", "/api/v1/auth/me", 401, headers=headers(access))
    async with database.begin() as db:
        disabled = await db.get(User, admin_b.user_id)
        disabled.is_active = False
    await call(client, "POST", "/api/v1/ws-ticket", 401, headers=headers(auth_b["access_token"]),
               json={"scope": "admin", "business_id": b.business_id})


async def test_concurrent_renewal_cannot_survive_logout(realm):
    client, database, _, venues, password = realm
    _, admin, _ = venues[0]
    auth = await login(client, admin, password)
    access, refresh = auth["access_token"], auth["refresh_token"]
    async with database.begin() as db:
        await db.scalar(select(User).where(User.user_id == admin.user_id).with_for_update())
        revoke = asyncio.create_task(client.post("/api/v1/auth/logout", headers=headers(access)))
        renew = asyncio.create_task(client.post("/api/v1/auth/refresh", json={"refresh_token": refresh}))
        finished_while_locked, _ = await asyncio.wait((revoke, renew), timeout=0.75)

    revoked, renewed = await asyncio.gather(revoke, renew)
    assert not finished_while_locked
    assert revoked.status_code == 204 and renewed.status_code in (200, 401)
    await call(client, "GET", "/api/v1/auth/me", 401, headers=headers(access))
    if renewed.status_code == 200:
        replacement = renewed.json()
        await call(client, "GET", "/api/v1/auth/me", 401, headers=headers(replacement["access_token"]))
        await call(client, "POST", "/api/v1/auth/refresh", 401, json={"refresh_token": replacement["refresh_token"]})
    await call(client, "POST", "/api/v1/auth/refresh", 401, json={"refresh_token": refresh})
    signed_in_again = await login(client, admin, password)
    await call(client, "GET", "/api/v1/auth/me", 200, headers=headers(signed_in_again["access_token"]))


async def test_shared_slot_reservation_and_availability_serialize(realm):
    client, database, root, venues, password = realm
    platform = headers((await login(client, root, password))["access_token"])
    lot = await facility(client, platform, "Shared single-space lot")
    await call(client, "POST", f"/api/v1/facilities/{lot}/spaces/bulk", 201, headers=platform,
               json={"zone": "D", "row_label": "1", "start_slot": 1, "end_slot": 1})
    sessions = []
    for index, (biz, _, valet) in enumerate(venues):
        await link(client, platform, biz, lot)
        staff = headers((await login(client, valet, password))["access_token"])
        guest_ticket = await intake(client, biz, f"SHARED0{index}")
        async with database() as db:
            session_id = await db.scalar(select(ValetSession.session_id).where(
                ValetSession.ticket_code == guest_ticket["ticket_code"],
            ))
        sessions.append((session_id, staff, valet.user_id, headers(guest_ticket["customer_token"])))

    start = asyncio.Barrier(len(sessions))

    async def collect(session_id, staff):
        await start.wait()
        return await client.post(f"/api/v1/sessions/{session_id}/collect", headers=staff, json={})

    results = await asyncio.gather(*(collect(session_id, staff) for session_id, staff, _, _ in sessions))
    assert sorted(result.status_code for result in results) == [200, 409]
    winner = next(index for index, result in enumerate(results) if result.status_code == 200)
    session_id, staff, user_id, guest = sessions[winner]
    other_session_id = sessions[1 - winner][0]
    async with database() as db:
        reservations = (await db.scalars(select(ParkingAssignment).where(ParkingAssignment.facility_id == lot))).all()
        assert len(reservations) == 1 and reservations[0].session_id == session_id
        assert (await db.get(ValetSession, other_session_id)).session_status == SessionStatus.COLLECTION_ASSIGNED

    completed, off_duty = await asyncio.gather(
        client.post(f"/api/v1/sessions/{session_id}/confirm-parked", headers=staff, json={}),
        client.patch("/api/v1/valets/me/status", headers=staff, json={"availability_status": "OFF_DUTY"}),
    )
    assert completed.status_code == off_duty.status_code == 200
    waiting = await call(client, "POST", "/api/customer/ticket/retrieve", 200, headers=guest)
    assert waiting.json()["session_status"] == "RETRIEVAL_REQUESTED"
    async with database() as db:
        profile = await db.scalar(select(ValetStaff).where(ValetStaff.user_id == user_id))
        assert profile.availability_status.value == "OFF_DUTY" and profile.active_assignment_count == 0
        assert not profile.gps_tracking_active
        assert await db.scalar(select(func.count()).select_from(ValetAssignment).where(
            ValetAssignment.session_id == session_id, ValetAssignment.status.in_(ACTIVE_ASSIGNMENT),
        )) == 0


async def test_assignment_capacity_and_reminder_claims(realm, monkeypatch):
    client, database, _, venues, password = realm
    biz, admin, valet = venues[0]
    staff = headers((await login(client, valet, password))["access_token"])
    admin_headers = headers((await login(client, admin, password))["access_token"])
    lot = await facility(client, admin_headers, "Concurrency lot")
    await link(client, admin_headers, biz, lot)
    await call(client, "POST", f"/api/v1/facilities/{lot}/spaces/bulk", 201, headers=admin_headers,
               json={"zone": "C", "row_label": "1", "start_slot": 1, "end_slot": 4})
    gate = asyncio.Event()

    async def submit(index):
        await gate.wait()
        return await intake(client, biz, f"CAP03{index}", key=secrets.token_urlsafe(24))

    pending = [asyncio.create_task(submit(index)) for index in range(get_settings().VALET_MAX_ACTIVE_ASSIGNMENTS + 2)]
    gate.set()
    await asyncio.gather(*pending)
    async with database() as db:
        worker = await db.scalar(select(ValetStaff).where(ValetStaff.user_id == valet.user_id))
        active = (await db.scalars(select(ValetAssignment).where(
            ValetAssignment.valet_id == worker.valet_id, ValetAssignment.status.in_(ACTIVE_ASSIGNMENT),
        ))).all()
        assert worker.active_assignment_count == len(active) == get_settings().VALET_MAX_ACTIVE_ASSIGNMENTS
        overflow = await db.scalar(select(ValetSession).where(
            ValetSession.business_id == biz.business_id, ValetSession.session_status == SessionStatus.REQUESTED,
        ).limit(1))
        session_id = active[0].session_id
    await call(client, "POST", f"/api/v1/sessions/{overflow.session_id}/retry-assignment", 409, headers=admin_headers)
    accept_path = f"/api/v1/valets/assignments/{active[0].assignment_id}/respond"
    responses = await asyncio.gather(*(client.post(accept_path, headers=staff, json={"accept": True}) for _ in range(2)))
    assert sorted(result.status_code for result in responses) == [200, 409]
    path = f"/api/v1/sessions/{session_id}"
    await call(client, "POST", f"{path}/collect", 200, headers=staff, json={"fuel_level_pct": 50})
    duplicate = await asyncio.gather(*(client.post(f"{path}/confirm-parked", headers=staff, json={}) for _ in range(2)))
    assert sorted(item.status_code for item in duplicate) == [200, 409]
    await call(client, "POST", f"/api/v1/sessions/{overflow.session_id}/retry-assignment", 200, headers=admin_headers)
    async with database.begin() as db:
        reminder = await db.scalar(select(RetrievalReminder).where(RetrievalReminder.session_id == session_id))
        reminder.scheduled_for = datetime.now(timezone.utc) - timedelta(seconds=1)
        reminder_id = reminder.reminder_id

    original = notification_service.dispatch_customer_notification
    published = []

    async def record_publish(channel, event_type, data):
        published.append((channel, event_type, data))

    monkeypatch.setattr(event_bus, "broadcast_realtime", record_publish)

    async def transient_failure(*args, **kwargs):
        await original(*args, **kwargs)
        raise RuntimeError("Synthetic in-app persistence failure")

    monkeypatch.setattr(notification_service, "dispatch_customer_notification", transient_failure)
    async with database() as db:
        assert await notification_service.process_due_reminders(db) == 0
    async with database.begin() as db:
        tracked = await db.get(RetrievalReminder, reminder_id)
        assert tracked.retry_count == 1 and tracked.status == "SCHEDULED"
        assert tracked.scheduled_for > datetime.now(timezone.utc)
        tracked.scheduled_for = datetime.now(timezone.utc) - timedelta(seconds=1)

    async def interrupted(*args, **kwargs):
        await original(*args, **kwargs)
        raise asyncio.CancelledError

    monkeypatch.setattr(notification_service, "dispatch_customer_notification", interrupted)
    with pytest.raises(asyncio.CancelledError):
        async with database() as db:
            await notification_service.process_due_reminders(db)
    async with database() as db:
        assert (await db.get(RetrievalReminder, reminder_id)).status == "SCHEDULED"
    assert not published
    monkeypatch.setattr(notification_service, "dispatch_customer_notification", original)

    async def claim():
        async with database() as db:
            return await notification_service.process_due_reminders(db)

    assert sum(await asyncio.gather(claim(), claim())) == 1
    assert [event[2]["template"] for event in published] == ["RETRIEVAL_REMINDER"]
    async with database() as db:
        assert (await db.get(RetrievalReminder, reminder_id)).status == "SENT"
        assert await db.scalar(select(func.count()).select_from(NotificationLog).where(
            NotificationLog.session_id == session_id, NotificationLog.template_name == "RETRIEVAL_REMINDER",
        )) == 1
        assert await db.scalar(select(func.count()).select_from(ParkingAssignment).where(
            ParkingAssignment.session_id == session_id,
        )) == 1
