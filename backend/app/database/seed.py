"""Development database seeder creating demo business, shared facilities, staff, and valets."""

from __future__ import annotations

import asyncio
from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_password
from app.database.session import AsyncSessionLocal
from app.models.enums import BusinessType, UserRole, ValetAvailability, VehicleSize
from app.models.tenancy import (
    Business,
    BusinessFacilityLink,
    ParkingFacility,
    ParkingSpace,
)
from app.models.users import User, ValetStaff


async def seed_demo_data() -> None:
    if get_settings().APP_ENV.lower() != "development":
        raise SystemExit("Demo seeding requires APP_ENV=development and an already migrated database.")

    async with AsyncSessionLocal() as db:
        existing = (await db.execute(select(User).where(User.email == "superadmin@valetiq.com"))).scalar_one_or_none()
        if existing is not None:
            print("[Seed] Demo data already present.")
            return

        super_admin = User(
            email="superadmin@valetiq.com",
            phone="+919900000001",
            password_hash=hash_password("Admin@123"),
            role=UserRole.SUPER_ADMIN,
        )
        db.add(super_admin)

        biz = Business(
            business_code="REST-A",
            business_name="Saffron Bistro (Restaurant A)",
            business_type=BusinessType.RESTAURANT,
            address="Connaught Plaza, Block B",
            admin_override_pin_hash=hash_password("9999"),
        )
        db.add(biz)
        await db.flush()

        biz_admin = User(
            email="admin@restauranta.com",
            phone="+919900000002",
            password_hash=hash_password("Admin@123"),
            role=UserRole.BUSINESS_ADMIN,
            business_id=biz.business_id,
        )
        db.add(biz_admin)

        fac_a = ParkingFacility(
            facility_name="Facility A (Plaza Lot)",
            owner_business_id=biz.business_id,
            address="350m East Lane",
            total_capacity=20,
            base_hourly_cost=40.0,
        )
        fac_b = ParkingFacility(
            facility_name="Facility B (Central Deck)",
            address="650m South Avenue",
            total_capacity=30,
            base_hourly_cost=30.0,
        )
        db.add_all([fac_a, fac_b])
        await db.flush()

        db.add_all(
            [
                BusinessFacilityLink(
                    business_id=biz.business_id,
                    facility_id=fac_a.facility_id,
                    distance_meters=350,
                    walking_time_sec=260,
                    driving_time_sec=90,
                    priority_rank=1,
                ),
                BusinessFacilityLink(
                    business_id=biz.business_id,
                    facility_id=fac_b.facility_id,
                    distance_meters=650,
                    walking_time_sec=480,
                    driving_time_sec=140,
                    priority_rank=2,
                ),
            ]
        )

        for fac, zone, cap in [(fac_a, "Zone A", 20), (fac_b, "Zone B", 30)]:
            for idx in range(1, cap + 1):
                size = VehicleSize.COMPACT if idx <= 5 else (VehicleSize.STANDARD if idx <= 16 else VehicleSize.LARGE)
                db.add(
                    ParkingSpace(
                        facility_id=fac.facility_id,
                        zone=zone,
                        row_label=f"Row {(idx - 1) // 10 + 1}",
                        slot_number=f"{idx:02d}",
                        vehicle_size_compatibility=size,
                    )
                )

        for i in range(1, 4):
            u = User(
                email=f"valet{i}@restauranta.com",
                phone=f"+91990000001{i}",
                password_hash=hash_password("Valet@123"),
                role=UserRole.VALET,
                business_id=biz.business_id,
            )
            db.add(u)
            await db.flush()
            db.add(
                ValetStaff(
                    user_id=u.user_id,
                    business_id=biz.business_id,
                    employee_name=f"Valet Staff {i}",
                    experience_level="SENIOR" if i == 1 else "MID",
                    availability_status=ValetAvailability.AVAILABLE,
                )
            )

        await db.commit()
        print("[Seed] Seeded superadmin, Restaurant A, Facility A/B, 50 spaces, and 3 valets.")


if __name__ == "__main__":
    asyncio.run(seed_demo_data())
