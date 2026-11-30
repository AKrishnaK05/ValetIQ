"""Valet Staff Operations: Assignments, Status, Active-Transit GPS, Metrics."""

from __future__ import annotations

from datetime import datetime, timezone
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import assert_business_access, require_roles
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.core.resources import facility_linked, lock_business, tenant_scope
from app.database.session import get_db
from app.models.enums import (
    SessionStatus,
    UserRole,
    ValetAssignmentStatus,
    ValetAvailability,
)
from app.models.operations import ValetAssignment, ValetSession
from app.models.users import User, ValetStaff
from app.schemas.sessions import (
    ValetAssignmentRespond,
    ValetLocationUpdate,
    ValetStatusUpdate,
)
from app.services.dispatch import assign_best_valet
from app.services.event_bus import broadcast_realtime
from app.services.lifecycle import _release_valet_if_idle

router = APIRouter(prefix="/valets", tags=["Valets"])


async def _get_valet_for_user(db: AsyncSession, user: User) -> ValetStaff:
    valet = await db.scalar(select(ValetStaff).where(
        ValetStaff.user_id == user.user_id, ValetStaff.business_id == user.business_id,
    ))
    if valet is None:
        raise NotFoundError("VALET_PROFILE_NOT_FOUND", "No valet profile linked to this user")
    return valet


@router.get("")
async def list_business_valets(
    business_id: str | None = None,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.BUSINESS_ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    target_biz = tenant_scope(current_user, business_id)
    if target_biz:
        assert_business_access(current_user, target_biz)
        stmt = select(ValetStaff).where(ValetStaff.business_id == target_biz)
    else:
        stmt = select(ValetStaff)
    rows = (await db.execute(stmt)).scalars().all()
    return [
        {
            "valet_id": v.valet_id,
            "business_id": v.business_id,
            "employee_name": v.employee_name,
            "experience_level": v.experience_level,
            "availability_status": v.availability_status.value,
            "active_assignment_count": v.active_assignment_count,
            "gps_tracking_active": v.gps_tracking_active,
            "current_lat": v.current_lat,
            "current_lng": v.current_lng,
            "avg_rating": float(v.avg_rating),
        }
        for v in rows
    ]


@router.patch("/me/status")
async def update_my_status(
    payload: ValetStatusUpdate,
    current_user: User = Depends(require_roles(UserRole.VALET)),
    db: AsyncSession = Depends(get_db),
):
    await lock_business(db, current_user.business_id)
    valet = await _get_valet_for_user(db, current_user)
    if payload.availability_status not in (ValetAvailability.AVAILABLE, ValetAvailability.ON_BREAK, ValetAvailability.OFF_DUTY):
        raise ForbiddenError("INVALID_AVAILABILITY", "Busy availability is managed by assignment transitions")
    if payload.availability_status == ValetAvailability.AVAILABLE and valet.active_assignment_count:
        raise ConflictError("ACTIVE_ASSIGNMENTS", "Finish active work before marking yourself available")
    valet.availability_status = payload.availability_status
    if payload.current_facility_id is not None:
        if not await facility_linked(db, payload.current_facility_id, current_user.business_id):
            raise ForbiddenError("FACILITY_FORBIDDEN", "The venue cannot use this facility")
        valet.current_facility_id = payload.current_facility_id
    if payload.availability_status in (ValetAvailability.OFF_DUTY, ValetAvailability.ON_BREAK):
        valet.gps_tracking_active = False
        valet.current_lat = None
        valet.current_lng = None

    await db.commit()
    await broadcast_realtime(f"admin:{valet.business_id}", "valet.status", {"valet_id": valet.valet_id, "status": valet.availability_status.value})
    return {"valet_id": valet.valet_id, "availability_status": valet.availability_status.value, "gps_tracking_active": valet.gps_tracking_active}


@router.post("/me/location")
async def update_my_location(
    payload: ValetLocationUpdate,
    current_user: User = Depends(require_roles(UserRole.VALET)),
    db: AsyncSession = Depends(get_db),
):
    """
    Accepts live GPS coordinates ONLY while valet is in an active pickup/retrieval transit.
    """
    await lock_business(db, current_user.business_id)
    valet = await _get_valet_for_user(db, current_user)
    if not valet.gps_tracking_active or valet.active_assignment_count == 0:
        return {"accepted": False, "gps_tracking_active": False, "message": "GPS paused when not in active transit"}

    valet.current_lat = payload.latitude
    valet.current_lng = payload.longitude
    await db.commit()
    await broadcast_realtime(
        f"admin:{valet.business_id}",
        "valet.location",
        {"valet_id": valet.valet_id, "latitude": payload.latitude, "longitude": payload.longitude},
    )
    return {"accepted": True, "gps_tracking_active": True}


@router.get("/me/assignments")
async def list_my_assignments(
    current_user: User = Depends(require_roles(UserRole.VALET)),
    db: AsyncSession = Depends(get_db),
):
    valet = await _get_valet_for_user(db, current_user)
    stmt = (
        select(ValetAssignment, ValetSession)
        .join(ValetSession, ValetAssignment.session_id == ValetSession.session_id)
        .where(
            ValetAssignment.valet_id == valet.valet_id,
            ValetAssignment.status.in_([ValetAssignmentStatus.ASSIGNED, ValetAssignmentStatus.ACCEPTED, ValetAssignmentStatus.IN_PROGRESS]),
        )
        .order_by(ValetAssignment.assigned_at.desc())
    )
    rows = (await db.execute(stmt)).all()
    return [
        {
            "assignment_id": va.assignment_id,
            "session_id": vs.session_id,
            "ticket_code": vs.ticket_code,
            "assignment_type": va.assignment_type.value,
            "assignment_status": va.status.value,
            "session_status": vs.session_status.value,
            "estimated_duration_sec": va.estimated_duration_sec,
        }
        for va, vs in rows
    ]


@router.post("/assignments/{assignment_id}/respond")
async def respond_assignment(
    assignment_id: str,
    payload: ValetAssignmentRespond,
    current_user: User = Depends(require_roles(UserRole.VALET)),
    db: AsyncSession = Depends(get_db),
):
    await lock_business(db, current_user.business_id)
    valet = await _get_valet_for_user(db, current_user)
    va = (await db.execute(select(ValetAssignment).where(ValetAssignment.assignment_id == assignment_id))).scalar_one_or_none()
    if va is None or va.valet_id != valet.valet_id:
        raise NotFoundError("ASSIGNMENT_NOT_FOUND", "Assignment not found for valet")
    if va.status != ValetAssignmentStatus.ASSIGNED:
        raise ConflictError("INVALID_STATE", f"Assignment already in state {va.status.value}")

    now = datetime.now(timezone.utc)
    if payload.accept:
        if valet.availability_status in (ValetAvailability.ON_BREAK, ValetAvailability.OFF_DUTY):
            raise ConflictError("VALET_UNAVAILABLE", "The assigned valet must be on duty")
        va.status = ValetAssignmentStatus.ACCEPTED
        va.accepted_at = now
        valet.gps_tracking_active = True
        await db.commit()
        return {"assignment_id": va.assignment_id, "status": va.status.value, "gps_tracking_active": True}

    # Rejected -> free this valet and re-dispatch to next best valet
    va.status = ValetAssignmentStatus.REJECTED
    va.rejection_reason = payload.rejection_reason or "Valet unavailable"
    await _release_valet_if_idle(valet)

    session = (await db.execute(select(ValetSession).where(ValetSession.session_id == va.session_id))).scalar_one()
    reassigned = await assign_best_valet(
        db,
        session_id=session.session_id,
        business_id=session.business_id,
        assignment_type=va.assignment_type,
        exclude_valet_ids={valet.valet_id},
    )
    new_valet_id = None
    if reassigned:
        _, new_valet, _ = reassigned
        new_valet_id = new_valet.valet_id
    else:
        if session.session_status == SessionStatus.COLLECTION_ASSIGNED:
            session.session_status = SessionStatus.REQUESTED
        elif session.session_status == SessionStatus.RETRIEVAL_ASSIGNED:
            session.session_status = SessionStatus.RETRIEVAL_REQUESTED

    await db.commit()
    return {"assignment_id": va.assignment_id, "status": "REJECTED", "reassigned_valet_id": new_valet_id}


@router.get("/me/metrics")
async def get_my_metrics(
    current_user: User = Depends(require_roles(UserRole.VALET)),
    db: AsyncSession = Depends(get_db),
):
    valet = await _get_valet_for_user(db, current_user)
    completed_cnt = len(
        (
            await db.execute(
                select(ValetAssignment.assignment_id).where(
                    ValetAssignment.valet_id == valet.valet_id,
                    ValetAssignment.status == ValetAssignmentStatus.COMPLETED,
                )
            )
        ).all()
    )
    return {
        "valet_id": valet.valet_id,
        "employee_name": valet.employee_name,
        "completed_assignments": completed_cnt,
        "active_assignment_count": valet.active_assignment_count,
        "avg_retrieval_seconds": valet.avg_retrieval_seconds,
        "avg_rating": float(valet.avg_rating),
        "gps_tracking_active": valet.gps_tracking_active,
    }
