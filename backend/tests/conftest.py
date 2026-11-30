"""Pytest fixtures providing isolated per-test SQLite async DB and FastAPI test client."""

from __future__ import annotations

import asyncio
from pathlib import Path
import sys
import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Ensure backend package is importable
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.core.redis_client import InMemoryRedis, set_redis_override
from app.core.security import hash_password
from app.database.session import Base, get_db
from app.main import create_app
from app.models.enums import BusinessType, UserRole, ValetAvailability, VehicleSize
from app.models.tenancy import (
    Business,
    BusinessFacilityLink,
    ParkingFacility,
    ParkingSpace,
)
from app.models.users import User, ValetStaff


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def test_env(tmp_path):
    db_path = tmp_path / "test_valetiq.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}", connect_args={"check_same_thread": False})
    SessionMaker = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    settings = get_settings()
    orig_workers = settings.ENABLE_BACKGROUND_WORKERS
    settings.ENABLE_BACKGROUND_WORKERS = False

    set_redis_override(InMemoryRedis())
    app = create_app()

    async def _override_get_db():
        async with SessionMaker() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db

    # Seed baseline actors & shared remote facilities
    async with SessionMaker() as db:
        super_admin = User(
            email="super@valetiq.com",
            phone="+919100000000",
            password_hash=hash_password("Super@123"),
            role=UserRole.SUPER_ADMIN,
        )
        biz_a = Business(
            business_code="BIZ-A",
            business_name="Restaurant A",
            business_type=BusinessType.RESTAURANT,
            address="Street 1",
            admin_override_pin_hash=hash_password("4321"),
        )
        biz_b = Business(
            business_code="BIZ-B",
            business_name="Hotel B",
            business_type=BusinessType.HOTEL,
            address="Street 2",
            admin_override_pin_hash=hash_password("8888"),
        )
        db.add_all([super_admin, biz_a, biz_b])
        await db.flush()

        admin_a = User(
            email="admina@valetiq.com",
            phone="+919100000001",
            password_hash=hash_password("Admin@123"),
            role=UserRole.BUSINESS_ADMIN,
            business_id=biz_a.business_id,
        )
        admin_b = User(
            email="adminb@valetiq.com",
            phone="+919100000002",
            password_hash=hash_password("Admin@123"),
            role=UserRole.BUSINESS_ADMIN,
            business_id=biz_b.business_id,
        )
        valet_u1 = User(
            email="valet1@valetiq.com",
            phone="+919100000011",
            password_hash=hash_password("Valet@123"),
            role=UserRole.VALET,
            business_id=biz_a.business_id,
        )
        valet_u2 = User(
            email="valet2@valetiq.com",
            phone="+919100000012",
            password_hash=hash_password("Valet@123"),
            role=UserRole.VALET,
            business_id=biz_a.business_id,
        )
        db.add_all([admin_a, admin_b, valet_u1, valet_u2])
        await db.flush()

        v1 = ValetStaff(
            valet_id="00000000-0000-4000-8000-000000000001",
            user_id=valet_u1.user_id,
            business_id=biz_a.business_id,
            employee_name="Valet One",
            availability_status=ValetAvailability.AVAILABLE,
        )
        v2 = ValetStaff(
            valet_id="00000000-0000-4000-8000-000000000002",
            user_id=valet_u2.user_id,
            business_id=biz_a.business_id,
            employee_name="Valet Two",
            availability_status=ValetAvailability.AVAILABLE,
        )
        db.add_all([v1, v2])

        fac_near = ParkingFacility(
            facility_name="Facility Near",
            address="350m away",
            total_capacity=2,
            base_hourly_cost=40.0,
        )
        fac_shared = ParkingFacility(
            facility_name="Facility Shared",
            address="650m away",
            total_capacity=3,
            base_hourly_cost=30.0,
        )
        db.add_all([fac_near, fac_shared])
        await db.flush()

        db.add_all(
            [
                BusinessFacilityLink(
                    business_id=biz_a.business_id,
                    facility_id=fac_near.facility_id,
                    distance_meters=350,
                    walking_time_sec=250,
                    driving_time_sec=80,
                    priority_rank=1,
                ),
                BusinessFacilityLink(
                    business_id=biz_a.business_id,
                    facility_id=fac_shared.facility_id,
                    distance_meters=650,
                    walking_time_sec=480,
                    driving_time_sec=130,
                    priority_rank=2,
                ),
                BusinessFacilityLink(
                    business_id=biz_b.business_id,
                    facility_id=fac_shared.facility_id,
                    distance_meters=400,
                    walking_time_sec=300,
                    driving_time_sec=95,
                    priority_rank=1,
                ),
            ]
        )

        # Spaces in fac_near (2 spaces: 1 STANDARD, 1 LARGE) and fac_shared (3 STANDARD)
        sp1 = ParkingSpace(facility_id=fac_near.facility_id, zone="Zone A", row_label="Row 1", slot_number="01", vehicle_size_compatibility=VehicleSize.STANDARD)
        sp2 = ParkingSpace(facility_id=fac_near.facility_id, zone="Zone A", row_label="Row 1", slot_number="02", vehicle_size_compatibility=VehicleSize.LARGE)
        sp3 = ParkingSpace(facility_id=fac_shared.facility_id, zone="Zone B", row_label="Row 1", slot_number="01", vehicle_size_compatibility=VehicleSize.STANDARD)
        sp4 = ParkingSpace(facility_id=fac_shared.facility_id, zone="Zone B", row_label="Row 1", slot_number="02", vehicle_size_compatibility=VehicleSize.STANDARD)
        sp5 = ParkingSpace(facility_id=fac_shared.facility_id, zone="Zone B", row_label="Row 1", slot_number="03", vehicle_size_compatibility=VehicleSize.LARGE)
        db.add_all([sp1, sp2, sp3, sp4, sp5])
        await db.commit()

        seed_ids = {
            "biz_a_id": biz_a.business_id,
            "biz_b_id": biz_b.business_id,
            "fac_near_id": fac_near.facility_id,
            "fac_shared_id": fac_shared.facility_id,
            "v1_id": v1.valet_id,
            "v2_id": v2.valet_id,
            "sp3_id": sp3.space_id,
        }

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield {"client": client, "SessionMaker": SessionMaker, **seed_ids}

    settings.ENABLE_BACKGROUND_WORKERS = orig_workers
    set_redis_override(None)
    await engine.dispose()


async def login_as(client: httpx.AsyncClient, email: str, password: str) -> str:
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]
