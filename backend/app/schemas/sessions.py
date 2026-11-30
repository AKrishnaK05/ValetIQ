"""Valet Session Lifecycle & Valet Operations Schemas."""

from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, Field

from app.models.enums import (
    SessionStatus,
    ValetAvailability,
    VehicleSize,
)


class SessionCreateRequest(BaseModel):
    business_id: str
    customer_phone: str | None = Field(default=None, max_length=24)
    customer_name: str | None = None
    registration_number: str = Field(min_length=4, max_length=32)
    vehicle_model: str = Field(min_length=2, max_length=100)
    vehicle_type: str = "SEDAN"
    vehicle_size: VehicleSize = VehicleSize.STANDARD
    vehicle_color: str | None = Field(default=None, max_length=32)
    fuel_type: str = "PETROL"
    channel: str = "ADMIN_DESK"


class AdminSessionUpdateRequest(BaseModel):
    registration_number: str | None = Field(default=None, min_length=4, max_length=32)
    vehicle_model: str | None = Field(default=None, min_length=2, max_length=100)
    vehicle_type: str | None = Field(default=None, min_length=2, max_length=32)
    vehicle_size: VehicleSize | None = None
    vehicle_color: str | None = Field(default=None, max_length=32)
    customer_name: str | None = Field(default=None, max_length=120)
    customer_phone: str | None = Field(default=None, max_length=24)


class AdminCancelSessionRequest(BaseModel):
    reason: str = Field(default="Cancelled by Admin", min_length=2, max_length=200)


class CollectVehicleRequest(BaseModel):
    fuel_level_pct: int | None = Field(default=None, ge=0, le=100)
    odometer_km: int | None = Field(default=None, ge=0)
    existing_damage_flag: bool = False
    damage_notes: str | None = None
    photo_urls: list[str] = Field(default_factory=list)
    # Optional update if valet corrects customer-entered vehicle info
    vehicle_model: str | None = None
    vehicle_size: VehicleSize | None = None


class ConfirmParkedRequest(BaseModel):
    notes: str | None = None


class RetrievalProgressRequest(BaseModel):
    stage: str = Field(pattern="^(RETRIEVING|ON_THE_WAY|READY_FOR_PICKUP)$")


class VerifyHandoverRequest(BaseModel):
    otp: str = Field(min_length=4, max_length=10)


class AdminRetrieveRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=200)


class AdminOverrideHandoverRequest(BaseModel):
    admin_pin: str = Field(min_length=4, max_length=12)
    override_reason: str = Field(min_length=5, max_length=300)


class OverrideSlotRequest(BaseModel):
    new_space_id: str
    reason: str = Field(min_length=3, max_length=200)


class ValetStatusUpdate(BaseModel):
    availability_status: ValetAvailability
    current_facility_id: str | None = None


class ValetLocationUpdate(BaseModel):
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)


class ValetAssignmentRespond(BaseModel):
    accept: bool
    rejection_reason: str | None = None


class SessionResponse(BaseModel):
    session_id: str
    ticket_code: str
    customer_id: str
    vehicle_id: str
    business_id: str
    session_status: SessionStatus
    request_timestamp: datetime
    collection_timestamp: datetime | None
    parking_timestamp: datetime | None
    retrieval_request_timestamp: datetime | None
    retrieval_start_timestamp: datetime | None
    vehicle_ready_timestamp: datetime | None
    handover_timestamp: datetime | None
    estimated_retrieval_eta_sec: int | None
    total_parking_duration_sec: int | None
    total_retrieval_time_sec: int | None
    parking_location: dict | None = None
    assigned_valet: dict | None = None
