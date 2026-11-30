"""Verify real PostgreSQL integrity and Redis counter semantics."""

from __future__ import annotations

import asyncio
import secrets

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.redis_client import InMemoryRedis, close_redis, get_redis, increment_window
from app.models import Business, Customer, ParkingAssignment, ParkingFacility, ParkingSpace, ValetSession, Vehicle
from app.models.enums import BusinessType, ParkingAssignmentStatus

pytestmark = pytest.mark.anyio


async def test_parking_constraints_and_rollback(isolated_database, migration):
    result = migration(isolated_database)
    assert result.returncode == 0, result.stderr
    engine = create_async_engine(isolated_database)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with sessions.begin() as db:
            business = Business(business_code="INT-PARK", business_name="Test Business", business_type=BusinessType.CAFE, address="Test")
            facility = ParkingFacility(facility_name="Test facility", address="Test", total_capacity=2)
            customer = Customer(phone_number="+15550100101")
            db.add_all([business, facility, customer])
            await db.flush()
            vehicle = Vehicle(customer_id=customer.customer_id, registration_number="INT0001", vehicle_model="Test")
            spaces = [ParkingSpace(facility_id=facility.facility_id, zone="A", row_label="1", slot_number=str(i)) for i in (1, 2)]
            db.add_all([vehicle, *spaces])
            await db.flush()
            tickets = [
                ValetSession(ticket_code=f"INT-PARK-{i}", customer_id=customer.customer_id,
                             vehicle_id=vehicle.vehicle_id, business_id=business.business_id)
                for i in (1, 2)
            ]
            db.add_all(tickets)
            await db.flush()
            original = ParkingAssignment(
                session_id=tickets[0].session_id, facility_id=facility.facility_id, space_id=spaces[0].space_id,
                status=ParkingAssignmentStatus.OCCUPIED,
            )
            db.add(original)

        duplicate_message = {
            (1, 0): "uq_active_space_assignment",
            (0, 1): "uq_active_session_assignment",
        }
        for (ticket, slot), constraint in duplicate_message.items():
            with pytest.raises(IntegrityError, match=constraint):
                async with sessions.begin() as db:
                    db.add(Customer(phone_number="+15550100202"))
                    db.add(ParkingAssignment(
                        session_id=tickets[ticket].session_id, facility_id=facility.facility_id, space_id=spaces[slot].space_id,
                    ))
                    await db.flush()

        row = select(ParkingSpace).where(ParkingSpace.space_id == spaces[0].space_id)
        async with sessions.begin() as lock_holder, sessions.begin() as contender:
            assert await lock_holder.scalar(row.with_for_update()) is not None
            assert await contender.scalar(row.with_for_update(skip_locked=True)) is None
        async with sessions.begin() as db:
            assert await db.scalar(select(func.count()).select_from(ParkingAssignment)) == 1
            assert await db.scalar(select(func.count()).select_from(Customer)) == 1
            stored = await db.get(ParkingAssignment, original.assignment_id)
            stored.status = ParkingAssignmentStatus.RELEASED
        async with sessions.begin() as db:
            db.add(ParkingAssignment(
                session_id=tickets[0].session_id, facility_id=facility.facility_id, space_id=spaces[0].space_id,
            ))
        async with sessions() as db:
            assert await db.scalar(select(func.count()).select_from(ParkingAssignment)) == 2
    finally:
        await engine.dispose()


async def test_redis_atomic_window_and_expiry(integration_settings):
    key = f"valetiq-test:{secrets.token_hex(8)}"
    orphan = f"{key}:orphan"
    client = await get_redis()
    assert not isinstance(client, InMemoryRedis)
    try:
        assert await client.ping()
        counts = await asyncio.gather(*(increment_window(key, 2) for _ in range(16)))
        assert sorted(counts) == list(range(1, 17))
        assert 0 < await client.pttl(key) <= 2000
        await client.set(orphan, 41)
        assert await increment_window(orphan, 2) == 42
        assert 0 < await client.pttl(orphan) <= 2000
        await client.connection_pool.disconnect()
        assert await client.ping()
        async with asyncio.timeout(5):
            while await client.exists(key):
                await asyncio.sleep(0.05)
        assert await increment_window(key, 2) == 1
    finally:
        await client.delete(key, orphan)
        await close_redis()
