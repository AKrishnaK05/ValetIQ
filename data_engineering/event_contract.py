"""Shared v1 wire contract. Validation errors contain codes only."""

import json
import math
from datetime import datetime, timezone
from uuid import UUID

MAX_BYTES = 65536
UUID_FIELD = "@uuid"
FIELDS = {
    "vehicle.requested": ({}, {"vehicle_size": ("COMPACT", "STANDARD", "LARGE"),
                               "channel": ("QR_WEB", "ADMIN_DESK", "WHATSAPP", "API", "KIOSK")}),
    "valet.assigned": ({"valet_id": UUID_FIELD, "assignment_type": ("COLLECTION", "RETRIEVAL")},
                       {"assignment_id": UUID_FIELD, "estimated_duration_sec": float}),
    "vehicle.received": ({"valet_id": UUID_FIELD}, {}),
    "vehicle.inspected": ({"existing_damage_flag": bool}, {"photo_count": int, "fuel_level_pct": int}),
    "vehicle.assigned": ({}, {"facility_id": UUID_FIELD, "space_id": UUID_FIELD,
                              "old_space_id": UUID_FIELD, "new_space_id": UUID_FIELD,
                              "distance_meters": float,
                              "allocation_method": ("GREEDY", "ML_WEIGHTED_OPTIMIZED", "MANUAL_OVERRIDE")}),
    "vehicle.parked": ({"facility_id": UUID_FIELD, "space_id": UUID_FIELD}, {"valet_id": UUID_FIELD}),
    "retrieval.requested": ({"triggered_by": ("QR_WEB", "CUSTOMER_TICKET", "ADMIN_OVERRIDE", "WHATSAPP_BUTTON")},
                           {"reminders_cancelled_count": int}),
    "retrieval.started": ({}, {"valet_id": UUID_FIELD}),
    "vehicle.ready": ({}, {"valet_id": UUID_FIELD, "actual_retrieval_sec": float}),
    "vehicle.handed_over": ({}, {"space_id": UUID_FIELD, "override_used": bool,
                                 "total_parking_duration_sec": float}),
    "session.updated": ({}, {}),
    "session.cancelled": ({}, {}),
    "review.submitted": ({"review_id": UUID_FIELD, "overall_rating": int},
                         {"waiting_time_rating": int, "sentiment_label": ("POSITIVE", "NEUTRAL", "NEGATIVE")}),
    "tip.submitted": ({"tip_id": UUID_FIELD, "valet_id": UUID_FIELD, "amount": float}, {"method": ("UPI", "CARD", "WALLET")}),
}
ENVELOPE = {
    "event_id", "event_type", "schema_version", "event_timestamp", "recorded_at",
    "business_id", "aggregate_type", "aggregate_id", "correlation_id",
    "source_system", "is_synthetic", "payload",
}


class InvalidEvent(ValueError):
    pass


def timestamp(value):
    try:
        if not isinstance(value, str) or "T" not in value:
            raise ValueError
        result = datetime.fromisoformat(value)
        if result.utcoffset() is None:
            raise ValueError
        return result.astimezone(timezone.utc).isoformat()
    except (ValueError, OverflowError):
        raise InvalidEvent("invalid_timestamp") from None


def is_uuid(value):
    try:
        return isinstance(value, str) and str(UUID(value)) == value
    except ValueError:
        return False


def valid_value(value, kind):
    if kind == UUID_FIELD:
        return is_uuid(value)
    if isinstance(kind, tuple):
        return value in kind
    if kind is float:
        return type(value) in (int, float) and 0 <= value <= 1e12 and math.isfinite(value)
    if kind is int:
        return type(value) is int and 0 <= value <= 2**31 - 1
    return type(value) is kind


def validate(event):
    if not isinstance(event, dict) or event.keys() != ENVELOPE:
        raise InvalidEvent("invalid_envelope_fields")
    if type(event["schema_version"]) is not int or event["schema_version"] != 1:
        raise InvalidEvent("unsupported_schema_version")
    kind = event["event_type"]
    if not isinstance(kind, str) or kind not in FIELDS:
        raise InvalidEvent("unknown_event_type")
    if any(not is_uuid(event[field]) for field in ("event_id", "business_id", "aggregate_id", "correlation_id")):
        raise InvalidEvent("invalid_identifier")
    if (event["aggregate_type"] != "valet_session" or type(event["is_synthetic"]) is not bool
            or event["source_system"] != ("valetiq-simulator" if event["is_synthetic"] else "valetiq-backend")):
        raise InvalidEvent("invalid_source")
    required, optional = FIELDS[kind]
    payload = event["payload"]
    if not isinstance(payload, dict) or not required.keys() <= payload.keys() <= required.keys() | optional.keys():
        raise InvalidEvent("invalid_payload_fields")
    if any(not valid_value(value, (required | optional)[key]) for key, value in payload.items()):
        raise InvalidEvent("invalid_payload_value")
    if kind == "vehicle.assigned" and not (
        {"facility_id", "space_id"} <= payload.keys() or {"old_space_id", "new_space_id"} <= payload.keys()
    ):
        raise InvalidEvent("invalid_allocation")
    occurrence = timestamp(event["event_timestamp"])
    recorded = timestamp(event["recorded_at"])
    if datetime.fromisoformat(recorded) < datetime.fromisoformat(occurrence):
        raise InvalidEvent("recorded_before_occurrence")
    return {**event, "event_timestamp": occurrence, "recorded_at": recorded}


def make_event(*, event_id, event_type, business_id, aggregate_id, event_timestamp,
               recorded_at, payload, is_synthetic=False, correlation_id=None):
    if not isinstance(event_type, str) or event_type not in FIELDS or not isinstance(payload, dict):
        raise InvalidEvent("unsupported_producer_event")
    required, optional = FIELDS[event_type]
    if event_type == "vehicle.requested":
        payload = {key: value for key, value in payload.items()
                   if key != "channel" or value in optional["channel"]}
    if is_synthetic and event_type == "vehicle.assigned" and payload.get("allocation_method") not in optional["allocation_method"]:
        payload = {key: value for key, value in payload.items() if key != "allocation_method"}
    return validate(dict(
        event_id=event_id, event_type=event_type, schema_version=1, business_id=business_id,
        aggregate_id=aggregate_id, aggregate_type="valet_session",
        event_timestamp=event_timestamp, recorded_at=recorded_at,
        correlation_id=correlation_id or aggregate_id, is_synthetic=is_synthetic,
        source_system="valetiq-simulator" if is_synthetic else "valetiq-backend",
        payload={key: payload[key] for key in (required | optional)
                 if payload.get(key) is not None and not (key == "valet_id" and payload[key] == "admin-desk")},
    ))


def _unique_fields(pairs):
    result = dict(pairs)
    if len(pairs) != len(result):
        raise InvalidEvent("duplicate_json_field")
    return result


def decode(raw):
    if raw is None or len(raw) > MAX_BYTES:
        raise InvalidEvent("missing_or_oversized_message")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_fields)
    except (UnicodeError, RecursionError, json.JSONDecodeError, ValueError) as exc:
        if isinstance(exc, InvalidEvent):
            raise
        raise InvalidEvent("malformed_json") from None


def encode(event):
    return json.dumps(event, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def adapt_outbox(row):
    event = row["payload"]
    if not isinstance(event, dict):
        raise InvalidEvent("invalid_outbox_payload")
    if "schema_version" in event:
        normalized = validate(event)
    elif event.get("event_version") == "1.0":
        normalized = make_event(
            event_id=event.get("event_id"), event_type=event.get("event_type"),
            event_timestamp=event.get("occurred_at"), recorded_at=row["created_at"].isoformat(),
            business_id=event.get("business_id"), aggregate_id=row["aggregate_id"],
            payload=event.get("payload"),
        )
    else:
        raise InvalidEvent("unsupported_legacy_version")
    if any(normalized[key] != row[key] for key in ("event_id", "event_type", "aggregate_id", "aggregate_type")):
        raise InvalidEvent("outbox_identity_mismatch")
    return normalized
