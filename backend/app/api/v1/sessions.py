"""Valet Session Lifecycle REST Endpoints & Secure Photo Upload."""

from __future__ import annotations

import uuid
from fastapi import APIRouter, Depends, File, Header, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from typing import Literal
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.customer_access import customer_ticket, locked_ticket, new_ticket_token, ticket_digest
from app.core.dependencies import assert_business_access, get_current_user, require_roles
from app.core.exceptions import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.core.rate_limit import enforce_admin_pin_budget, rate_limit
from app.core.resources import ADMIN_ROLES, active_assignment, locked_session, require_assignment, tenant_scope
from app.core.security_audit import audit
from app.database.session import get_db
from app.models.enums import ParkingAssignmentStatus, SessionStatus, UserRole, ValetAssignmentType
from app.models.operations import ParkingAssignment, ValetAssignment, ValetSession, VehicleInspection
from app.models.tenancy import Business, ParkingFacility, ParkingSpace
from app.models.users import Customer, User, ValetStaff, Vehicle
from app.schemas.sessions import (
    AdminCancelSessionRequest,
    AdminOverrideHandoverRequest,
    AdminRetrieveRequest,
    AdminSessionUpdateRequest,
    CollectVehicleRequest,
    ConfirmParkedRequest,
    OverrideSlotRequest,
    RetrievalProgressRequest,
    SessionCreateRequest,
    VerifyHandoverRequest,
)
from app.services.inspection_media import normalize_photo, photo_path
from app.services.dispatch import assign_best_valet
from app.services.event_bus import commit_with_realtime, record_domain_event, stage_realtime
from app.services.otp_service import issue_handover_otp, verify_admin_override_pin
from app.services.lifecycle import (
    admin_update_session_details,
    advance_retrieval_progress,
    cancel_valet_session,
    collect_and_inspect_vehicle,
    complete_handover,
    confirm_parked,
    create_valet_request,
    override_parking_slot,
    request_retrieval,
)

router = APIRouter(prefix="/sessions", tags=["Sessions"])
media_legacy_router = APIRouter()


class CustomerCredentialChange(BaseModel):
    action: Literal["rotate", "revoke"]
    reason: str = Field(min_length=5, max_length=200)
    admin_pin: str = Field(min_length=4, max_length=12)



async def _get_valet(db: AsyncSession, user: User) -> ValetStaff:
    valet = (await db.execute(select(ValetStaff).where(ValetStaff.user_id == user.user_id, ValetStaff.business_id == user.business_id))).scalar_one_or_none()
    if valet is None:
        raise NotFoundError("VALET_PROFILE_NOT_FOUND", "No valet profile linked to current user")
    return valet


async def _serialize_session(db: AsyncSession, session: ValetSession) -> dict:
    p_assign = (
        await db.execute(
            select(ParkingAssignment, ParkingSpace, ParkingFacility)
            .join(ParkingSpace, ParkingAssignment.space_id == ParkingSpace.space_id)
            .join(ParkingFacility, ParkingAssignment.facility_id == ParkingFacility.facility_id)
            .where(
                ParkingAssignment.session_id == session.session_id,
                ParkingAssignment.status.in_([ParkingAssignmentStatus.RESERVED, ParkingAssignmentStatus.OCCUPIED]),
            )
        )
    ).first()
    loc = None
    if p_assign:
        pa, sp, fac = p_assign
        loc = {
            "facility_id": fac.facility_id,
            "facility_name": fac.facility_name,
            "space_id": sp.space_id,
            "zone": sp.zone,
            "row": sp.row_label,
            "slot_number": sp.slot_number,
            "assignment_status": pa.status.value,
        }
    cust = (await db.execute(select(Customer).where(Customer.customer_id == session.customer_id))).scalar_one_or_none()
    veh = (await db.execute(select(Vehicle).where(Vehicle.vehicle_id == session.vehicle_id))).scalar_one_or_none()

    if cust is not None and cust.business_id != session.business_id:
        cust = None
    inspection = await db.scalar(select(VehicleInspection).where(VehicleInspection.session_id == session.session_id))
    return {
        "session_id": session.session_id,
        "ticket_code": session.ticket_code,
        "customer_id": session.customer_id,
        "customer_name": cust.customer_name if cust else None,
        "customer_phone": cust.phone_number if cust else None,
        "vehicle_id": session.vehicle_id,
        "registration_number": veh.registration_number if veh else None,
        "vehicle_model": veh.vehicle_model if veh else None,
        "vehicle_type": veh.vehicle_type if veh else None,
        "vehicle_size": veh.vehicle_size.value if veh else None,
        "vehicle_color": veh.vehicle_color if veh else None,
        "request_channel": session.request_channel,
        "business_id": session.business_id,
        "session_status": session.session_status.value,
        "request_timestamp": session.request_timestamp,
        "collection_timestamp": session.collection_timestamp,
        "parking_timestamp": session.parking_timestamp,
        "retrieval_request_timestamp": session.retrieval_request_timestamp,
        "retrieval_start_timestamp": session.retrieval_start_timestamp,
        "vehicle_ready_timestamp": session.vehicle_ready_timestamp,
        "handover_timestamp": session.handover_timestamp,
        "estimated_retrieval_eta_sec": session.estimated_retrieval_eta_sec,
        "total_parking_duration_sec": session.total_parking_duration_sec,
        "total_retrieval_time_sec": session.total_retrieval_time_sec,
        "parking_location": loc,
        "inspection_photo_urls": inspection.photo_urls if inspection else [],
    }


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_session_request(
    payload: SessionCreateRequest,
    current_user: User = Depends(require_roles(*ADMIN_ROLES)),
    idempotency_key: str | None = Header(default=None, min_length=22, max_length=128),
    db: AsyncSession = Depends(get_db),
):
    """Create a valet request (used by Admin Desk / kiosk / API)."""
    assert_business_access(current_user, payload.business_id)
    session, assigned_valet, raw_token = await create_valet_request(
        db,
        business_id=payload.business_id,
        customer_phone=payload.customer_phone,
        customer_name=payload.customer_name,
        registration_number=payload.registration_number,
        vehicle_model=payload.vehicle_model,
        vehicle_type=payload.vehicle_type,
        vehicle_size=payload.vehicle_size,
        fuel_type=payload.fuel_type,
        vehicle_color=payload.vehicle_color,
        channel=payload.channel,
        idempotency_key=idempotency_key,
        caller_scope=current_user.user_id,
    )
    data = await _serialize_session(db, session)
    data["assigned_valet"] = assigned_valet
    data["customer_token"] = raw_token
    return data


@router.get("")
async def list_sessions(
    business_id: str | None = None,
    status_filter: SessionStatus | None = None,
    limit: int = 50,
    current_user: User = Depends(require_roles(*ADMIN_ROLES, UserRole.VALET)),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(ValetSession).order_by(ValetSession.request_timestamp.desc()).limit(min(limit, 200))
    target = tenant_scope(current_user, business_id)
    if target is not None:
        stmt = stmt.where(ValetSession.business_id == target)
    if current_user.role == UserRole.VALET:
        valet = await _get_valet(db, current_user)
        stmt = stmt.where(ValetSession.session_id.in_(
            select(ValetAssignment.session_id).where(ValetAssignment.valet_id == valet.valet_id)
        ))

    if status_filter is not None:
        stmt = stmt.where(ValetSession.session_status == status_filter)

    rows = (await db.execute(stmt)).scalars().all()
    return [await _serialize_session(db, s) for s in rows]


@router.get("/{session_id}")
async def get_session(
    session_id: str,
    current_user: User = Depends(require_roles(*ADMIN_ROLES, UserRole.VALET)),
    db: AsyncSession = Depends(get_db),
):
    session = (await db.execute(select(ValetSession).where(ValetSession.session_id == session_id))).scalar_one_or_none()
    if session is None:
        raise NotFoundError("SESSION_NOT_FOUND", "Valet session not found")
    assert_business_access(current_user, session.business_id)
    if current_user.role == UserRole.VALET:
        valet = await _get_valet(db, current_user)
        if not await db.scalar(select(ValetAssignment.assignment_id).where(
            ValetAssignment.session_id == session_id, ValetAssignment.valet_id == valet.valet_id,
        ).limit(1)):
            raise ForbiddenError("ASSIGNMENT_REQUIRED", "This session is not assigned to you")
    return await _serialize_session(db, session)


@router.post("/{session_id}/collect")
async def collect_vehicle(
    session_id: str,
    payload: CollectVehicleRequest,
    current_user: User = Depends(require_roles(UserRole.VALET)),
    db: AsyncSession = Depends(get_db),
):
    valet = await _get_valet(db, current_user)
    for url in payload.photo_urls:
        name = url.rsplit("/", 1)[-1]
        if url not in (f"/uploads/{session_id}/{name}", f"/api/v1/sessions/{session_id}/photos/{name}") or not photo_path(session_id, name).is_file():
            raise BadRequestError("INVALID_PHOTO_REFERENCE", "Use an uploaded photo belonging to this session")
    session, loc = await collect_and_inspect_vehicle(
        db,
        session_id=session_id,
        valet=valet,
        fuel_level_pct=payload.fuel_level_pct,
        odometer_km=payload.odometer_km,
        existing_damage_flag=payload.existing_damage_flag,
        damage_notes=payload.damage_notes,
        photo_urls=payload.photo_urls,
        vehicle_model=payload.vehicle_model,
        vehicle_size=payload.vehicle_size,
    )
    data = await _serialize_session(db, session)
    data["parking_location"] = loc
    return data


@router.post("/{session_id}/photos")
async def upload_inspection_photo(
    session_id: str,
    file: UploadFile = File(...),
    current_user: User = Depends(require_roles(UserRole.VALET)),
    db: AsyncSession = Depends(get_db),
):
    session = await locked_session(db, session_id, user=current_user)
    valet = await _get_valet(db, current_user)
    await require_assignment(db, session_id, valet.valet_id, ValetAssignmentType.COLLECTION)
    if session.session_status not in (SessionStatus.COLLECTION_ASSIGNED, SessionStatus.PARKING_ASSIGNED):
        raise ConflictError("INVALID_STATE", "Inspection uploads are allowed during collection and parking")
    maximum = get_settings().MAX_PHOTO_SIZE_BYTES
    content = await file.read(maximum + 1)
    if len(content) > maximum:
        raise BadRequestError("FILE_TOO_LARGE", "Inspection photo exceeds the file size limit")
    content, extension = normalize_photo(content, file.content_type)
    filename = uuid.uuid4().hex + extension
    path = photo_path(session_id, filename)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as target:
        target.write(content)
    url = f"/api/v1/sessions/{session_id}/photos/{filename}"
    inspection = await db.scalar(select(VehicleInspection).where(VehicleInspection.session_id == session_id))
    if inspection is not None:
        inspection.photo_urls = [*inspection.photo_urls, url]
    audit(db, "INSPECTION_PHOTO_UPLOADED", actor_type="VALET", actor_id=current_user.user_id,
          business_id=session.business_id, session_id=session_id, photo_id=filename)
    await db.commit()
    return {"session_id": session_id, "photo_url": url}


@media_legacy_router.get("/uploads/{session_id}/{filename}", include_in_schema=False)
@router.get("/{session_id}/photos/{filename}")
async def get_inspection_photo(
    session_id: str,
    filename: str,
    current_user: User = Depends(require_roles(*ADMIN_ROLES, UserRole.VALET)),
    db: AsyncSession = Depends(get_db),
):
    path = photo_path(session_id, filename)
    session = await db.get(ValetSession, session_id)
    if session is None:
        raise NotFoundError("PHOTO_NOT_FOUND", "Inspection photo not found")
    assert_business_access(current_user, session.business_id)
    if current_user.role == UserRole.VALET:
        valet = await _get_valet(db, current_user)
        await require_assignment(db, session_id, valet.valet_id)
    if not path.is_file():
        raise NotFoundError("PHOTO_NOT_FOUND", "Inspection photo not found")
    audit(db, "INSPECTION_PHOTO_READ", actor_type="STAFF", actor_id=current_user.user_id,
          business_id=session.business_id, session_id=session_id, photo_id=filename)
    await db.commit()
    return FileResponse(path, headers={"Cache-Control": "private, no-store"})


@router.post("/{session_id}/confirm-parked")
async def confirm_vehicle_parked(
    session_id: str,
    _: ConfirmParkedRequest,
    current_user: User = Depends(require_roles(UserRole.VALET)),
    db: AsyncSession = Depends(get_db),
):
    valet = await _get_valet(db, current_user)
    session, loc = await confirm_parked(db, session_id=session_id, valet=valet)
    data = await _serialize_session(db, session)
    data["parking_location"] = loc
    return data


@router.post("/{session_id}/request-retrieval", dependencies=[Depends(rate_limit("customer_retrieve", max_requests=20))])
async def customer_request_retrieval(
    session_id: str,
    ticket: ValetSession = Depends(customer_ticket),
    db: AsyncSession = Depends(get_db),
):
    if ticket.session_id != session_id:
        raise ForbiddenError("TICKET_SCOPE", "Ticket cannot access another session")
    locked = await locked_ticket(db, ticket)
    session, valet_info = await request_retrieval(
        db, session_id=session_id, triggered_by="CUSTOMER_TICKET", actor_id=ticket.customer_id, locked=locked,
    )
    data = await _serialize_session(db, session)
    data["assigned_valet"] = valet_info
    data.pop("inspection_photo_urls", None)
    return data


@router.post("/{session_id}/admin-retrieve")
async def admin_trigger_retrieval(
    session_id: str,
    payload: AdminRetrieveRequest,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.BUSINESS_ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    """Admin-initiated retrieval when customer phone is unreachable/offline."""
    existing = (await db.execute(select(ValetSession).where(ValetSession.session_id == session_id))).scalar_one_or_none()
    if existing is None:
        raise NotFoundError("SESSION_NOT_FOUND", "Valet session not found")
    assert_business_access(current_user, existing.business_id)

    session, valet_info = await request_retrieval(
        db,
        session_id=session_id,
        triggered_by="ADMIN_OVERRIDE",
        actor_id=current_user.user_id,
        reason=payload.reason,
    )
    data = await _serialize_session(db, session)
    data["assigned_valet"] = valet_info
    return data


@router.post("/{session_id}/retrieval-progress")
async def update_retrieval_progress(
    session_id: str,
    payload: RetrievalProgressRequest,
    current_user: User = Depends(require_roles(UserRole.VALET, UserRole.BUSINESS_ADMIN, UserRole.SUPER_ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    valet = None
    if current_user.role == UserRole.VALET:
        valet = await _get_valet(db, current_user)
    else:
        existing = (await db.execute(select(ValetSession).where(ValetSession.session_id == session_id))).scalar_one_or_none()
        if existing is None:
            raise NotFoundError("SESSION_NOT_FOUND", "Valet session not found")
        assert_business_access(current_user, existing.business_id)

    session, issued_otp = await advance_retrieval_progress(
        db, session_id=session_id, valet=valet, stage=payload.stage, actor_id=current_user.user_id
    )
    data = await _serialize_session(db, session)
    data["otp_issued"] = issued_otp is not None
    return data


@router.post("/{session_id}/verify-handover", dependencies=[Depends(rate_limit("otp_verify", max_requests=15, window_sec=60))])
async def verify_otp_and_handover(
    session_id: str,
    payload: VerifyHandoverRequest,
    current_user: User = Depends(require_roles(UserRole.VALET)),
    db: AsyncSession = Depends(get_db),
):
    valet = await _get_valet(db, current_user)
    session = await complete_handover(
        db,
        session_id=session_id,
        actor_type="VALET",
        actor_id=valet.valet_id,
        otp_input=payload.otp,
        valet_id=valet.valet_id,
    )
    return await _serialize_session(db, session)


@router.post("/{session_id}/admin-override-handover", dependencies=[Depends(rate_limit("admin_handover", max_requests=8))])
async def admin_override_handover(
    session_id: str,
    payload: AdminOverrideHandoverRequest,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.BUSINESS_ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    """Emergency handover verified by Business Admin PIN & mandatory audit reason."""
    existing = (await db.execute(select(ValetSession).where(ValetSession.session_id == session_id))).scalar_one_or_none()
    if existing is None:
        raise NotFoundError("SESSION_NOT_FOUND", "Valet session not found")
    assert_business_access(current_user, existing.business_id)

    session = await complete_handover(
        db,
        session_id=session_id,
        actor_type="ADMIN",
        actor_id=current_user.user_id,
        admin_pin=payload.admin_pin,
        override_reason=payload.override_reason,
    )
    return await _serialize_session(db, session)


@router.post("/{session_id}/override-slot")
async def override_slot(
    session_id: str,
    payload: OverrideSlotRequest,
    current_user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    existing = (await db.execute(select(ValetSession).where(ValetSession.session_id == session_id))).scalar_one_or_none()
    if existing is None:
        raise NotFoundError("SESSION_NOT_FOUND", "Valet session not found")
    assert_business_access(current_user, existing.business_id)

    return await override_parking_slot(
        db,
        session_id=session_id,
        new_space_id=payload.new_space_id,
        actor_id=current_user.user_id,
        reason=payload.reason,
    )


@router.patch("/{session_id}")
async def admin_update_session(
    session_id: str,
    payload: AdminSessionUpdateRequest,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.BUSINESS_ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    """Allow Business Admin / Super Admin to directly edit vehicle or customer details on a session."""
    existing = (await db.execute(select(ValetSession).where(ValetSession.session_id == session_id))).scalar_one_or_none()
    if existing is None:
        raise NotFoundError("SESSION_NOT_FOUND", "Valet session not found")
    assert_business_access(current_user, existing.business_id)

    updated = await admin_update_session_details(
        db,
        session_id=session_id,
        actor_id=current_user.user_id,
        registration_number=payload.registration_number,
        vehicle_model=payload.vehicle_model,
        vehicle_type=payload.vehicle_type,
        vehicle_size=payload.vehicle_size,
        vehicle_color=payload.vehicle_color,
        customer_name=payload.customer_name,
        customer_phone=payload.customer_phone,
    )
    return await _serialize_session(db, updated)


@router.post("/{session_id}/cancel")
async def admin_cancel_session(
    session_id: str,
    payload: AdminCancelSessionRequest,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.BUSINESS_ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    """Allow Business Admin / Super Admin to cancel an active valet session and release its slot."""
    existing = (await db.execute(select(ValetSession).where(ValetSession.session_id == session_id))).scalar_one_or_none()
    if existing is None:
        raise NotFoundError("SESSION_NOT_FOUND", "Valet session not found")
    assert_business_access(current_user, existing.business_id)

    cancelled = await cancel_valet_session(
        db,
        session_id=session_id,
        actor_id=current_user.user_id,
        reason=payload.reason,
    )
    return await _serialize_session(db, cancelled)


@router.post("/{session_id}/handover-code/regenerate", dependencies=[Depends(rate_limit("otp_regenerate", max_requests=8))])
async def regenerate_handover_code(
    session_id: str,
    current_user: User = Depends(require_roles(*ADMIN_ROLES, UserRole.VALET)),
    db: AsyncSession = Depends(get_db),
):
    session = await locked_session(db, session_id, user=current_user)
    if current_user.role == UserRole.VALET:
        valet = await _get_valet(db, current_user)
        await require_assignment(db, session_id, valet.valet_id, ValetAssignmentType.RETRIEVAL)
    if session.session_status != SessionStatus.READY_FOR_PICKUP:
        raise ConflictError("INVALID_STATE", "Vehicle is not ready for pickup")
    issue_handover_otp(session)
    audit(db, "OTP_REGENERATED", actor_type="STAFF", actor_id=current_user.user_id,
          business_id=session.business_id, session_id=session_id)
    await db.commit()
    return {"expires_at": session.otp_expires_at}


@router.post("/{session_id}/customer-credential", dependencies=[Depends(rate_limit("credential_recovery", max_requests=8))])
async def update_customer_credential(
    session_id: str,
    payload: CustomerCredentialChange,
    current_user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    session = await locked_session(db, session_id, user=current_user)
    if session.session_status == SessionStatus.CANCELLED or (
        session.session_status == SessionStatus.COMPLETED and payload.action == "rotate"
    ):
        raise ConflictError("INVALID_STATE", "Replacement credentials require active custody")
    if len(payload.reason.strip()) < 5:
        raise BadRequestError("REASON_REQUIRED", "Document the customer identity and custody verification procedure")
    business = await db.get(Business, session.business_id)
    await enforce_admin_pin_budget(session.business_id)
    verify_admin_override_pin(business, payload.admin_pin)
    token = new_ticket_token() if payload.action == "rotate" else None
    session.customer_token = ticket_digest(token) if token else None
    if token and session.session_status == SessionStatus.READY_FOR_PICKUP:
        issue_handover_otp(session)
    else:
        session.otp_hash = None
        session.otp_expires_at = None
    audit(db, "CUSTOMER_CREDENTIAL_CHANGED", actor_type="ADMIN", actor_id=current_user.user_id,
          business_id=session.business_id, session_id=session_id, operation=payload.action,
          reason=payload.reason.strip().replace(payload.admin_pin, "[redacted]"))
    await db.commit()
    return {"action": payload.action, "customer_token": token}


@router.post("/{session_id}/retry-assignment")
async def retry_assignment(
    session_id: str,
    user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    session = await locked_session(db, session_id, user=user)
    if session.session_status == SessionStatus.REQUESTED:
        kind, next_state = ValetAssignmentType.COLLECTION, SessionStatus.COLLECTION_ASSIGNED
        target = None
    elif session.session_status == SessionStatus.RETRIEVAL_REQUESTED:
        kind, next_state = ValetAssignmentType.RETRIEVAL, SessionStatus.RETRIEVAL_ASSIGNED
        target = await db.scalar(select(ParkingAssignment.facility_id).where(
            ParkingAssignment.session_id == session_id, ParkingAssignment.status == ParkingAssignmentStatus.OCCUPIED,
        ))
        if target is None:
            raise ConflictError("NO_OCCUPIED_SPACE", "Retrieval requires an occupied parking assignment")
    else:
        raise ConflictError("INVALID_STATE", "The session has no pending assignment")
    assigned = await assign_best_valet(
        db, session_id=session_id, business_id=session.business_id, assignment_type=kind, target_facility_id=target,
    )
    if assigned is None:
        raise ConflictError("NO_VALET_AVAILABLE", "No eligible valet has capacity")
    assignment, valet, eta = assigned
    session.session_status = next_state
    if kind == ValetAssignmentType.RETRIEVAL:
        session.estimated_retrieval_eta_sec = eta
    await record_domain_event(
        db, aggregate_type="valet_session", aggregate_id=session_id, event_type="valet.assigned",
        business_id=session.business_id, session_id=session_id,
        payload={"valet_id": valet.valet_id, "assignment_id": assignment.assignment_id, "assignment_type": kind.value},
        actor_type="ADMIN", actor_id=user.user_id, audit_action="ASSIGNMENT_RETRIED",
    )
    stage_realtime(db, f"valet:{valet.valet_id}", "assignment.new", {"session_id": session_id, "type": kind.value})
    for channel in (f"admin:{session.business_id}", f"customer:{session_id}"):
        stage_realtime(db, channel, "session.updated", {"session_id": session_id, "status": next_state.value})
    await commit_with_realtime(db)
    return {"session_id": session_id, "session_status": next_state.value, "valet_id": valet.valet_id}
