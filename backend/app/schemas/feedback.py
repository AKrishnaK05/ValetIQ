"""Customer Review, Valet Tip, and Payment Schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ReviewCreateRequest(BaseModel):
    overall_rating: int = Field(ge=1, le=5)
    waiting_time_rating: int = Field(ge=1, le=5)
    staff_behavior_rating: int = Field(ge=1, le=5)
    vehicle_handling_rating: int = Field(ge=1, le=5)
    communication_rating: int = Field(ge=1, le=5)
    written_feedback: str | None = Field(default=None, max_length=1500)


class TipCreateRequest(BaseModel):
    amount: float = Field(gt=0.0, le=5000.0)
    payment_method: str = Field(default="UPI", pattern="^(UPI|CARD|WALLET)$")
    valet_id: str | None = None  # Defaults to retrieval or collection valet if omitted


class PaymentUpdateRequest(BaseModel):
    payment_method: str = Field(default="WAIVED_BY_BUSINESS")
    payment_status: str = Field(default="WAIVED")
    amount: float = Field(ge=0.0, default=0.0)
