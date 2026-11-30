"""Valet Session Lifecycle REST Endpoints & Secure Photo Upload."""

from __future__ import annotations

from pathlib import Path
import uuid
from fastapi import APIRouter, Depends, File, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.dependencies import assert_business_access, get_current_user, require_roles
from app.core.exceptions import BadRequestError, NotFoundError
from app.core.rate_limit import rate_limit
from app.database.session import get_db
from app.models.enums import ParkingAssignmentStatus, SessionStatus, UserRole
from app.models.operations import ParkingAssignment, ValetSession, VehicleInspection
from app.models.tenancy import ParkingFacility, ParkingSpace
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


async def _get_valet(db: AsyncSession, user: User) -> ValetStaff:
    valet = (await db.execute(select(ValetStaff).where(ValetStaff.user_id == user.user_id))).scalar_one_or_none()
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
    }


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_session_request(
    payload: SessionCreateRequest,
    db: AsyncSession = Depends(get_db),
):
    """Create a valet request (used by Admin Desk / kiosk / API)."""
    session, assigned_valet = await create_valet_request(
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
    )
    data = await _serialize_session(db, session)
    data["assigned_valet"] = assigned_valet
    return data


@router.get("")
async def list_sessions(
    business_id: str | None = None,
    status_filter: SessionStatus | None = None,
    limit: int = 50,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(ValetSession).order_by(ValetSession.request_timestamp.desc()).limit(min(limit, 200))
    if current_user.role != UserRole.SUPER_ADMIN:
        stmt = stmt.where(ValetSession.business_id == current_user.business_id)
    elif business_id:
        stmt = stmt.where(ValetSession.business_id == business_id)

    if status_filter is not None:
        stmt = stmt.where(ValetSession.session_status == status_filter)

    rows = (await db.execute(stmt)).scalars().all()
    return [await _serialize_session(db, s) for s in rows]


@router.get("/{session_id}")
async def get_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    session = (await db.execute(select(ValetSession).where(ValetSession.session_id == session_id))).scalar_one_or_none()
    if session is None:
        raise NotFoundError("SESSION_NOT_FOUND", "Valet session not found")
    assert_business_access(current_user, session.business_id)
    return await _serialize_session(db, session)


@router.post("/{session_id}/collect")
async def collect_vehicle(
    session_id: str,
    payload: CollectVehicleRequest,
    current_user: User = Depends(require_roles(UserRole.VALET)),
    db: AsyncSession = Depends(get_db),
):
    valet = await _get_valet(db, current_user)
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
    session = (await db.execute(select(ValetSession).where(ValetSession.session_id == session_id))).scalar_one_or_none()
    if session is None:
        raise NotFoundError("SESSION_NOT_FOUND", "Valet session not found")
    assert_business_access(current_user, session.business_id)

    allowed_mimes = {"image/jpeg", "image/png", "image/webp"}
    if file.content_type not in allowed_mimes:
        raise BadRequestError("INVALID_FILE_TYPE", "Only JPEG, PNG, and WEBP images are permitted")

    content = await file.read()
    settings = get_settings()
    if len(content) > settings.MAX_PHOTO_SIZE_BYTES:
        raise BadRequestError("FILE_TOO_LARGE", "Image exceeds maximum allowed 5MB size")

    ext = Path(file.filename or "photo.jpg").suffix.lower() or ".jpg"
    if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
        ext = ".jpg"

    media_dir = settings.ensure_media_dir() / session_id
    media_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{ext}"
    (media_dir / filename).write_bytes(content)
    photo_url = f"/uploads/{session_id}/{filename}"

    insp = (await db.execute(select(VehicleInspection).where(VehicleInspection.session_id == session_id))).scalar_one_or_none()
    if insp is not None:
        urls = list(insp.photo_urls or [])
        urls.append(photo_url)
        insp.photo_urls = urls
        await db.commit()

    return {"session_id": session_id, "photo_url": photo_url}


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


@router.post("/{session_id}/request-retrieval")
async def customer_request_retrieval(
    session_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Customer-triggered retrieval (available anytime after PARKED)."""
    session, valet_info = await request_retrieval(
        db, session_id=session_id, triggered_by="WHATSAPP_BUTTON", actor_id="customer"
    )
    data = await _serialize_session(db, session)
    data["assigned_valet"] = valet_info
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
        triggered_by=f"ADMIN_OVERRIDE:{payload.reason}",
        actor_id=current_user.user_id,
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
        db, session_id=session_id, valet=valet, stage=payload.stage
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
    )
    return await _serialize_session(db, session)


@router.post("/{session_id}/admin-override-handover")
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
    current_user: User = Depends(require_roles(UserRole.VALET, UserRole.BUSINESS_ADMIN, UserRole.SUPER_ADMIN)),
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
