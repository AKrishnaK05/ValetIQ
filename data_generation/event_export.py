"""Convert the existing research event projection into canonical synthetic records."""
import json

from data_engineering.event_contract import InvalidEvent, make_event


def normalize(row, business_id, *, occurrence=None):
    kind = row["event_type"]
    if kind == "vehicle.parking_started":
        return None  # The API has no distinct parking-start event.
    if row["is_synthetic"] is not True:
        raise InvalidEvent("synthetic_input_required")
    metadata = json.loads(row["event_metadata"])
    if kind == "valet.assigned":
        metadata["assignment_type"] = "RETRIEVAL"
    elif kind == "vehicle.inspected":
        metadata["existing_damage_flag"] = metadata.pop("damage_flag")
    return make_event(
        event_id=row["event_id"], event_type=kind, business_id=business_id,
        aggregate_id=row["session_id"], event_timestamp=occurrence or row["event_timestamp"],
        recorded_at=row["event_timestamp"], payload=metadata, is_synthetic=True,
    )
