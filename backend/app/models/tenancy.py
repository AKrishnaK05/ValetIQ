"""Tenancy, parking facility, shared link, and space ORM models."""

from __future__ import annotations

from datetime import datetime, timezone
import secrets
import uuid
from sqlalchemy import (
    Boolean,
    DateTime,
    Enum as SAEnum,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.enums import (
    BusinessType,
    FacilityStatus,
    SpaceOccupancy,
    VehicleSize,
)


def _uuid_str() -> str:
    return str(uuid.uuid4())


def _qr_token() -> str:
    return secrets.token_urlsafe(16)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Business(Base):
    __tablename__ = "businesses"

    business_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    business_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    business_name: Mapped[str] = mapped_column(String(160), nullable=False)
    business_type: Mapped[BusinessType] = mapped_column(SAEnum(BusinessType), nullable=False)
    address: Mapped[str] = mapped_column(Text, nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False, default=28.5355)
    longitude: Mapped[float] = mapped_column(Float, nullable=False, default=77.2100)
    operating_hours: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    pricing_configuration: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
        default=lambda: {
            "mode": "WAIVED_BY_BUSINESS",
            "flat_fee": 0,
            "currency": "INR",
            "require_payment_before_handover": False,
        },
    )
    reminder_config: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
        default=lambda: {"enabled": True, "default_delay_minutes": 90, "use_ml_prediction": False},
    )
    admin_override_pin_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    qr_token: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True, index=True, default=_qr_token)
    qr_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)

    facility_links: Mapped[list["BusinessFacilityLink"]] = relationship(back_populates="business", cascade="all, delete-orphan")


class ParkingFacility(Base):
    __tablename__ = "parking_facilities"

    facility_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    owner_business_id: Mapped[str | None] = mapped_column(
        ForeignKey("businesses.business_id", ondelete="SET NULL"), index=True
    )
    facility_name: Mapped[str] = mapped_column(String(160), nullable=False)
    address: Mapped[str] = mapped_column(Text, nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False, default=28.5355)
    longitude: Mapped[float] = mapped_column(Float, nullable=False, default=77.2100)
    total_capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    operating_hours: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    base_hourly_cost: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0.0)
    facility_status: Mapped[FacilityStatus] = mapped_column(SAEnum(FacilityStatus), nullable=False, default=FacilityStatus.ACTIVE)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)

    spaces: Mapped[list["ParkingSpace"]] = relationship(back_populates="facility", cascade="all, delete-orphan")
    business_links: Mapped[list["BusinessFacilityLink"]] = relationship(back_populates="facility", cascade="all, delete-orphan")


class BusinessFacilityLink(Base):
    """Many-to-many link allowing shared remote facilities across businesses."""

    __tablename__ = "business_facility_links"
    __table_args__ = (UniqueConstraint("business_id", "facility_id", name="uq_business_facility"),)

    link_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.business_id", ondelete="CASCADE"), nullable=False, index=True)
    facility_id: Mapped[str] = mapped_column(ForeignKey("parking_facilities.facility_id", ondelete="CASCADE"), nullable=False, index=True)
    distance_meters: Mapped[int] = mapped_column(Integer, nullable=False)
    walking_time_sec: Mapped[int] = mapped_column(Integer, nullable=False)
    driving_time_sec: Mapped[int] = mapped_column(Integer, nullable=False)
    priority_rank: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    business: Mapped["Business"] = relationship(back_populates="facility_links")
    facility: Mapped["ParkingFacility"] = relationship(back_populates="business_links")


class ParkingSpace(Base):
    __tablename__ = "parking_spaces"
    __table_args__ = (
        UniqueConstraint("facility_id", "zone", "row_label", "slot_number", name="uq_facility_zone_row_slot"),
        Index("idx_spaces_fac_status", "facility_id", "occupancy_status"),
    )

    space_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    facility_id: Mapped[str] = mapped_column(ForeignKey("parking_facilities.facility_id", ondelete="CASCADE"), nullable=False)
    zone: Mapped[str] = mapped_column(String(32), nullable=False)
    row_label: Mapped[str] = mapped_column(String(32), nullable=False)
    slot_number: Mapped[str] = mapped_column(String(32), nullable=False)
    vehicle_size_compatibility: Mapped[VehicleSize] = mapped_column(SAEnum(VehicleSize), nullable=False, default=VehicleSize.STANDARD)
    occupancy_status: Mapped[SpaceOccupancy] = mapped_column(SAEnum(SpaceOccupancy), nullable=False, default=SpaceOccupancy.AVAILABLE)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    facility: Mapped["ParkingFacility"] = relationship(back_populates="spaces")
