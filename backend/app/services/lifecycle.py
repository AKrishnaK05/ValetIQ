"""Core ValetIQ Vehicle & Session Lifecycle State Machine."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import hmac
import json
import re
import secrets
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.customer_access import new_ticket_token, ticket_digest, ticket_live
from app.core.exceptions import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.core.rate_limit import enforce_admin_pin_budget
from app.core.resources import active_assignment, ensure_capacity, facility_linked, lock_business, locked_session, require_assignment
from app.core.security_audit import audit
from app.models.enums import (
    ParkingAssignmentStatus,
    SessionStatus,
    SpaceOccupancy,
    ValetAssignmentStatus,
    ValetAssignmentType,
    ValetAvailability,
    VehicleSize,
)
from app.models.operations import (
    NotificationLog,
    ParkingAssignment,
    Payment,
    ValetAssignment,
    ValetSession,
    VehicleInspection,
)
from app.models.tenancy import Business, ParkingFacility, ParkingSpace
from app.models.users import Customer, ValetStaff, Vehicle
from app.services.allocation import allocate_parking_space
from app.services.dispatch import assign_best_valet
from app.services.event_bus import broadcast_realtime, commit_with_realtime, record_domain_event
from app.services.notification_service import (
    cancel_pending_reminders,
    dispatch_customer_notification,
    schedule_retrieval_reminder,
)
from app.services.otp_service import (
    issue_handover_otp,
    verify_admin_override_pin,
    verify_session_otp,
)


def _ensure_tz(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _generate_ticket_code() -> str:
    return f"VIQ-{secrets.token_hex(8).upper()}"


async def _broadcast_session_update(session: ValetSession, extra: dict | None = None) -> None:
    payload = {"session_id": session.session_id, "status": session.session_status.value}
    if extra:
        payload.update(extra)
    await broadcast_realtime(f"admin:{session.business_id}", "session.updated", payload)
    if session.customer_token:
        await broadcast_realtime(f"customer:{session.session_id}", "session.updated", payload)


async def _release_valet_if_idle(valet: ValetStaff | None) -> None:
    if valet is None:
        return
    valet.active_assignment_count = max(0, valet.active_assignment_count - 1)
    if valet.active_assignment_count == 0:
        if valet.availability_status in (ValetAvailability.BUSY_COLLECTION, ValetAvailability.BUSY_RETRIEVAL):
            valet.availability_status = ValetAvailability.AVAILABLE
        # Stop live GPS tracking once vehicle is parked or delivered
        valet.gps_tracking_active = False
        valet.current_lat = None
        valet.current_lng = None


async def create_valet_request(
    db: AsyncSession,
    *,
    business_id: str,
    customer_phone: str | None,
    customer_name: str | None,
    registration_number: str,
    vehicle_model: str,
    vehicle_type: str,
    vehicle_size: VehicleSize,
    fuel_type: str,
    vehicle_color: str | None = None,
    channel: str = "QR_WEB",
    idempotency_key: str | None = None,
    caller_scope: str = "qr",
) -> tuple[ValetSession, dict | None, str]:
    biz = await lock_business(db, business_id)
    if not biz.is_active or (channel == "QR_WEB" and not biz.qr_active):
        raise NotFoundError("BUSINESS_NOT_FOUND", "Business not found or inactive")
    reg_norm = registration_number.strip().upper()
    request_key = fingerprint = None
    customer_token = new_ticket_token()
    if idempotency_key:
        if not re.fullmatch(r"[A-Za-z0-9_-]{22,128}", idempotency_key):
            raise BadRequestError("INVALID_IDEMPOTENCY_KEY", "Use an opaque, URL-safe request key")
        secret = get_settings().SECRET_KEY.encode()
        scope = json.dumps([business_id, channel, caller_scope, idempotency_key], separators=(",", ":")).encode()
        request_key = hmac.new(secret, b"valetiq-intake-key:" + scope, hashlib.sha256).hexdigest()
        fingerprint = hmac.new(secret, json.dumps([
            customer_phone, customer_name, reg_norm, vehicle_model, vehicle_type,
            vehicle_size.value, fuel_type, vehicle_color,
        ]).encode(), hashlib.sha256).hexdigest()
        customer_token = hmac.new(secret, b"valetiq-intake-ticket:" + scope, hashlib.sha256).hexdigest()
        existing = await db.scalar(select(ValetSession).where(
            ValetSession.business_id == business_id, ValetSession.request_key == request_key,
        ))
        if existing is not None:
            if not hmac.compare_digest(existing.request_fingerprint or "", fingerprint):
                raise ConflictError("IDEMPOTENCY_CONFLICT", "Request key is already bound to another payload")
            if not ticket_live(existing) or existing.customer_token != ticket_digest(customer_token):
                raise ConflictError("IDEMPOTENCY_EXPIRED", "The original ticket is no longer available")
            assignment = await active_assignment(db, existing.session_id, ValetAssignmentType.COLLECTION)
            assigned = None
            if assignment is not None:
                staff = await db.get(ValetStaff, assignment.valet_id)
                assigned = {"valet_id": assignment.valet_id, "employee_name": staff.employee_name,
                            "eta_sec": assignment.estimated_duration_sec}
            return existing, assigned, customer_token

    duplicate = await db.scalar(select(ValetSession.session_id).join(Vehicle).where(
        ValetSession.business_id == business_id,
        Vehicle.registration_number == reg_norm,
        ValetSession.session_status.notin_([SessionStatus.COMPLETED, SessionStatus.CANCELLED]),
    ).limit(1))
    if duplicate:
        raise ConflictError("ACTIVE_SESSION_EXISTS", "This venue already has an active ticket for the vehicle")

    phone_norm = customer_phone.strip() if customer_phone and customer_phone.strip() else f"WEB-{secrets.token_hex(6)}"

    # Lookup or create customer
    cust = (await db.execute(select(Customer).where(Customer.business_id == business_id, Customer.phone_number == phone_norm))).scalar_one_or_none()
    if cust is None:
        cust = Customer(
            business_id=business_id,
            customer_name=customer_name,
            phone_number=phone_norm,
            customer_type="WALK_IN",
        )
        db.add(cust)
        await db.flush()
    elif customer_name and not cust.customer_name:
        cust.customer_name = customer_name

    # Lookup or create vehicle
    veh = (
        await db.execute(
            select(Vehicle).where(Vehicle.customer_id == cust.customer_id, Vehicle.registration_number == reg_norm)
        )
    ).scalar_one_or_none()
    if veh is None:
        veh = Vehicle(
            customer_id=cust.customer_id,
            registration_number=reg_norm,
            vehicle_model=vehicle_model,
            vehicle_type=vehicle_type,
            vehicle_size=vehicle_size,
            vehicle_color=vehicle_color.strip() if vehicle_color else None,
            fuel_type=fuel_type,
        )
        db.add(veh)
        await db.flush()
    elif vehicle_color and not veh.vehicle_color:
        veh.vehicle_color = vehicle_color.strip()

    ticket_code = _generate_ticket_code()
    session = ValetSession(
        ticket_code=ticket_code,
        customer_token=ticket_digest(customer_token),
        request_key=request_key,
        request_fingerprint=fingerprint,
        request_channel=channel,
        customer_id=cust.customer_id,
        vehicle_id=veh.vehicle_id,
        business_id=business_id,
        session_status=SessionStatus.REQUESTED,
        request_timestamp=datetime.now(timezone.utc),
    )
    db.add(session)
    await db.flush()

    await record_domain_event(
        db,
        aggregate_type="valet_session",
        aggregate_id=session.session_id,
        event_type="vehicle.requested",
        business_id=business_id,
        session_id=session.session_id,
        payload={
            "ticket_code": ticket_code,
            "customer_id": cust.customer_id,
            "vehicle_id": veh.vehicle_id,
            "vehicle_size": vehicle_size.value,
            "channel": channel,
        },
        actor_type="CUSTOMER",
        actor_id=cust.customer_id,
        audit_action="SESSION_REQUESTED",
    )

    # Attempt immediate collection valet dispatch
    assigned_valet_info = None
    dispatch_res = await assign_best_valet(
        db,
        session_id=session.session_id,
        business_id=business_id,
        assignment_type=ValetAssignmentType.COLLECTION,
    )
    if dispatch_res:
        va, valet, eta_sec = dispatch_res
        session.session_status = SessionStatus.COLLECTION_ASSIGNED
        assigned_valet_info = {"valet_id": valet.valet_id, "employee_name": valet.employee_name, "eta_sec": eta_sec}
        await record_domain_event(
            db,
            aggregate_type="valet_session",
            aggregate_id=session.session_id,
            event_type="valet.assigned",
            business_id=business_id,
            session_id=session.session_id,
            payload={"assignment_id": va.assignment_id, "valet_id": valet.valet_id, "assignment_type": "COLLECTION"},
        )

    await dispatch_customer_notification(
        db,
        session_id=session.session_id,
        template_name="TICKET_CREATED",
        payload={"ticket_code": ticket_code},
    )

    await commit_with_realtime(db)
    await db.refresh(session)
    await _broadcast_session_update(session)
    if assigned_valet_info:
        await broadcast_realtime(f"valet:{assigned_valet_info['valet_id']}", "assignment.new", {"session_id": session.session_id, "type": "COLLECTION"})
    return session, assigned_valet_info, customer_token


async def collect_and_inspect_vehicle(
    db: AsyncSession,
    *,
    session_id: str,
    valet: ValetStaff,
    fuel_level_pct: int | None,
    odometer_km: int | None,
    existing_damage_flag: bool,
    damage_notes: str | None,
    photo_urls: list[str],
    vehicle_model: str | None = None,
    vehicle_size: VehicleSize | None = None,
) -> tuple[ValetSession, dict]:
    session = await locked_session(db, session_id)
    if session.business_id != valet.business_id:
        raise ForbiddenError("ASSIGNMENT_REQUIRED", "This action requires a valet from the session's business")
    await db.refresh(valet, with_for_update=True)
    if session.session_status not in (SessionStatus.REQUESTED, SessionStatus.COLLECTION_ASSIGNED):
        raise ConflictError("INVALID_STATE", f"Cannot collect vehicle in state {session.session_status.value}")

    veh = (await db.execute(select(Vehicle).where(Vehicle.vehicle_id == session.vehicle_id))).scalar_one()
    customer = await db.get(Customer, session.customer_id)
    if customer.business_id != session.business_id and (
        (vehicle_model and vehicle_model != veh.vehicle_model) or (vehicle_size and vehicle_size != veh.vehicle_size)
    ):
        raise ConflictError("LEGACY_CONTACT_READ_ONLY", "Legacy shared vehicle details cannot be edited")
    if vehicle_model:
        veh.vehicle_model = vehicle_model
    if vehicle_size:
        veh.vehicle_size = vehicle_size

    now = datetime.now(timezone.utc)
    session.collection_timestamp = now
    session.session_status = SessionStatus.RECEIVED

    # Complete/ensure collection valet assignment
    va = (
        await db.execute(
            select(ValetAssignment).where(
                ValetAssignment.session_id == session_id,
                ValetAssignment.assignment_type == ValetAssignmentType.COLLECTION,
                ValetAssignment.status.in_([ValetAssignmentStatus.ASSIGNED, ValetAssignmentStatus.ACCEPTED, ValetAssignmentStatus.IN_PROGRESS]),
            )
        )
    ).scalar_one_or_none()
    if va is not None and va.valet_id != valet.valet_id:
        raise ForbiddenError("ASSIGNMENT_REQUIRED", "Only the assigned valet can collect this vehicle")
    if va is None:
        ensure_capacity(valet, get_settings().VALET_MAX_ACTIVE_ASSIGNMENTS)
        if valet.availability_status in (ValetAvailability.OFF_DUTY, ValetAvailability.ON_BREAK):
            raise ForbiddenError("VALET_UNAVAILABLE", "Valet must be on duty to claim work")
        va = ValetAssignment(
            session_id=session_id,
            valet_id=valet.valet_id,
            assignment_type=ValetAssignmentType.COLLECTION,
            status=ValetAssignmentStatus.IN_PROGRESS,
            assigned_at=now,
            accepted_at=now,
            started_at=now,
        )
        valet.active_assignment_count += 1
        valet.availability_status = ValetAvailability.BUSY_COLLECTION
        valet.gps_tracking_active = True
        db.add(va)
    else:
        va.status = ValetAssignmentStatus.IN_PROGRESS
        va.started_at = va.started_at or now

    inspection = VehicleInspection(
        session_id=session_id,
        valet_id=valet.valet_id,
        fuel_level_pct=fuel_level_pct,
        odometer_km=odometer_km,
        existing_damage_flag=existing_damage_flag,
        damage_notes=damage_notes,
        photo_urls=photo_urls,
        inspected_at=now,
    )
    db.add(inspection)

    # Intelligent Parking Allocation
    p_assign, space, fac, link = await allocate_parking_space(
        db, session_id=session_id, business_id=session.business_id, vehicle_size=veh.vehicle_size
    )
    session.session_status = SessionStatus.PARKING_ASSIGNED

    await record_domain_event(
        db,
        aggregate_type="valet_session",
        aggregate_id=session_id,
        event_type="vehicle.received",
        business_id=session.business_id,
        session_id=session_id,
        payload={"valet_id": valet.valet_id, "collection_timestamp": now.isoformat()},
        actor_type="VALET",
        actor_id=valet.valet_id,
        audit_action="VEHICLE_COLLECTED",
    )
    await record_domain_event(
        db,
        aggregate_type="valet_session",
        aggregate_id=session_id,
        event_type="vehicle.inspected",
        business_id=session.business_id,
        session_id=session_id,
        payload={"existing_damage_flag": existing_damage_flag, "photo_count": len(photo_urls), "fuel_level_pct": fuel_level_pct},
    )
    await record_domain_event(
        db,
        aggregate_type="valet_session",
        aggregate_id=session_id,
        event_type="vehicle.assigned",
        business_id=session.business_id,
        session_id=session_id,
        payload={
            "facility_id": fac.facility_id,
            "space_id": space.space_id,
            "allocation_method": p_assign.allocation_method,
            "distance_meters": link.distance_meters,
        },
    )

    parking_location = {
        "facility_id": fac.facility_id,
        "facility_name": fac.facility_name,
        "space_id": space.space_id,
        "zone": space.zone,
        "row": space.row_label,
        "slot_number": space.slot_number,
        "distance_meters": link.distance_meters,
    }
    await commit_with_realtime(db)
    await db.refresh(session)
    await _broadcast_session_update(session)
    return session, parking_location


async def confirm_parked(
    db: AsyncSession,
    *,
    session_id: str,
    valet: ValetStaff,
) -> tuple[ValetSession, dict]:
    session = await locked_session(db, session_id)
    if session.business_id != valet.business_id:
        raise ForbiddenError("ASSIGNMENT_REQUIRED", "This action requires a valet from the session's business")
    if session.session_status != SessionStatus.PARKING_ASSIGNED:
        raise ConflictError("INVALID_STATE", f"Cannot confirm parking in state {session.session_status.value}")
    await require_assignment(db, session_id, valet.valet_id, ValetAssignmentType.COLLECTION)
    await db.refresh(valet, with_for_update=True)

    p_assign = (
        await db.execute(
            select(ParkingAssignment).where(
                ParkingAssignment.session_id == session_id,
                ParkingAssignment.status == ParkingAssignmentStatus.RESERVED,
            )
        )
    ).scalar_one_or_none()
    if p_assign is None:
        raise ConflictError("NO_RESERVED_SPACE", "No reserved parking assignment found for session")

    space = (await db.execute(select(ParkingSpace).where(ParkingSpace.space_id == p_assign.space_id))).scalar_one()
    fac = (await db.execute(select(ParkingFacility).where(ParkingFacility.facility_id == p_assign.facility_id))).scalar_one()
    biz = (await db.execute(select(Business).where(Business.business_id == session.business_id))).scalar_one()

    now = datetime.now(timezone.utc)
    p_assign.status = ParkingAssignmentStatus.OCCUPIED
    p_assign.parking_confirmed_at = now
    space.occupancy_status = SpaceOccupancy.OCCUPIED

    session.parking_timestamp = now
    session.session_status = SessionStatus.PARKED

    # Complete collection assignment & turn off active-transit GPS if idle
    va = (
        await db.execute(
            select(ValetAssignment).where(
                ValetAssignment.session_id == session_id,
                ValetAssignment.assignment_type == ValetAssignmentType.COLLECTION,
                ValetAssignment.status.in_([ValetAssignmentStatus.ASSIGNED, ValetAssignmentStatus.ACCEPTED, ValetAssignmentStatus.IN_PROGRESS]),
            )
        )
    ).scalar_one_or_none()
    if va:
        va.status = ValetAssignmentStatus.COMPLETED
        va.completed_at = now
    valet.current_facility_id = fac.facility_id
    await _release_valet_if_idle(valet)

    await schedule_retrieval_reminder(db, session_id=session_id, business=biz)

    loc = {
        "facility_id": fac.facility_id,
        "facility_name": fac.facility_name,
        "space_id": space.space_id,
        "zone": space.zone,
        "row": space.row_label,
        "slot_number": space.slot_number,
    }
    await dispatch_customer_notification(
        db,
        session_id=session_id,
        template_name="PARKED_LOCATION",
        payload={"ticket_code": session.ticket_code, **loc},
    )
    await record_domain_event(
        db,
        aggregate_type="valet_session",
        aggregate_id=session_id,
        event_type="vehicle.parked",
        business_id=session.business_id,
        session_id=session_id,
        payload={"valet_id": valet.valet_id, **loc},
        actor_type="VALET",
        actor_id=valet.valet_id,
        audit_action="VEHICLE_PARKED",
    )

    await commit_with_realtime(db)
    await db.refresh(session)
    await _broadcast_session_update(session)
    return session, loc


async def request_retrieval(
    db: AsyncSession,
    *,
    session_id: str,
    triggered_by: str = "QR_WEB",
    actor_id: str = "customer",
    locked: ValetSession | None = None,
    reason: str | None = None,
) -> tuple[ValetSession, dict | None]:
    """
    Customer (anytime after PARKED) or Admin (offline fallback) requests retrieval.
    Unrestricted by timers; cancels all pending reminders atomically.
    """
    session = locked if locked is not None else await locked_session(db, session_id)
    if session.session_status != SessionStatus.PARKED:
        raise ConflictError(
            "RETRIEVAL_NOT_ALLOWED",
            f"Vehicle must be PARKED to request retrieval (current: {session.session_status.value})",
        )

    now = datetime.now(timezone.utc)
    cancelled_cnt = await cancel_pending_reminders(db, session_id=session_id, reason=triggered_by)
    session.retrieval_request_timestamp = now
    session.session_status = SessionStatus.RETRIEVAL_REQUESTED

    p_assign = (
        await db.execute(
            select(ParkingAssignment).where(
                ParkingAssignment.session_id == session_id,
                ParkingAssignment.status == ParkingAssignmentStatus.OCCUPIED,
            )
        )
    ).scalar_one_or_none()
    if p_assign is None:
        raise ConflictError("NO_OCCUPIED_SPACE", "Retrieval requires an occupied parking assignment")
    fac_id = p_assign.facility_id

    await record_domain_event(
        db,
        aggregate_type="valet_session",
        aggregate_id=session_id,
        event_type="retrieval.requested",
        business_id=session.business_id,
        session_id=session_id,
        payload={"triggered_by": triggered_by, "reminders_cancelled_count": cancelled_cnt, "reason": reason},
        actor_type="ADMIN" if "ADMIN" in triggered_by else "CUSTOMER",
        actor_id=actor_id,
        audit_action="RETRIEVAL_REQUESTED",
    )
    await dispatch_customer_notification(
        db,
        session_id=session_id,
        template_name="RETRIEVAL_RECEIVED",
        payload={"ticket_code": session.ticket_code},
    )

    valet_info = None
    dispatch_res = await assign_best_valet(
        db,
        session_id=session_id,
        business_id=session.business_id,
        assignment_type=ValetAssignmentType.RETRIEVAL,
        target_facility_id=fac_id,
    )
    if dispatch_res:
        va, valet, eta_sec = dispatch_res
        session.session_status = SessionStatus.RETRIEVAL_ASSIGNED
        session.estimated_retrieval_eta_sec = eta_sec
        valet_info = {"valet_id": valet.valet_id, "employee_name": valet.employee_name, "eta_sec": eta_sec}
        await record_domain_event(
            db,
            aggregate_type="valet_session",
            aggregate_id=session_id,
            event_type="valet.assigned",
            business_id=session.business_id,
            session_id=session_id,
            payload={
                "assignment_id": va.assignment_id,
                "valet_id": valet.valet_id,
                "assignment_type": "RETRIEVAL",
                "estimated_duration_sec": eta_sec,
            },
        )
        await dispatch_customer_notification(
            db,
            session_id=session_id,
            template_name="RETRIEVAL_VALET_ASSIGNED",
            payload={"ticket_code": session.ticket_code, "valet_name": valet.employee_name, "eta_minutes": max(1, round(eta_sec / 60))},
        )

    await commit_with_realtime(db)
    await db.refresh(session)
    await _broadcast_session_update(session)
    if valet_info:
        await broadcast_realtime(f"valet:{valet_info['valet_id']}", "assignment.new", {"session_id": session_id, "type": "RETRIEVAL"})
    return session, valet_info


async def advance_retrieval_progress(
    db: AsyncSession,
    *,
    session_id: str,
    valet: ValetStaff | None,
    stage: str,
    actor_id: str,
) -> tuple[ValetSession, str | None]:
    session = await locked_session(db, session_id)

    now = datetime.now(timezone.utc)
    assignment = await active_assignment(db, session_id, ValetAssignmentType.RETRIEVAL)
    if assignment is None:
        raise ConflictError("ASSIGNMENT_REQUIRED", "Assign a retrieval valet before advancing")
    if valet is not None and assignment.valet_id != valet.valet_id:
        raise ForbiddenError("ASSIGNMENT_REQUIRED", "Only the assigned retrieval valet can advance this task")
    issued_otp: str | None = None
    actor_valet_id = valet.valet_id if valet else "admin-desk"

    if stage == "RETRIEVING":
        if session.session_status not in (SessionStatus.RETRIEVAL_REQUESTED, SessionStatus.RETRIEVAL_ASSIGNED):
            raise ConflictError("INVALID_STATE", f"Cannot start retrieval from {session.session_status.value}")
        session.session_status = SessionStatus.RETRIEVING
        session.retrieval_start_timestamp = now
        assignment.status = ValetAssignmentStatus.IN_PROGRESS
        assignment.started_at = now
        if valet is not None:
            valet.gps_tracking_active = True
        await record_domain_event(
            db,
            aggregate_type="valet_session",
            aggregate_id=session_id,
            event_type="retrieval.started",
            business_id=session.business_id,
            session_id=session_id,
            payload={"valet_id": actor_valet_id},
        )
        await dispatch_customer_notification(db, session_id=session_id, template_name="VEHICLE_RETRIEVING", payload={"ticket_code": session.ticket_code})

    elif stage == "ON_THE_WAY":
        if session.session_status != SessionStatus.RETRIEVING:
            raise ConflictError("INVALID_STATE", "Session must be RETRIEVING before ON_THE_WAY")
        already_sent = await db.scalar(select(NotificationLog.notification_id).where(
            NotificationLog.session_id == session_id, NotificationLog.template_name == "VEHICLE_ON_THE_WAY"
        ).limit(1))
        if already_sent:
            raise ConflictError("STAGE_ALREADY_RECORDED", "Vehicle transit is already recorded")
        await dispatch_customer_notification(db, session_id=session_id, template_name="VEHICLE_ON_THE_WAY", payload={"ticket_code": session.ticket_code})

    elif stage == "READY_FOR_PICKUP":
        if session.session_status != SessionStatus.RETRIEVING:
            raise ConflictError("INVALID_STATE", f"Cannot mark READY_FOR_PICKUP from {session.session_status.value}")
        session.session_status = SessionStatus.READY_FOR_PICKUP
        session.vehicle_ready_timestamp = now
        issued_otp = issue_handover_otp(session)
        audit(db, "OTP_ISSUED", actor_type="STAFF", actor_id=actor_id, business_id=session.business_id, session_id=session_id)

        ret_req_ts = _ensure_tz(session.retrieval_request_timestamp)
        if ret_req_ts:
            session.total_retrieval_time_sec = int(max(0, round((now - ret_req_ts).total_seconds())))

        await record_domain_event(
            db,
            aggregate_type="valet_session",
            aggregate_id=session_id,
            event_type="vehicle.ready",
            business_id=session.business_id,
            session_id=session_id,
            payload={"valet_id": actor_valet_id, "actual_retrieval_sec": session.total_retrieval_time_sec},
        )
        await dispatch_customer_notification(
            db,
            session_id=session_id,
            template_name="HANDOVER_OTP",
            payload={"ticket_code": session.ticket_code},
        )
    else:
        raise BadRequestError("INVALID_STAGE", f"Unsupported retrieval stage {stage}")

    await commit_with_realtime(db)
    await db.refresh(session)
    await _broadcast_session_update(session, {"stage": stage})
    return session, issued_otp


async def complete_handover(
    db: AsyncSession,
    *,
    session_id: str,
    actor_type: str,
    actor_id: str,
    otp_input: str | None = None,
    valet_id: str | None = None,
    admin_pin: str | None = None,
    override_reason: str | None = None,
) -> ValetSession:
    session = await locked_session(db, session_id)
    if session.session_status == SessionStatus.COMPLETED:
        raise ConflictError("ALREADY_COMPLETED", "Handover has already been completed for this session")

    if admin_pin is not None:
        if actor_type != "ADMIN" or not override_reason or len(override_reason.strip()) < 5:
            raise ForbiddenError("OVERRIDE_REQUIRED", "A scoped administrator and documented reason are required")
        if session.session_status not in (
            SessionStatus.PARKED,
            SessionStatus.RETRIEVAL_REQUESTED,
            SessionStatus.RETRIEVAL_ASSIGNED,
            SessionStatus.RETRIEVING,
            SessionStatus.READY_FOR_PICKUP,
        ):
            raise ConflictError("INVALID_STATE", f"Cannot override handover in state {session.session_status.value}")
        biz = (await db.execute(select(Business).where(Business.business_id == session.business_id))).scalar_one()
        await enforce_admin_pin_budget(session.business_id)
        try:
            verify_admin_override_pin(biz, admin_pin)
        except (BadRequestError, ForbiddenError):
            audit(db, "ADMIN_OVERRIDE_DECLINED", actor_type="ADMIN", actor_id=actor_id,
                  business_id=session.business_id, session_id=session_id)
            await db.commit()
            raise
    else:
        if valet_id is None:
            raise ForbiddenError("ASSIGNMENT_REQUIRED", "Staff must complete physical handover")
        await require_assignment(db, session_id, valet_id, ValetAssignmentType.RETRIEVAL)
        if session.session_status != SessionStatus.READY_FOR_PICKUP:
            raise ConflictError("INVALID_STATE", "Vehicle must be READY_FOR_PICKUP before OTP handover")
        if not otp_input:
            raise BadRequestError("OTP_REQUIRED", "Customer OTP is required")
        try:
            verify_session_otp(session, otp_input)
        except (BadRequestError, ConflictError):
            audit(db, "OTP_VERIFICATION_FAILED", actor_type=actor_type, actor_id=actor_id,
                  business_id=session.business_id, session_id=session_id, attempts=session.otp_attempts)
            await db.commit()
            raise

    now = datetime.now(timezone.utc)
    # Release parking slot atomically
    p_assign = (
        await db.execute(
            select(ParkingAssignment).where(
                ParkingAssignment.session_id == session_id,
                ParkingAssignment.status.in_([ParkingAssignmentStatus.RESERVED, ParkingAssignmentStatus.OCCUPIED]),
            )
        )
    ).scalar_one_or_none()
    released_space_id = None
    if p_assign is None or p_assign.status != ParkingAssignmentStatus.OCCUPIED:
        raise ConflictError("NO_OCCUPIED_SPACE", "Handover requires an occupied parking assignment")
    if p_assign:
        p_assign.status = ParkingAssignmentStatus.RELEASED
        p_assign.released_at = now
        space = (await db.execute(select(ParkingSpace).where(ParkingSpace.space_id == p_assign.space_id))).scalar_one()
        space.occupancy_status = SpaceOccupancy.AVAILABLE
        released_space_id = space.space_id

    # Complete retrieval valet assignment & stop active-transit GPS
    va = (
        await db.execute(
            select(ValetAssignment).where(
                ValetAssignment.session_id == session_id,
                ValetAssignment.assignment_type == ValetAssignmentType.RETRIEVAL,
                ValetAssignment.status.in_([ValetAssignmentStatus.ASSIGNED, ValetAssignmentStatus.ACCEPTED, ValetAssignmentStatus.IN_PROGRESS]),
            )
        )
    ).scalar_one_or_none()
    if va:
        va.status = ValetAssignmentStatus.COMPLETED
        va.completed_at = now
        valet = (await db.execute(select(ValetStaff).where(ValetStaff.valet_id == va.valet_id))).scalar_one_or_none()
        await _release_valet_if_idle(valet)

    await cancel_pending_reminders(db, session_id=session_id, reason="HANDOVER_COMPLETED")

    session.otp_hash = None
    session.otp_expires_at = None
    session.handover_timestamp = now
    session.session_status = SessionStatus.COMPLETED
    park_ts = _ensure_tz(session.parking_timestamp)
    if park_ts:
        session.total_parking_duration_sec = int(max(0, round((now - park_ts).total_seconds())))
    ret_req_ts = _ensure_tz(session.retrieval_request_timestamp)
    if ret_req_ts and session.total_retrieval_time_sec is None:
        session.total_retrieval_time_sec = int(max(0, round((now - ret_req_ts).total_seconds())))

    # Record business-sponsored payment (if none exists yet)
    existing_pay = (await db.execute(select(Payment).where(Payment.session_id == session_id))).scalar_one_or_none()
    if existing_pay is None:
        db.add(
            Payment(
                session_id=session_id,
                amount=0.0,
                currency="INR",
                payment_method="WAIVED_BY_BUSINESS",
                payment_status="WAIVED",
            )
        )

    await record_domain_event(
        db,
        aggregate_type="valet_session",
        aggregate_id=session_id,
        event_type="vehicle.handed_over",
        business_id=session.business_id,
        session_id=session_id,
        payload={
            "space_id": released_space_id,
            "total_parking_duration_sec": session.total_parking_duration_sec,
            "override_used": admin_pin is not None,
            "override_reason": override_reason.replace(admin_pin, "[redacted]") if override_reason and admin_pin else None,
        },
        actor_type=actor_type,
        actor_id=actor_id,
        audit_action="ADMIN_OVERRIDE_HANDOVER" if admin_pin else "OTP_HANDOVER_COMPLETED",
    )
    await dispatch_customer_notification(
        db,
        session_id=session_id,
        template_name="REVIEW_REQUEST",
        payload={"ticket_code": session.ticket_code, "tip_enabled": True},
    )

    await commit_with_realtime(db)
    await db.refresh(session)
    await _broadcast_session_update(session)
    return session


async def override_parking_slot(
    db: AsyncSession,
    *,
    session_id: str,
    new_space_id: str,
    actor_id: str,
    reason: str,
) -> dict:
    session = await locked_session(db, session_id)
    if session.session_status not in (SessionStatus.PARKING_ASSIGNED, SessionStatus.PARKED):
        raise ConflictError("INVALID_STATE", "Slot override only permitted during PARKING_ASSIGNED or PARKED")

    old_assign = (
        await db.execute(
            select(ParkingAssignment).where(
                ParkingAssignment.session_id == session_id,
                ParkingAssignment.status.in_([ParkingAssignmentStatus.RESERVED, ParkingAssignmentStatus.OCCUPIED]),
            )
        )
    ).scalar_one()

    spaces = {space.space_id: space for space in (await db.scalars(
        select(ParkingSpace).where(ParkingSpace.space_id.in_([new_space_id, old_assign.space_id]))
        .order_by(ParkingSpace.space_id).with_for_update().execution_options(populate_existing=True)
    )).all()}
    new_space = spaces.get(new_space_id)
    if new_space is None or not new_space.is_active:
        raise NotFoundError("SPACE_NOT_FOUND", "Target parking space not found")
    facility = await db.get(ParkingFacility, new_space.facility_id)
    if not await facility_linked(db, facility.facility_id, session.business_id) or facility.facility_status.value != "ACTIVE":
        raise ForbiddenError("FACILITY_FORBIDDEN", "The venue cannot use this facility")
    vehicle = await db.get(Vehicle, session.vehicle_id)
    sizes = list(VehicleSize)
    if sizes.index(new_space.vehicle_size_compatibility) < sizes.index(vehicle.vehicle_size):
        raise ConflictError("INCOMPATIBLE_SPACE", "Target space does not fit the vehicle")
    if new_space.occupancy_status != SpaceOccupancy.AVAILABLE:
        raise ConflictError("SPACE_UNAVAILABLE", "Target space is already occupied or reserved")
    old_space = spaces[old_assign.space_id]
    old_space.occupancy_status = SpaceOccupancy.AVAILABLE
    old_assign.status = ParkingAssignmentStatus.CANCELLED
    old_assign.released_at = datetime.now(timezone.utc)
    await db.flush()

    new_status = (
        ParkingAssignmentStatus.OCCUPIED
        if session.session_status == SessionStatus.PARKED
        else ParkingAssignmentStatus.RESERVED
    )
    new_space.occupancy_status = (
        SpaceOccupancy.OCCUPIED if session.session_status == SessionStatus.PARKED else SpaceOccupancy.RESERVED
    )
    db.add(
        ParkingAssignment(
            session_id=session_id,
            facility_id=new_space.facility_id,
            space_id=new_space.space_id,
            allocation_method="MANUAL_OVERRIDE",
            status=new_status,
        )
    )
    await record_domain_event(
        db,
        aggregate_type="valet_session",
        aggregate_id=session_id,
        event_type="vehicle.assigned",
        business_id=session.business_id,
        session_id=session_id,
        payload={"old_space_id": old_space.space_id, "new_space_id": new_space.space_id, "reason": reason},
        actor_type="STAFF",
        actor_id=actor_id,
        audit_action="SLOT_OVERRIDDEN",
    )
    await commit_with_realtime(db)
    await db.refresh(session)
    await _broadcast_session_update(session)
    return {"facility_id": new_space.facility_id, "space_id": new_space.space_id, "zone": new_space.zone, "row": new_space.row_label, "slot_number": new_space.slot_number}


async def admin_update_session_details(
    db: AsyncSession,
    *,
    session_id: str,
    actor_id: str,
    registration_number: str | None = None,
    vehicle_model: str | None = None,
    vehicle_type: str | None = None,
    vehicle_size: VehicleSize | None = None,
    vehicle_color: str | None = None,
    customer_name: str | None = None,
    customer_phone: str | None = None,
) -> ValetSession:
    session = await locked_session(db, session_id)

    veh = (await db.execute(select(Vehicle).where(Vehicle.vehicle_id == session.vehicle_id))).scalar_one()
    cust = (await db.execute(select(Customer).where(Customer.customer_id == session.customer_id))).scalar_one()

    if session.session_status in (SessionStatus.COMPLETED, SessionStatus.CANCELLED):
        raise ConflictError("INVALID_STATE", "Terminal sessions cannot be edited")
    if cust.business_id != session.business_id:
        raise ConflictError("LEGACY_CONTACT_READ_ONLY", "Legacy shared customer records cannot be edited")
    changes: dict[str, object] = {}
    if registration_number is not None:
        veh.registration_number = registration_number.strip().upper()
        changes["registration_number"] = veh.registration_number
    if vehicle_model is not None:
        veh.vehicle_model = vehicle_model.strip()
        changes["vehicle_model"] = veh.vehicle_model
    if vehicle_type is not None:
        veh.vehicle_type = vehicle_type.strip().upper()
        changes["vehicle_type"] = veh.vehicle_type
    if vehicle_size is not None:
        veh.vehicle_size = vehicle_size
        changes["vehicle_size"] = vehicle_size.value
    if vehicle_color is not None:
        veh.vehicle_color = vehicle_color.strip() or None
        changes["vehicle_color"] = veh.vehicle_color
    if customer_name is not None:
        cust.customer_name = customer_name.strip() or None
        changes["customer_name"] = cust.customer_name
    if customer_phone is not None and customer_phone.strip():
        cust.phone_number = customer_phone.strip()
        changes["customer_phone"] = cust.phone_number

    await record_domain_event(
        db,
        aggregate_type="valet_session",
        aggregate_id=session_id,
        event_type="session.updated",
        business_id=session.business_id,
        session_id=session_id,
        payload={"changed_fields": list(changes)},
        actor_type="ADMIN",
        actor_id=actor_id,
        audit_action="SESSION_UPDATED_BY_ADMIN",
    )
    await commit_with_realtime(db)
    await db.refresh(session)
    await _broadcast_session_update(session)
    return session


async def cancel_valet_session(
    db: AsyncSession,
    *,
    session_id: str,
    actor_id: str,
    reason: str,
) -> ValetSession:
    session = await locked_session(db, session_id)
    if session.session_status not in (SessionStatus.REQUESTED, SessionStatus.COLLECTION_ASSIGNED):
        raise ConflictError("INVALID_STATE", "Cancellation is only available before the vehicle is collected")

    now = datetime.now(timezone.utc)

    # Release any reserved/occupied parking assignment
    p_assign = (
        await db.execute(
            select(ParkingAssignment).where(
                ParkingAssignment.session_id == session_id,
                ParkingAssignment.status.in_([ParkingAssignmentStatus.RESERVED, ParkingAssignmentStatus.OCCUPIED]),
            )
        )
    ).scalar_one_or_none()
    if p_assign:
        p_assign.status = ParkingAssignmentStatus.CANCELLED
        p_assign.released_at = now
        space = (await db.execute(select(ParkingSpace).where(ParkingSpace.space_id == p_assign.space_id))).scalar_one()
        space.occupancy_status = SpaceOccupancy.AVAILABLE

    # Cancel active valet assignments & release valets
    va_list = (
        await db.execute(
            select(ValetAssignment).where(
                ValetAssignment.session_id == session_id,
                ValetAssignment.status.in_([ValetAssignmentStatus.ASSIGNED, ValetAssignmentStatus.ACCEPTED, ValetAssignmentStatus.IN_PROGRESS]),
            )
        )
    ).scalars().all()
    for va in va_list:
        va.status = ValetAssignmentStatus.CANCELLED
        va.completed_at = now
        valet = (await db.execute(select(ValetStaff).where(ValetStaff.valet_id == va.valet_id))).scalar_one_or_none()
        await _release_valet_if_idle(valet)

    await cancel_pending_reminders(db, session_id=session_id, reason="ADMIN_CANCELLED")
    session.session_status = SessionStatus.CANCELLED
    session.customer_token = None
    session.otp_hash = None
    session.otp_expires_at = None

    await record_domain_event(
        db,
        aggregate_type="valet_session",
        aggregate_id=session_id,
        event_type="session.cancelled",
        business_id=session.business_id,
        session_id=session_id,
        payload={"reason": reason},
        actor_type="ADMIN",
        actor_id=actor_id,
        audit_action="SESSION_CANCELLED",
    )
    await commit_with_realtime(db)
    await db.refresh(session)
    await _broadcast_session_update(session)
    return session
