"""Customer Reviews (1 per session), Optional Online Valet Tips, and Payment endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.customer_access import customer_ticket, locked_ticket
from app.core.dependencies import require_roles
from app.core.resources import ADMIN_ROLES, locked_session
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.database.session import get_db
from app.models.enums import SentimentLabel, SessionStatus, ValetAssignmentType
from app.models.operations import Payment, Review, ValetAssignment, ValetSession, ValetTip
from app.models.users import User
from app.schemas.feedback import PaymentUpdateRequest, ReviewCreateRequest, TipCreateRequest
from app.services.event_bus import record_domain_event

router = APIRouter(prefix="/sessions", tags=["Reviews, Tips & Payments"])


@router.post("/{session_id}/review", status_code=status.HTTP_201_CREATED)
async def submit_review(
    session_id: str,
    payload: ReviewCreateRequest,
    ticket: ValetSession = Depends(customer_ticket),
    db: AsyncSession = Depends(get_db),
):
    if ticket.session_id != session_id:
        raise ForbiddenError("TICKET_SCOPE", "Ticket cannot access another session")
    session = await locked_ticket(db, ticket)
    if session.session_status != SessionStatus.COMPLETED:
        raise ConflictError("SESSION_NOT_COMPLETED", "Reviews can only be submitted after completed handover")

    existing = (await db.execute(select(Review).where(Review.session_id == session_id))).scalar_one_or_none()
    if existing is not None:
        raise ConflictError("DUPLICATE_REVIEW", "A review has already been submitted for this session")

    sentiment = (
        SentimentLabel.POSITIVE
        if payload.overall_rating >= 4
        else (SentimentLabel.NEUTRAL if payload.overall_rating == 3 else SentimentLabel.NEGATIVE)
    )
    rev = Review(
        session_id=session_id,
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
        aggregate_id=session_id,
        event_type="review.submitted",
        business_id=session.business_id,
        session_id=session_id,
        payload={
            "review_id": rev.review_id,
            "overall_rating": rev.overall_rating,
            "waiting_time_rating": rev.waiting_time_rating,
            "sentiment_label": sentiment.value,
        },
        actor_type="CUSTOMER",
        actor_id=session.customer_id,
        audit_action="REVIEW_SUBMITTED",
    )
    await db.commit()
    return {"review_id": rev.review_id, "session_id": session_id, "sentiment_label": sentiment.value}


@router.post("/{session_id}/tip", status_code=status.HTTP_201_CREATED)
async def submit_valet_tip(
    session_id: str,
    payload: TipCreateRequest,
    ticket: ValetSession = Depends(customer_ticket),
    db: AsyncSession = Depends(get_db),
):
    """Allow customers to leave an optional online tip for the valet after handover."""
    if ticket.session_id != session_id:
        raise ForbiddenError("TICKET_SCOPE", "Ticket cannot access another session")
    session = await locked_ticket(db, ticket)
    if session.session_status != SessionStatus.COMPLETED:
        raise ConflictError("SESSION_NOT_COMPLETED", "Tips can only be submitted after completed handover")

    existing = (await db.execute(select(ValetTip).where(ValetTip.session_id == session_id))).scalar_one_or_none()
    if existing is not None:
        raise ConflictError("DUPLICATE_TIP", "A tip has already been submitted for this session")

    target_valet_id = payload.valet_id
    if not target_valet_id:
        va = (
            await db.execute(
                select(ValetAssignment)
                .where(ValetAssignment.session_id == session_id, ValetAssignment.status == "COMPLETED")
                .order_by(ValetAssignment.assignment_type.desc(), ValetAssignment.assigned_at.desc())
            )
        ).scalars().first()
        if va is None:
            raise NotFoundError("VALET_NOT_FOUND", "No valet assignment found to credit tip")
        target_valet_id = va.valet_id

    if not await db.scalar(select(ValetAssignment.assignment_id).where(
        ValetAssignment.session_id == session_id,
        ValetAssignment.valet_id == target_valet_id,
        ValetAssignment.status == "COMPLETED",
    ).limit(1)):
        raise ForbiddenError("TIP_SCOPE", "Tip recipient must have completed work for this session")

    tip = ValetTip(
        session_id=session_id,
        valet_id=target_valet_id,
        customer_id=session.customer_id,
        amount=payload.amount,
        payment_method=payload.payment_method,
        payment_status="PAID",
    )
    db.add(tip)
    await db.flush()

    await record_domain_event(
        db,
        aggregate_type="valet_session",
        aggregate_id=session_id,
        event_type="tip.submitted",
        business_id=session.business_id,
        session_id=session_id,
        payload={"tip_id": tip.tip_id, "valet_id": target_valet_id, "amount": payload.amount, "method": payload.payment_method},
        actor_type="CUSTOMER",
        actor_id=session.customer_id,
        audit_action="VALET_TIP_SUBMITTED",
    )
    await db.commit()
    return {"tip_id": tip.tip_id, "valet_id": target_valet_id, "amount": float(tip.amount), "payment_status": tip.payment_status}


@router.post("/{session_id}/payment")
async def update_payment(
    session_id: str,
    payload: PaymentUpdateRequest,
    user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    session = await locked_session(db, session_id, user=user)

    pay = (await db.execute(select(Payment).where(Payment.session_id == session_id))).scalar_one_or_none()
    if pay is None:
        pay = Payment(
            session_id=session_id,
            amount=payload.amount,
            payment_method=payload.payment_method,
            payment_status=payload.payment_status,
            paid_at=datetime.now(timezone.utc) if payload.payment_status == "PAID" else None,
        )
        db.add(pay)
    else:
        pay.amount = payload.amount
        pay.payment_method = payload.payment_method
        pay.payment_status = payload.payment_status
        pay.paid_at = datetime.now(timezone.utc) if payload.payment_status == "PAID" else pay.paid_at

    await db.commit()
    return {"payment_id": pay.payment_id, "session_id": session_id, "payment_status": pay.payment_status, "amount": float(pay.amount)}
