"""Baseline Intelligent Valet Assignment Engine (Phase 3 Nearest & Least-Loaded)."""

from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.resources import active_assignment
from app.models.enums import (
    ValetAssignmentStatus,
    ValetAssignmentType,
    ValetAvailability,
)
from app.models.operations import ValetAssignment
from app.models.tenancy import BusinessFacilityLink
from app.models.users import User, ValetStaff


def eligible_valet_query(business_id: str):
    return select(ValetStaff).join(User, User.user_id == ValetStaff.user_id).where(
        ValetStaff.business_id == business_id,
        User.business_id == business_id,
        User.is_active.is_(True),
        User.role == "VALET",
        ValetStaff.active_assignment_count < get_settings().VALET_MAX_ACTIVE_ASSIGNMENTS,
        ValetStaff.availability_status.in_(
            [
                ValetAvailability.AVAILABLE,
                ValetAvailability.BUSY_COLLECTION,
                ValetAvailability.BUSY_RETRIEVAL,
            ]
        ),
    ).order_by(ValetStaff.valet_id)


async def assign_best_valet(
    db: AsyncSession,
    *,
    session_id: str,
    business_id: str,
    assignment_type: ValetAssignmentType,
    target_facility_id: str | None = None,
    exclude_valet_ids: set[str] | None = None,
) -> tuple[ValetAssignment, ValetStaff, int] | None:
    """
    Assign the best available valet minimizing workload imbalance and travel ETA.
    Returns None if no valet is currently on duty (request stays in queue).
    """
    exclude_valet_ids = exclude_valet_ids or set()
    existing = await active_assignment(db, session_id, assignment_type)
    if existing is not None:
        return None
    stmt = eligible_valet_query(business_id).with_for_update().execution_options(populate_existing=True)
    valets = [v for v in (await db.execute(stmt)).scalars().all() if v.valet_id not in exclude_valet_ids]
    if not valets:
        return None

    # Facility link travel estimate if retrieving from a specific facility
    base_eta_sec = 240
    link_obj = None
    if target_facility_id:
        link_stmt = select(BusinessFacilityLink).where(
            BusinessFacilityLink.business_id == business_id,
            BusinessFacilityLink.facility_id == target_facility_id,
        )
        link_obj = (await db.execute(link_stmt)).scalar_one_or_none()
        if link_obj:
            base_eta_sec = int(round(link_obj.walking_time_sec * 0.75 + link_obj.driving_time_sec + 45))

    def _score(v: ValetStaff) -> tuple:
        not_idle = 0 if v.availability_status == ValetAvailability.AVAILABLE else 1
        not_at_fac = 0 if (target_facility_id and v.current_facility_id == target_facility_id) else 1
        return (
            not_idle,
            v.active_assignment_count,
            not_at_fac,
            float(v.avg_retrieval_seconds),
        )

    chosen = min(valets, key=_score)
    eta_sec = int(round(base_eta_sec + chosen.active_assignment_count * 120))
    method = "NEAREST_LEAST_LOADED"

    chosen.active_assignment_count += 1
    chosen.availability_status = (
        ValetAvailability.BUSY_COLLECTION
        if assignment_type == ValetAssignmentType.COLLECTION
        else ValetAvailability.BUSY_RETRIEVAL
    )
    # Activate GPS tracking only while valet has an active pickup/retrieval trip
    chosen.gps_tracking_active = True

    assignment = ValetAssignment(
        session_id=session_id,
        valet_id=chosen.valet_id,
        assignment_type=assignment_type,
        assignment_method=method,
        status=ValetAssignmentStatus.ASSIGNED,
        assigned_at=datetime.now(timezone.utc),
        estimated_duration_sec=eta_sec,
    )
    db.add(assignment)
    await db.flush()
    return assignment, chosen, eta_sec
