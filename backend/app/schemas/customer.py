"""Customer QR Web Application Schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from app.models.enums import VehicleSize


class CustomerValetRequest(BaseModel):
    business_identifier: str = Field(min_length=2, max_length=64)
    registration_number: str = Field(min_length=4, max_length=32)
    vehicle_type: str = Field(default="SEDAN", min_length=2, max_length=32)
    vehicle_model: str = Field(min_length=2, max_length=100)
    vehicle_color: str | None = Field(default=None, max_length=32)
    vehicle_size: VehicleSize | None = None
    fuel_type: str = Field(default="PETROL", max_length=24)
    customer_name: str | None = Field(default=None, max_length=120)
    customer_phone: str | None = Field(default=None, max_length=24)

    @field_validator("customer_phone")
    @classmethod
    def validate_phone_if_present(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        cleaned = v.strip()
        if len(cleaned) < 8:
            raise ValueError("Contact number must be at least 8 characters if provided")
        return cleaned


class CustomerVerifyOtpRequest(BaseModel):
    otp: str = Field(min_length=4, max_length=10)


class CustomerReviewRequest(BaseModel):
    overall_rating: int = Field(ge=1, le=5)
    waiting_time_rating: int = Field(ge=1, le=5)
    staff_behavior_rating: int = Field(ge=1, le=5)
    vehicle_handling_rating: int = Field(ge=1, le=5)
    communication_rating: int = Field(ge=1, le=5)
    written_feedback: str | None = Field(default=None, max_length=1500)


class BusinessQrStatusUpdate(BaseModel):
    qr_active: bool
