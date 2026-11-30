"""
Baseline Intelligent Parking Allocation Service (Phase 3 Greedy Optimizer).

Enforces strict slot mutual exclusion via row locking + partial unique index.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import ConflictError
from app.core.middleware import metrics
from app.models.enums import (
    FacilityStatus,
    ParkingAssignmentStatus,
    SpaceOccupancy,
    VehicleSize,
)
from app.models.operations import ParkingAssignment
from app.models.tenancy import Business, BusinessFacilityLink, ParkingFacility, ParkingSpace


COMPATIBLE_SIZES: dict[VehicleSize, tuple[VehicleSize, ...]] = {
    VehicleSize.COMPACT: (VehicleSize.COMPACT, VehicleSize.STANDARD, VehicleSize.LARGE),
    VehicleSize.STANDARD: (VehicleSize.STANDARD, VehicleSize.LARGE),
    VehicleSize.LARGE: (VehicleSize.LARGE,),
}


async def allocate_parking_space(
    db: AsyncSession,
    *,
    session_id: str,
    business_id: str,
    vehicle_size: VehicleSize,
) -> tuple[ParkingAssignment, ParkingSpace, ParkingFacility, BusinessFacilityLink]:
    # 1. Fetch active remote facilities linked to this business
    links_stmt = (
        select(BusinessFacilityLink, ParkingFacility)
        .join(ParkingFacility, BusinessFacilityLink.facility_id == ParkingFacility.facility_id)
        .where(
            BusinessFacilityLink.business_id == business_id,
            BusinessFacilityLink.is_active.is_(True),
            ParkingFacility.facility_status == FacilityStatus.ACTIVE,
        )
        .order_by(BusinessFacilityLink.priority_rank.asc(), BusinessFacilityLink.distance_meters.asc())
    )
    link_rows = (await db.execute(links_stmt)).all()
    if not link_rows:
        raise ConflictError("NO_FACILITY_LINKED", "No active parking facility linked to this business")

    allowed_sizes = COMPATIBLE_SIZES[vehicle_size]
    candidates: list[tuple[float, BusinessFacilityLink, ParkingFacility, ParkingSpace]] = []

    # Optional ML-assisted departure horizon weighting (150ms timeout + deterministic fallback)
    settings = get_settings()
    stay_dist_weight = 1.0
    alloc_method = "GREEDY"
    if settings.ML_ENABLED:
        try:
            biz = (await db.execute(select(Business).where(Business.business_id == business_id))).scalar_one_or_none()
            from machine_learning.inference import predict_departure

            now = datetime.now(timezone.utc)
            dep = await asyncio.wait_for(
                asyncio.to_thread(
                    predict_departure,
                    {
                        "business_type": biz.business_type.value if biz else "RESTAURANT",
                        "arrival_hour": now.hour,
                        "day_of_week": ((now.weekday() + 1) % 7) + 1,
                        "elapsed_min": 60,
                    },
                ),
                timeout=settings.ML_INFERENCE_TIMEOUT_MS / 1000.0,
            )
            if dep.get("model_source") != "deterministic_fallback":
                stay_dist_weight = 0.7 + 0.8 * float(dep.get("prob_60m", 0.5))
                alloc_method = "ML_WEIGHTED_OPTIMIZED"
        except Exception:
            metrics.ml_fallbacks += 1

    for link, fac in link_rows:
        # Compute live occupancy ratio for congestion balancing
        occ_stmt = select(func.count(ParkingSpace.space_id)).where(
            ParkingSpace.facility_id == fac.facility_id,
            ParkingSpace.is_active.is_(True),
            ParkingSpace.occupancy_status.in_([SpaceOccupancy.RESERVED, SpaceOccupancy.OCCUPIED]),
        )
        occ_count = int((await db.execute(occ_stmt)).scalar() or 0)
        occ_ratio = occ_count / max(fac.total_capacity, 1)
        if occ_ratio >= 1.0:
            continue

        # Find best compatible available space in this facility
        space_stmt = (
            select(ParkingSpace)
            .where(
                ParkingSpace.facility_id == fac.facility_id,
                ParkingSpace.is_active.is_(True),
                ParkingSpace.occupancy_status == SpaceOccupancy.AVAILABLE,
                ParkingSpace.vehicle_size_compatibility.in_(allowed_sizes),
            )
            .order_by(ParkingSpace.zone.asc(), ParkingSpace.row_label.asc(), ParkingSpace.slot_number.asc())
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        space = (await db.execute(space_stmt)).scalar_one_or_none()
        if space is None:
            continue

        # Weighted cost: ML stay-adjusted distance + hourly cost + high-occupancy penalty + size exact-fit bonus
        congestion_penalty = 500.0 * max(0.0, occ_ratio - 0.85)
        fit_penalty = 0.0 if space.vehicle_size_compatibility == vehicle_size else 35.0
        score = stay_dist_weight * float(link.distance_meters) + 2.5 * float(fac.base_hourly_cost) + congestion_penalty + fit_penalty
        candidates.append((score, link, fac, space))

    if not candidates:
        raise ConflictError(
            "NO_COMPATIBLE_SPACE_AVAILABLE",
            f"All linked remote parking facilities are full for vehicle size {vehicle_size.value}",
        )

    candidates.sort(key=lambda item: item[0])
    best_score, best_link, best_fac, best_space = candidates[0]

    best_space.occupancy_status = SpaceOccupancy.RESERVED
    assignment = ParkingAssignment(
        session_id=session_id,
        facility_id=best_fac.facility_id,
        space_id=best_space.space_id,
        allocation_method=alloc_method,
        allocation_score=round(best_score, 2),
        status=ParkingAssignmentStatus.RESERVED,
        assigned_at=datetime.now(timezone.utc),
    )
    db.add(assignment)
    await db.flush()
    return assignment, best_space, best_fac, best_link
