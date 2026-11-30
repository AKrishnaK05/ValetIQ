"""Remote Parking Facility, Shared Business Link, and Space Management endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import assert_business_access, get_current_user, require_roles
from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.database.session import get_db
from app.models.enums import SpaceOccupancy, UserRole
from app.models.tenancy import (
    Business,
    BusinessFacilityLink,
    ParkingFacility,
    ParkingSpace,
)
from app.models.users import User
from app.schemas.tenancy import (
    BulkSpacesCreate,
    BusinessFacilityLinkCreate,
    FacilityCreate,
    FacilityOccupancyResponse,
)

router = APIRouter(prefix="/facilities", tags=["Facilities"])


@router.get("")
async def list_linked_facilities(
    business_id: str | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    target_biz = business_id or current_user.business_id
    if target_biz:
        assert_business_access(current_user, target_biz)
        stmt = (
            select(ParkingFacility, BusinessFacilityLink)
            .join(BusinessFacilityLink, ParkingFacility.facility_id == BusinessFacilityLink.facility_id)
            .where(BusinessFacilityLink.business_id == target_biz, BusinessFacilityLink.is_active.is_(True))
            .order_by(BusinessFacilityLink.priority_rank.asc())
        )
        rows = (await db.execute(stmt)).all()
        result = []
        for fac, link in rows:
            occ = await get_facility_occupancy(fac.facility_id, current_user, db)
            result.append(
                {
                    **occ.model_dump(),
                    "distance_meters": link.distance_meters,
                    "base_hourly_cost": float(fac.base_hourly_cost),
                    "priority_rank": link.priority_rank,
                }
            )
        return result

    facs = (await db.execute(select(ParkingFacility))).scalars().all()
    return [
        {
            "facility_id": f.facility_id,
            "facility_name": f.facility_name,
            "facility_status": f.facility_status.value,
            "total_spaces": f.total_capacity,
            "base_hourly_cost": float(f.base_hourly_cost),
        }
        for f in facs
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_facility(
    payload: FacilityCreate,
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.BUSINESS_ADMIN, UserRole.FACILITY_MANAGER)),
    db: AsyncSession = Depends(get_db),
):
    fac = ParkingFacility(
        facility_name=payload.facility_name,
        address=payload.address,
        latitude=payload.latitude,
        longitude=payload.longitude,
        total_capacity=payload.total_capacity,
        base_hourly_cost=payload.base_hourly_cost,
        operating_hours=payload.operating_hours,
    )
    db.add(fac)
    await db.commit()
    await db.refresh(fac)
    return {
        "facility_id": fac.facility_id,
        "facility_name": fac.facility_name,
        "total_capacity": fac.total_capacity,
        "base_hourly_cost": float(fac.base_hourly_cost),
    }


@router.post("/link", status_code=status.HTTP_201_CREATED)
async def link_business_facility(
    payload: BusinessFacilityLinkCreate,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.BUSINESS_ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    assert_business_access(current_user, payload.business_id)
    biz = (await db.execute(select(Business).where(Business.business_id == payload.business_id))).scalar_one_or_none()
    fac = (await db.execute(select(ParkingFacility).where(ParkingFacility.facility_id == payload.facility_id))).scalar_one_or_none()
    if biz is None or fac is None:
        raise NotFoundError("ENTITY_NOT_FOUND", "Business or Facility not found")

    existing = (
        await db.execute(
            select(BusinessFacilityLink).where(
                BusinessFacilityLink.business_id == payload.business_id,
                BusinessFacilityLink.facility_id == payload.facility_id,
            )
        )
    ).scalar_one_or_none()
    if existing:
        raise ConflictError("LINK_EXISTS", "Business is already linked to this facility")

    link = BusinessFacilityLink(
        business_id=payload.business_id,
        facility_id=payload.facility_id,
        distance_meters=payload.distance_meters,
        walking_time_sec=payload.walking_time_sec,
        driving_time_sec=payload.driving_time_sec,
        priority_rank=payload.priority_rank,
    )
    db.add(link)
    await db.commit()
    await db.refresh(link)
    return {"link_id": link.link_id, "business_id": link.business_id, "facility_id": link.facility_id}


@router.post("/{facility_id}/spaces/bulk", status_code=status.HTTP_201_CREATED)
async def create_spaces_bulk(
    facility_id: str,
    payload: BulkSpacesCreate,
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.BUSINESS_ADMIN, UserRole.FACILITY_MANAGER)),
    db: AsyncSession = Depends(get_db),
):
    fac = (await db.execute(select(ParkingFacility).where(ParkingFacility.facility_id == facility_id))).scalar_one_or_none()
    if fac is None:
        raise NotFoundError("FACILITY_NOT_FOUND", "Parking facility not found")
    if payload.end_slot < payload.start_slot:
        raise BadRequestError("INVALID_RANGE", "end_slot must be >= start_slot")

    created = []
    for num in range(payload.start_slot, payload.end_slot + 1):
        space = ParkingSpace(
            facility_id=facility_id,
            zone=payload.zone,
            row_label=payload.row_label,
            slot_number=f"{num:02d}",
            vehicle_size_compatibility=payload.vehicle_size_compatibility,
        )
        db.add(space)
        created.append(space)

    await db.commit()
    return {"facility_id": facility_id, "created_count": len(created), "space_ids": [s.space_id for s in created]}


@router.get("/{facility_id}/occupancy", response_model=FacilityOccupancyResponse)
async def get_facility_occupancy(
    facility_id: str,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    fac = (await db.execute(select(ParkingFacility).where(ParkingFacility.facility_id == facility_id))).scalar_one_or_none()
    if fac is None:
        raise NotFoundError("FACILITY_NOT_FOUND", "Parking facility not found")

    counts_stmt = (
        select(ParkingSpace.occupancy_status, func.count(ParkingSpace.space_id))
        .where(ParkingSpace.facility_id == facility_id, ParkingSpace.is_active.is_(True))
        .group_by(ParkingSpace.occupancy_status)
    )
    rows = dict((await db.execute(counts_stmt)).all())
    avail = int(rows.get(SpaceOccupancy.AVAILABLE, 0))
    resv = int(rows.get(SpaceOccupancy.RESERVED, 0))
    occ = int(rows.get(SpaceOccupancy.OCCUPIED, 0))
    blk = int(rows.get(SpaceOccupancy.BLOCKED, 0))
    total = avail + resv + occ + blk
    pct = round(((resv + occ) / max(total, 1)) * 100.0, 2)

    return FacilityOccupancyResponse(
        facility_id=fac.facility_id,
        facility_name=fac.facility_name,
        facility_status=fac.facility_status,
        total_spaces=total,
        available_spaces=avail,
        reserved_spaces=resv,
        occupied_spaces=occ,
        blocked_spaces=blk,
        occupancy_pct=pct,
    )


@router.get("/{facility_id}/spaces")
async def list_facility_spaces(
    facility_id: str,
    available_only: bool = False,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    fac = (await db.execute(select(ParkingFacility).where(ParkingFacility.facility_id == facility_id))).scalar_one_or_none()
    if fac is None:
        raise NotFoundError("FACILITY_NOT_FOUND", "Parking facility not found")

    stmt = select(ParkingSpace).where(
        ParkingSpace.facility_id == facility_id,
        ParkingSpace.is_active.is_(True),
    )
    if available_only:
        stmt = stmt.where(ParkingSpace.occupancy_status == SpaceOccupancy.AVAILABLE)
    stmt = stmt.order_by(ParkingSpace.zone.asc(), ParkingSpace.row_label.asc(), ParkingSpace.slot_number.asc())
    spaces = (await db.execute(stmt)).scalars().all()
    return [
        {
            "space_id": s.space_id,
            "facility_id": s.facility_id,
            "zone": s.zone,
            "row_label": s.row_label,
            "slot_number": s.slot_number,
            "vehicle_size_compatibility": s.vehicle_size_compatibility.value,
            "occupancy_status": s.occupancy_status.value,
        }
        for s in spaces
    ]
