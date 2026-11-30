"""Customer QR Web Application REST Endpoints (Account-free, Token-authenticated)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.customer_access import customer_ticket, locked_ticket
from app.core.exceptions import ConflictError, NotFoundError
from app.core.rate_limit import rate_limit
from app.database.session import get_db
from app.models.enums import (
    ParkingAssignmentStatus,
    SentimentLabel,
    SessionStatus,
    ValetAssignmentStatus,
    ValetAssignmentType,
    VehicleSize,
)
from app.models.operations import (
    NotificationLog,
    ParkingAssignment,
    Review,
    ValetAssignment,
    ValetSession,
)
from app.models.tenancy import Business, ParkingFacility, ParkingSpace
from app.models.users import Customer, ValetStaff, Vehicle
from app.schemas.customer import (
    CustomerReviewRequest,
    CustomerValetRequest,
)
from app.services.event_bus import record_domain_event
from app.services.lifecycle import create_valet_request, request_retrieval
from app.services.otp_service import present_handover_otp

router = APIRouter(prefix="/customer", tags=["Customer QR Web"])


def _infer_vehicle_size(vehicle_type: str, explicit_size: VehicleSize | None) -> VehicleSize:
    if explicit_size is not None:
        return explicit_size
    vt = vehicle_type.strip().upper()
    if vt in {"MOTORCYCLE", "BIKE", "SCOOTER", "HATCHBACK", "COMPACT"}:
        return VehicleSize.COMPACT
    if vt in {"SUV", "MUV", "VAN", "TRUCK", "LUXURY", "LARGE"}:
        return VehicleSize.LARGE
    return VehicleSize.STANDARD


async def _resolve_active_business_by_identifier(db: AsyncSession, identifier: str) -> Business:
    ident = identifier.strip()
    biz = (
        await db.execute(
            select(Business).where(
                or_(Business.qr_token == ident, Business.business_code == ident.upper())
            )
        )
    ).scalar_one_or_none()
    if biz is None or not biz.is_active or not biz.qr_active:
        raise NotFoundError(
            "QR_INVALID_OR_INACTIVE",
            "This valet QR code is invalid, inactive, or has expired.",
        )
    return biz


async def _serialize_customer_ticket(db: AsyncSession, session: ValetSession) -> dict:
    settings = get_settings()
    biz = (
        await db.execute(select(Business).where(Business.business_id == session.business_id))
    ).scalar_one_or_none()
    veh = (
        await db.execute(select(Vehicle).where(Vehicle.vehicle_id == session.vehicle_id))
    ).scalar_one_or_none()
    cust = (
        await db.execute(select(Customer).where(Customer.customer_id == session.customer_id))
    ).scalar_one_or_none()

    p_assign = (
        await db.execute(
            select(ParkingAssignment, ParkingSpace, ParkingFacility)
            .join(ParkingSpace, ParkingAssignment.space_id == ParkingSpace.space_id)
            .join(ParkingFacility, ParkingAssignment.facility_id == ParkingFacility.facility_id)
            .where(
                ParkingAssignment.session_id == session.session_id,
                ParkingAssignment.status.in_(
                    [ParkingAssignmentStatus.RESERVED, ParkingAssignmentStatus.OCCUPIED]
                ),
            )
        )
    ).first()
    parking_location = None
    if p_assign:
        pa, sp, fac = p_assign
        parking_location = {
            "facility_name": fac.facility_name,
            "facility_address": fac.address,
            "zone": sp.zone,
            "row": sp.row_label,
            "slot_number": sp.slot_number,
            "assignment_status": pa.status.value,
        }

    # Latest active or completed valet assignment for display
    target_type = (
        ValetAssignmentType.RETRIEVAL
        if session.session_status
        in {
            SessionStatus.RETRIEVAL_REQUESTED,
            SessionStatus.RETRIEVAL_ASSIGNED,
            SessionStatus.RETRIEVING,
            SessionStatus.READY_FOR_PICKUP,
            SessionStatus.COMPLETED,
        }
        else ValetAssignmentType.COLLECTION
    )
    va_row = (
        await db.execute(
            select(ValetAssignment, ValetStaff)
            .join(ValetStaff, ValetAssignment.valet_id == ValetStaff.valet_id)
            .where(
                ValetAssignment.session_id == session.session_id,
                ValetAssignment.assignment_type == target_type,
                ValetAssignment.status != ValetAssignmentStatus.REJECTED,
            )
            .order_by(ValetAssignment.assigned_at.desc())
        )
    ).first()
    assigned_valet = None
    if va_row:
        va, valet = va_row
        assigned_valet = {
            "employee_name": valet.employee_name,
            "assignment_type": va.assignment_type.value,
            "assignment_status": va.status.value,
            "estimated_duration_sec": va.estimated_duration_sec,
        }

    # Check if ON_THE_WAY notification has been dispatched while RETRIEVING
    on_the_way = False
    review = (
        await db.execute(select(Review).where(Review.session_id == session.session_id))
    ).scalar_one_or_none()

    return {
        "ticket_code": session.ticket_code,
        "session_status": session.session_status.value,
        "retrieval_on_the_way": on_the_way,
        "request_channel": session.request_channel,
        "business": {
            "business_name": biz.business_name if biz else "ValetIQ Partner",
            "business_type": biz.business_type.value if biz else "COMMERCIAL",
            "address": biz.address if biz else "",
        },
        "vehicle": {
            "registration_number": veh.registration_number if veh else "",
            "vehicle_model": veh.vehicle_model if veh else "",
            "vehicle_type": veh.vehicle_type if veh else "SEDAN",
            "vehicle_color": veh.vehicle_color if veh else None,
            "vehicle_size": veh.vehicle_size.value if veh else "STANDARD",
        },
        "customer_name": cust.customer_name if cust and cust.business_id == session.business_id else None,
        "parking_location": parking_location,
        "assigned_valet": assigned_valet,
        "estimated_retrieval_eta_sec": session.estimated_retrieval_eta_sec,
        "timestamps": {
            "request_timestamp": session.request_timestamp,
            "collection_timestamp": session.collection_timestamp,
            "parking_timestamp": session.parking_timestamp,
            "retrieval_request_timestamp": session.retrieval_request_timestamp,
            "retrieval_start_timestamp": session.retrieval_start_timestamp,
            "vehicle_ready_timestamp": session.vehicle_ready_timestamp,
            "handover_timestamp": session.handover_timestamp,
        },
        "handover_verification": {
            "otp_required": session.session_status == SessionStatus.READY_FOR_PICKUP,
            "otp_expires_at": session.otp_expires_at,
            "otp_attempts_remaining": max(0, settings.OTP_MAX_ATTEMPTS - session.otp_attempts),
            "otp_locked": session.otp_attempts >= settings.OTP_MAX_ATTEMPTS,
        },
        "review_submitted": review is not None,
    }


@router.get("/business/{identifier}")
async def identify_business_by_qr(
    identifier: str,
    db: AsyncSession = Depends(get_db),
):
    """Identify an active business from its QR URL token or business code."""
    biz = await _resolve_active_business_by_identifier(db, identifier)
    return {
        "business_id": biz.business_id,
        "business_code": biz.business_code,
        "business_name": biz.business_name,
        "business_type": biz.business_type.value,
        "address": biz.address,
        "operating_hours": biz.operating_hours,
        "pricing_configuration": biz.pricing_configuration,
        "qr_active": biz.qr_active,
    }


@router.post(
    "/requests",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("customer_request", max_requests=25, window_sec=60))],
)
async def create_customer_valet_request(
    payload: CustomerValetRequest,
    idempotency_key: str | None = Header(default=None, min_length=22, max_length=128),
    db: AsyncSession = Depends(get_db),
):
    """Create a new QR-web valet parking request and return a secure customer session token."""
    biz = await _resolve_active_business_by_identifier(db, payload.business_identifier)
    inferred_size = _infer_vehicle_size(payload.vehicle_type, payload.vehicle_size)

    session, _, raw_token = await create_valet_request(
        db,
        business_id=biz.business_id,
        customer_phone=payload.customer_phone,
        customer_name=payload.customer_name,
        registration_number=payload.registration_number,
        vehicle_model=payload.vehicle_model,
        vehicle_type=payload.vehicle_type.strip().upper(),
        vehicle_size=inferred_size,
        fuel_type=payload.fuel_type.strip().upper(),
        vehicle_color=payload.vehicle_color,
        channel="QR_WEB",
        idempotency_key=idempotency_key,
    )
    return {**await _serialize_customer_ticket(db, session), "customer_token": raw_token}


@router.get("/ticket")
@router.get("/ticket/status")
async def get_customer_ticket(
    session: ValetSession = Depends(customer_ticket),
    db: AsyncSession = Depends(get_db),
):
    return await _serialize_customer_ticket(db, session)


@router.post(
    "/ticket/retrieve",
    dependencies=[Depends(rate_limit("customer_retrieve", max_requests=20, window_sec=60))],
)
async def request_customer_retrieval(
    ticket: ValetSession = Depends(customer_ticket),
    db: AsyncSession = Depends(get_db),
):
    session = await locked_ticket(db, ticket)
    updated, _ = await request_retrieval(db, session_id=session.session_id, triggered_by="QR_WEB",
                                         actor_id=session.customer_id, locked=session)
    return await _serialize_customer_ticket(db, updated)


@router.get("/ticket/handover-code", dependencies=[Depends(rate_limit("otp_presentation", max_requests=30))])
async def get_handover_code(session: ValetSession = Depends(customer_ticket)):
    return {"otp": present_handover_otp(session), "expires_at": session.otp_expires_at}


@router.get("/ticket/notifications")
async def ticket_notifications(ticket: ValetSession = Depends(customer_ticket), db: AsyncSession = Depends(get_db)):
    entries = (await db.scalars(select(NotificationLog).where(NotificationLog.session_id == ticket.session_id)
                                .order_by(NotificationLog.sent_at.desc()).limit(25))).all()
    return [{"notification_id": item.notification_id, "template": item.template_name, "sent_at": item.sent_at}
            for item in entries]


@router.post("/tickets/{token}/verify-otp", include_in_schema=False)
async def retired_customer_completion():
    raise HTTPException(403, detail={"code": "STAFF_HANDOVER_REQUIRED", "message": "Present the code to the assigned valet"})


@router.post("/ticket/review", status_code=status.HTTP_201_CREATED)
async def submit_customer_review(
    payload: CustomerReviewRequest,
    ticket: ValetSession = Depends(customer_ticket),
    db: AsyncSession = Depends(get_db),
):
    """Submit post-handover customer review and ratings."""
    session = await locked_ticket(db, ticket)
    if session.session_status != SessionStatus.COMPLETED:
        raise ConflictError(
            "SESSION_NOT_COMPLETED",
            "Reviews can only be submitted after completed handover.",
        )

    existing = (
        await db.execute(select(Review).where(Review.session_id == session.session_id))
    ).scalar_one_or_none()
    if existing is not None:
        raise ConflictError(
            "DUPLICATE_REVIEW",
            "A review has already been submitted for this session.",
        )

    sentiment = (
        SentimentLabel.POSITIVE
        if payload.overall_rating >= 4
        else (SentimentLabel.NEUTRAL if payload.overall_rating == 3 else SentimentLabel.NEGATIVE)
    )
    rev = Review(
        session_id=session.session_id,
        customer_id=session.customer_id,
        business_id=session.business_id,
        overall_rating=payload.overall_rating,
        waiting_time_rating=payload.waiting_time_rating,
        staff_behavior_rating=payload.staff_behavior_rating,
        vehicle_handling_rating=payload.vehicle_handling_rating,
        communication_rating=payload.communication_rating,
        written_feedback=payload.written_feedback,
        sentiment_label=sentiment,
    )
    db.add(rev)
    await db.flush()

    await record_domain_event(
        db,
        aggregate_type="valet_session",
        aggregate_id=session.session_id,
        event_type="review.submitted",
        business_id=session.business_id,
        session_id=session.session_id,
        payload={
            "review_id": rev.review_id,
            "overall_rating": rev.overall_rating,
            "waiting_time_rating": rev.waiting_time_rating,
            "sentiment_label": sentiment.value,
            "channel": "QR_WEB",
        },
        actor_type="CUSTOMER",
        actor_id=session.customer_id,
        audit_action="REVIEW_SUBMITTED",
    )
    await db.commit()
    return {
        "review_id": rev.review_id,
        "ticket_code": session.ticket_code,
        "sentiment_label": sentiment.value,
    }
