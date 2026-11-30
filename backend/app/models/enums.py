"""Shared enumerations aligned with docs/database/schema.sql."""

from __future__ import annotations

import enum


class BusinessType(str, enum.Enum):
    RESTAURANT = "RESTAURANT"
    HOTEL = "HOTEL"
    CAFE = "CAFE"
    HOSPITAL = "HOSPITAL"
    EVENT_VENUE = "EVENT_VENUE"
    MALL = "MALL"
    COMMERCIAL = "COMMERCIAL"


class FacilityStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    MAINTENANCE = "MAINTENANCE"
    FULL = "FULL"
    CLOSED = "CLOSED"


class VehicleSize(str, enum.Enum):
    COMPACT = "COMPACT"
    STANDARD = "STANDARD"
    LARGE = "LARGE"


class SpaceOccupancy(str, enum.Enum):
    AVAILABLE = "AVAILABLE"
    RESERVED = "RESERVED"
    OCCUPIED = "OCCUPIED"
    BLOCKED = "BLOCKED"


class UserRole(str, enum.Enum):
    SUPER_ADMIN = "SUPER_ADMIN"
    BUSINESS_ADMIN = "BUSINESS_ADMIN"
    FACILITY_MANAGER = "FACILITY_MANAGER"
    VALET = "VALET"


class ValetAvailability(str, enum.Enum):
    OFF_DUTY = "OFF_DUTY"
    AVAILABLE = "AVAILABLE"
    BUSY_COLLECTION = "BUSY_COLLECTION"
    BUSY_RETRIEVAL = "BUSY_RETRIEVAL"
    ON_BREAK = "ON_BREAK"


class SessionStatus(str, enum.Enum):
    REQUESTED = "REQUESTED"
    COLLECTION_ASSIGNED = "COLLECTION_ASSIGNED"
    RECEIVED = "RECEIVED"
    PARKING_ASSIGNED = "PARKING_ASSIGNED"
    PARKED = "PARKED"
    RETRIEVAL_REQUESTED = "RETRIEVAL_REQUESTED"
    RETRIEVAL_ASSIGNED = "RETRIEVAL_ASSIGNED"
    RETRIEVING = "RETRIEVING"
    READY_FOR_PICKUP = "READY_FOR_PICKUP"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class ParkingAssignmentStatus(str, enum.Enum):
    RESERVED = "RESERVED"
    OCCUPIED = "OCCUPIED"
    RELEASED = "RELEASED"
    CANCELLED = "CANCELLED"


class ValetAssignmentType(str, enum.Enum):
    COLLECTION = "COLLECTION"
    RETRIEVAL = "RETRIEVAL"


class ValetAssignmentStatus(str, enum.Enum):
    ASSIGNED = "ASSIGNED"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class SentimentLabel(str, enum.Enum):
    POSITIVE = "POSITIVE"
    NEUTRAL = "NEUTRAL"
    NEGATIVE = "NEGATIVE"
