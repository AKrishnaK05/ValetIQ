"""Tenant resource checks and the lock order for operational mutations."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import assert_business_access
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.models.enums import UserRole, ValetAssignmentStatus, ValetAssignmentType
from app.models.operations import ValetAssignment, ValetSession
from app.models.tenancy import Business, BusinessFacilityLink, ParkingFacility

ADMIN_ROLES = (UserRole.SUPER_ADMIN, UserRole.BUSINESS_ADMIN)
ACTIVE_ASSIGNMENT = (ValetAssignmentStatus.ASSIGNED, ValetAssignmentStatus.ACCEPTED, ValetAssignmentStatus.IN_PROGRESS)


def tenant_scope(user, requested: str | None = None) -> str | None:
    target = requested if requested is not None else user.business_id
    if user.role != UserRole.SUPER_ADMIN and not target:
        raise ForbiddenError("TENANT_REQUIRED", "An active business membership is required")
    if target is not None:
        assert_business_access(user, target)
    return target


async def lock_business(db: AsyncSession, business_id: str) -> Business:
    business = await db.scalar(select(Business).where(Business.business_id == business_id)
                               .with_for_update().execution_options(populate_existing=True))
    if business is None:
        raise NotFoundError("BUSINESS_NOT_FOUND", "Business not found")
    return business


async def locked_session(db: AsyncSession, session_id: str, *, user=None) -> ValetSession:
    business_id = await db.scalar(select(ValetSession.business_id).where(ValetSession.session_id == session_id))
    if business_id is None:
        raise NotFoundError("SESSION_NOT_FOUND", "Valet session not found")
    if user is not None:
        assert_business_access(user, business_id)
    await lock_business(db, business_id)
    session = await db.scalar(select(ValetSession).where(ValetSession.session_id == session_id)
                              .with_for_update().execution_options(populate_existing=True))
    if session is None:
        raise NotFoundError("SESSION_NOT_FOUND", "Valet session not found")
    return session


async def active_assignment(
    db: AsyncSession, session_id: str, kind: ValetAssignmentType | None = None,
) -> ValetAssignment | None:
    statement = select(ValetAssignment).where(
        ValetAssignment.session_id == session_id, ValetAssignment.status.in_(ACTIVE_ASSIGNMENT)
    )
    if kind is not None:
        statement = statement.where(ValetAssignment.assignment_type == kind)
    return await db.scalar(statement.limit(1).execution_options(populate_existing=True))


async def require_assignment(db: AsyncSession, session_id: str, valet_id: str, kind=None) -> ValetAssignment:
    assignment = await active_assignment(db, session_id, kind)
    if assignment is None or assignment.valet_id != valet_id:
        raise ForbiddenError("ASSIGNMENT_REQUIRED", "This action requires the assigned valet")
    return assignment


async def facility_access(db: AsyncSession, facility_id: str, user, *, manage: bool = False) -> ParkingFacility:
    facility = await db.get(ParkingFacility, facility_id)
    if facility is None:
        raise NotFoundError("FACILITY_NOT_FOUND", "Parking facility not found")
    if user.role == UserRole.SUPER_ADMIN:
        return facility
    tenant = tenant_scope(user)
    if facility.owner_business_id == tenant and (not manage or user.role in (*ADMIN_ROLES, UserRole.FACILITY_MANAGER)):
        return facility
    if not manage and await facility_linked(db, facility_id, tenant):
        return facility
    raise ForbiddenError("FACILITY_FORBIDDEN", "This facility is outside your permitted scope")


async def facility_linked(db: AsyncSession, facility_id: str, business_id: str) -> bool:
    return bool(await db.scalar(select(BusinessFacilityLink.link_id).where(
        BusinessFacilityLink.facility_id == facility_id, BusinessFacilityLink.business_id == business_id,
        BusinessFacilityLink.is_active.is_(True),
    )))


def ensure_capacity(valet, max_active: int) -> None:
    if valet.active_assignment_count >= max_active:
        raise ConflictError("VALET_AT_CAPACITY", "Valet has reached the active assignment limit")
