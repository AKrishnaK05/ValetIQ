"""Users, Valet Staff, Customers, and Vehicles ORM models."""

from __future__ import annotations

from datetime import date, datetime, timezone
import uuid
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum as SAEnum,
    Float,
    ForeignKey,
    Integer,
    Index,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.enums import UserRole, ValetAvailability, VehicleSize


def _uuid_str() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    user_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    business_id: Mapped[str | None] = mapped_column(ForeignKey("businesses.business_id", ondelete="SET NULL"), nullable=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    phone: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(SAEnum(UserRole), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    auth_revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    valet_profile: Mapped["ValetStaff | None"] = relationship(back_populates="user", uselist=False)


class ValetStaff(Base):
    __tablename__ = "valet_staff"

    valet_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), unique=True, nullable=False)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.business_id", ondelete="CASCADE"), nullable=False, index=True)
    employee_name: Mapped[str] = mapped_column(String(120), nullable=False)
    joining_date: Mapped[date] = mapped_column(Date, nullable=False, default=date.today)
    experience_level: Mapped[str] = mapped_column(String(16), nullable=False, default="MID")
    availability_status: Mapped[ValetAvailability] = mapped_column(
        SAEnum(ValetAvailability), nullable=False, default=ValetAvailability.OFF_DUTY, index=True
    )
    current_facility_id: Mapped[str | None] = mapped_column(ForeignKey("parking_facilities.facility_id", ondelete="SET NULL"), nullable=True)
    # Active-transit GPS coordinates (cleared when parked/completed)
    current_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    current_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    gps_tracking_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    active_assignment_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    avg_retrieval_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=300.0)
    avg_rating: Mapped[float] = mapped_column(Numeric(3, 2), nullable=False, default=5.00)

    user: Mapped["User"] = relationship(back_populates="valet_profile")


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (Index("uq_customer_business_phone", "business_id", "phone_number", unique=True),)

    customer_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    customer_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    business_id: Mapped[str | None] = mapped_column(ForeignKey("businesses.business_id"), index=True)
    phone_number: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    registration_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    customer_type: Mapped[str] = mapped_column(String(24), nullable=False, default="WALK_IN")
    customer_segment: Mapped[str] = mapped_column(String(32), nullable=False, default="STANDARD")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    vehicles: Mapped[list["Vehicle"]] = relationship(back_populates="customer", cascade="all, delete-orphan")


class Vehicle(Base):
    __tablename__ = "vehicles"
    __table_args__ = (UniqueConstraint("customer_id", "registration_number", name="uq_customer_vehicle_reg"),)

    vehicle_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.customer_id", ondelete="CASCADE"), nullable=False, index=True)
    registration_number: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    vehicle_model: Mapped[str] = mapped_column(String(100), nullable=False)
    vehicle_type: Mapped[str] = mapped_column(String(32), nullable=False, default="SEDAN")
    vehicle_size: Mapped[VehicleSize] = mapped_column(SAEnum(VehicleSize), nullable=False, default=VehicleSize.STANDARD)
    vehicle_color: Mapped[str | None] = mapped_column(String(32), nullable=True)
    fuel_type: Mapped[str] = mapped_column(String(24), nullable=False, default="PETROL")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    customer: Mapped["Customer"] = relationship(back_populates="vehicles")
