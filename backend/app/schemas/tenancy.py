"""Business, Facility, Shared Link, and Space Schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.models.enums import BusinessType, FacilityStatus, VehicleSize


class BusinessCreate(BaseModel):
    business_code: str = Field(min_length=3, max_length=32)
    business_name: str = Field(min_length=2, max_length=160)
    business_type: BusinessType
    address: str
    latitude: float = 28.5355
    longitude: float = 77.2100
    operating_hours: dict = Field(default_factory=dict)
    pricing_configuration: dict = Field(
        default_factory=lambda: {
            "mode": "WAIVED_BY_BUSINESS",
            "flat_fee": 0,
            "currency": "INR",
            "require_payment_before_handover": False,
        }
    )
    reminder_config: dict = Field(
        default_factory=lambda: {"enabled": True, "default_delay_minutes": 90, "use_ml_prediction": False}
    )
    admin_override_pin: str | None = Field(default=None, min_length=4, max_length=12)


class BusinessConfigUpdate(BaseModel):
    pricing_configuration: dict | None = None
    reminder_config: dict | None = None
    operating_hours: dict | None = None


class AdminPinUpdate(BaseModel):
    new_pin: str = Field(min_length=4, max_length=12)
    current_pin: str | None = Field(default=None, min_length=4, max_length=12)
    reason: str = Field(min_length=5, max_length=200)


class FacilityCreate(BaseModel):
    facility_name: str = Field(min_length=2, max_length=160)
    address: str
    latitude: float = 28.5355
    longitude: float = 77.2100
    total_capacity: int = Field(gt=0)
    base_hourly_cost: float = Field(ge=0.0, default=40.0)
    operating_hours: dict = Field(default_factory=dict)


class BusinessFacilityLinkCreate(BaseModel):
    business_id: str
    facility_id: str
    distance_meters: int = Field(ge=0)
    walking_time_sec: int = Field(ge=0)
    driving_time_sec: int = Field(ge=0)
    priority_rank: int = Field(ge=1, default=1)


class BulkSpacesCreate(BaseModel):
    zone: str = Field(min_length=1, max_length=32)
    row_label: str = Field(min_length=1, max_length=32)
    start_slot: int = Field(ge=1)
    end_slot: int = Field(ge=1)
    vehicle_size_compatibility: VehicleSize = VehicleSize.STANDARD


class FacilityOccupancyResponse(BaseModel):
    facility_id: str
    facility_name: str
    facility_status: FacilityStatus
    total_spaces: int
    available_spaces: int
    reserved_spaces: int
    occupied_spaces: int
    blocked_spaces: int
    occupancy_pct: float
