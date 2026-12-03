"""Live Operational Telemetry & Historical Analytics endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import assert_business_access, require_roles
from app.core.resources import tenant_scope
from app.database.session import get_db
from app.models.enums import SessionStatus, SpaceOccupancy, UserRole, ValetAvailability
from app.models.operations import Review, ValetSession, ValetTip
from app.models.tenancy import BusinessFacilityLink, ParkingSpace
from app.models.users import User, ValetStaff
from app.api.v1.warehouse import router as warehouse_router

router = APIRouter(prefix="/analytics", tags=["Analytics"])
router.include_router(warehouse_router)


@router.get("/live-summary")
async def get_live_summary(
    business_id: str | None = None,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.BUSINESS_ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    target_biz = tenant_scope(current_user, business_id)
    if target_biz:
        assert_business_access(current_user, target_biz)

    sess_stmt = (select(ValetSession.session_status, func.count(ValetSession.session_id))
                 .where(ValetSession.is_synthetic.is_(False)).group_by(ValetSession.session_status))
    if target_biz:
        sess_stmt = sess_stmt.where(ValetSession.business_id == target_biz)
    status_counts = {st.value: int(cnt) for st, cnt in (await db.execute(sess_stmt)).all()}

    valet_stmt = select(ValetStaff.availability_status, func.count(ValetStaff.valet_id)).group_by(ValetStaff.availability_status)
    if target_biz:
        valet_stmt = valet_stmt.where(ValetStaff.business_id == target_biz)
    valet_counts = {st.value: int(cnt) for st, cnt in (await db.execute(valet_stmt)).all()}

    # Linked facilities occupancy
    space_stmt = select(ParkingSpace.occupancy_status, func.count(ParkingSpace.space_id)).group_by(ParkingSpace.occupancy_status)
    if target_biz:
        fac_ids_sub = select(BusinessFacilityLink.facility_id).where(
            BusinessFacilityLink.business_id == target_biz, BusinessFacilityLink.is_active.is_(True)
        )
        space_stmt = space_stmt.where(ParkingSpace.facility_id.in_(fac_ids_sub))
    space_counts = {st.value: int(cnt) for st, cnt in (await db.execute(space_stmt)).all()}

    active_retrievals = sum(
        status_counts.get(s, 0)
        for s in (
            SessionStatus.RETRIEVAL_REQUESTED.value,
            SessionStatus.RETRIEVAL_ASSIGNED.value,
            SessionStatus.RETRIEVING.value,
            SessionStatus.READY_FOR_PICKUP.value,
        )
    )
    total_spaces = sum(space_counts.values())
    occ_spaces = space_counts.get(SpaceOccupancy.OCCUPIED.value, 0) + space_counts.get(SpaceOccupancy.RESERVED.value, 0)

    return {
        "business_id": target_biz,
        "sessions_by_status": status_counts,
        "vehicles_parked": status_counts.get(SessionStatus.PARKED.value, 0),
        "pending_collections": status_counts.get(SessionStatus.REQUESTED.value, 0) + status_counts.get(SessionStatus.COLLECTION_ASSIGNED.value, 0),
        "active_retrievals": active_retrievals,
        "available_valets": valet_counts.get(ValetAvailability.AVAILABLE.value, 0),
        "valets_by_status": valet_counts,
        "parking_occupancy_pct": round((occ_spaces / max(total_spaces, 1)) * 100.0, 2),
        "spaces_by_status": space_counts,
    }


@router.get("/historical")
async def get_historical_summary(
    business_id: str | None = None,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.BUSINESS_ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    target_biz = tenant_scope(current_user, business_id)

    comp_stmt = select(
        func.count(ValetSession.session_id),
        func.avg(ValetSession.total_parking_duration_sec),
        func.avg(ValetSession.total_retrieval_time_sec),
    ).where(ValetSession.session_status == SessionStatus.COMPLETED, ValetSession.is_synthetic.is_(False))
    if target_biz:
        comp_stmt = comp_stmt.where(ValetSession.business_id == target_biz)
    total_comp, avg_park, avg_ret = (await db.execute(comp_stmt)).one()

    rev_stmt = (select(func.count(Review.review_id), func.avg(Review.overall_rating))
                .join(ValetSession, Review.session_id == ValetSession.session_id)
                .where(ValetSession.is_synthetic.is_(False)))
    if target_biz:
        rev_stmt = rev_stmt.where(Review.business_id == target_biz)
    rev_cnt, avg_rating = (await db.execute(rev_stmt)).one()

    tip_stmt = (select(func.count(ValetTip.tip_id), func.coalesce(func.sum(ValetTip.amount), 0.0))
                .join(ValetSession, ValetTip.session_id == ValetSession.session_id)
                .where(ValetSession.is_synthetic.is_(False)))
    if target_biz:
        tip_stmt = tip_stmt.where(ValetSession.business_id == target_biz)
    tip_cnt, tip_sum = (await db.execute(tip_stmt)).one()

    return {
        "completed_sessions": int(total_comp or 0),
        "avg_parking_minutes": round(float(avg_park or 0) / 60.0, 2),
        "avg_retrieval_minutes": round(float(avg_ret or 0) / 60.0, 2),
        "review_count": int(rev_cnt or 0),
        "avg_overall_rating": round(float(avg_rating or 0), 2),
        "tip_count": int(tip_cnt or 0),
        "total_tips_inr": round(float(tip_sum or 0), 2),
    }
