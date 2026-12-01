"""Operational session, inspection, assignment, reminder, payment, review, tip, and event ORM models."""

from __future__ import annotations

from datetime import datetime, timezone
import secrets
import uuid
from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Enum as SAEnum,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    SmallInteger,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.models.enums import (
    ParkingAssignmentStatus,
    SentimentLabel,
    SessionStatus,
    ValetAssignmentStatus,
    ValetAssignmentType,
)


def _uuid_str() -> str:
    return str(uuid.uuid4())


def _customer_token() -> str:
    return secrets.token_urlsafe(24)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ValetSession(Base):
    __tablename__ = "valet_sessions"
    __table_args__ = (
        Index("idx_sessions_biz_status", "business_id", "session_status"),
        Index("idx_sessions_cust_req", "customer_id", "request_timestamp"),
        Index("uq_session_request_key", "business_id", "request_key", unique=True),
    )

    session_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    ticket_code: Mapped[str] = mapped_column(String(24), unique=True, nullable=False, index=True)
    # Compatibility column name. Only the SHA-256 digest is persisted.
    customer_token: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True, index=True)
    request_key: Mapped[str | None] = mapped_column(String(64))
    request_fingerprint: Mapped[str | None] = mapped_column(String(64))
    request_channel: Mapped[str] = mapped_column(String(24), nullable=False, default="QR_WEB")
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.customer_id"), nullable=False)
    vehicle_id: Mapped[str] = mapped_column(ForeignKey("vehicles.vehicle_id"), nullable=False)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.business_id"), nullable=False)

    session_status: Mapped[SessionStatus] = mapped_column(
        SAEnum(SessionStatus), nullable=False, default=SessionStatus.REQUESTED
    )
    request_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    collection_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    parking_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retrieval_request_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retrieval_start_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    vehicle_ready_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    handover_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    total_parking_duration_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_retrieval_time_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    estimated_retrieval_eta_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)

    otp_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    otp_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    otp_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class VehicleInspection(Base):
    __tablename__ = "vehicle_inspections"

    inspection_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    session_id: Mapped[str] = mapped_column(ForeignKey("valet_sessions.session_id", ondelete="CASCADE"), unique=True, nullable=False)
    valet_id: Mapped[str] = mapped_column(ForeignKey("valet_staff.valet_id"), nullable=False)
    fuel_level_pct: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    odometer_km: Mapped[int | None] = mapped_column(Integer, nullable=True)
    existing_damage_flag: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    damage_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    photo_urls: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    inspected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class ParkingAssignment(Base):
    __tablename__ = "parking_assignments"
    __table_args__ = (
        Index(
            "uq_active_space_assignment",
            "space_id",
            unique=True,
            sqlite_where=text("status IN ('RESERVED', 'OCCUPIED')"),
            postgresql_where=text("status IN ('RESERVED', 'OCCUPIED')"),
        ),
        Index(
            "uq_active_session_assignment",
            "session_id",
            unique=True,
            sqlite_where=text("status IN ('RESERVED', 'OCCUPIED')"),
            postgresql_where=text("status IN ('RESERVED', 'OCCUPIED')"),
        ),
    )

    assignment_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    session_id: Mapped[str] = mapped_column(ForeignKey("valet_sessions.session_id", ondelete="CASCADE"), nullable=False)
    facility_id: Mapped[str] = mapped_column(ForeignKey("parking_facilities.facility_id"), nullable=False)
    space_id: Mapped[str] = mapped_column(ForeignKey("parking_spaces.space_id"), nullable=False)
    allocation_method: Mapped[str] = mapped_column(String(32), nullable=False, default="GREEDY")
    allocation_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[ParkingAssignmentStatus] = mapped_column(
        SAEnum(ParkingAssignmentStatus), nullable=False, default=ParkingAssignmentStatus.RESERVED
    )
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    parking_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ValetAssignment(Base):
    __tablename__ = "valet_assignments"
    __table_args__ = (
        Index("idx_va_valet_status", "valet_id", "status"),
        Index(
            "uq_active_valet_assignment", "session_id", "assignment_type", unique=True,
            postgresql_where=text("status IN ('ASSIGNED', 'ACCEPTED', 'IN_PROGRESS')"),
            sqlite_where=text("status IN ('ASSIGNED', 'ACCEPTED', 'IN_PROGRESS')"),
        ),
    )

    assignment_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    session_id: Mapped[str] = mapped_column(ForeignKey("valet_sessions.session_id", ondelete="CASCADE"), nullable=False, index=True)
    valet_id: Mapped[str] = mapped_column(ForeignKey("valet_staff.valet_id"), nullable=False)
    assignment_type: Mapped[ValetAssignmentType] = mapped_column(SAEnum(ValetAssignmentType), nullable=False)
    assignment_method: Mapped[str] = mapped_column(String(32), nullable=False, default="NEAREST")
    status: Mapped[ValetAssignmentStatus] = mapped_column(
        SAEnum(ValetAssignmentStatus), nullable=False, default=ValetAssignmentStatus.ASSIGNED
    )
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    estimated_duration_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class RetrievalReminder(Base):
    __tablename__ = "retrieval_reminders"

    reminder_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    session_id: Mapped[str] = mapped_column(ForeignKey("valet_sessions.session_id", ondelete="CASCADE"), nullable=False, index=True)
    scheduled_for: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="SCHEDULED")
    trigger_source: Mapped[str] = mapped_column(String(24), nullable=False, default="FIXED_TIMER")
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)


class Payment(Base):
    __tablename__ = "payments"

    payment_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    session_id: Mapped[str] = mapped_column(ForeignKey("valet_sessions.session_id", ondelete="CASCADE"), unique=True, nullable=False)
    amount: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0.0)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="INR")
    payment_method: Mapped[str] = mapped_column(String(24), nullable=False, default="WAIVED_BY_BUSINESS")
    payment_status: Mapped[str] = mapped_column(String(24), nullable=False, default="WAIVED")
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Review(Base):
    __tablename__ = "reviews"

    review_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    session_id: Mapped[str] = mapped_column(ForeignKey("valet_sessions.session_id", ondelete="CASCADE"), unique=True, nullable=False)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.customer_id"), nullable=False)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.business_id"), nullable=False, index=True)
    overall_rating: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    waiting_time_rating: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    staff_behavior_rating: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    vehicle_handling_rating: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    communication_rating: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    written_feedback: Mapped[str | None] = mapped_column(Text, nullable=True)
    sentiment_label: Mapped[SentimentLabel | None] = mapped_column(SAEnum(SentimentLabel), nullable=True)
    review_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class ValetTip(Base):
    __tablename__ = "valet_tips"

    tip_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    session_id: Mapped[str] = mapped_column(ForeignKey("valet_sessions.session_id", ondelete="CASCADE"), unique=True, nullable=False)
    valet_id: Mapped[str] = mapped_column(ForeignKey("valet_staff.valet_id"), nullable=False, index=True)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.customer_id"), nullable=False)
    amount: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="INR")
    payment_method: Mapped[str] = mapped_column(String(24), nullable=False, default="UPI")
    payment_status: Mapped[str] = mapped_column(String(24), nullable=False, default="PAID")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class NotificationLog(Base):
    __tablename__ = "notification_logs"

    notification_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    session_id: Mapped[str | None] = mapped_column(ForeignKey("valet_sessions.session_id", ondelete="SET NULL"), nullable=True, index=True)
    channel: Mapped[str] = mapped_column(String(24), nullable=False)
    template_name: Mapped[str] = mapped_column(String(64), nullable=False)
    external_message_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    delivery_status: Mapped[str] = mapped_column(String(24), nullable=False, default="SENT")
    payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    audit_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    actor_type: Mapped[str] = mapped_column(String(24), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(64), nullable=False)
    business_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    session_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    details: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class OutboxEvent(Base):
    __tablename__ = "outbox_events"
    __table_args__ = (
        Index("idx_outbox_unpub", "created_at", sqlite_where=text("published_at IS NULL"), postgresql_where=text("published_at IS NULL")),
        Index("ix_outbox_aggregate_pending", "aggregate_id", "created_at", "event_id",
              sqlite_where=text("published_at IS NULL AND failed_at IS NULL"),
              postgresql_where=text("published_at IS NULL AND failed_at IS NULL")),
    )

    event_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    aggregate_type: Mapped[str] = mapped_column(String(48), nullable=False)
    aggregate_id: Mapped[str] = mapped_column(String(36), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    claim_token: Mapped[str | None] = mapped_column(String(36))
    claim_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivery_error: Mapped[str | None] = mapped_column(String(64))
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    kafka_topic: Mapped[str | None] = mapped_column(String(249))
    kafka_partition: Mapped[int | None] = mapped_column(Integer)
    kafka_offset: Mapped[int | None] = mapped_column(BigInteger)
