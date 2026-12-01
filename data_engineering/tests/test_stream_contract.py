"""Contract and durable sink tests that run without Docker."""
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import UUID
import sqlite3

import numpy as np
import pytest

from data_engineering.event_contract import InvalidEvent, adapt_outbox, decode, encode, make_event, validate
from data_engineering.stream_store import record_batch
from data_generation.event_export import normalize
from data_generation.generators.reviews_events import generate_reviews_and_events


def identifier(value):
    return str(UUID(int=value))


def fixture(**changes):
    event = make_event(event_id=identifier(1), event_type="vehicle.requested",
                       business_id=identifier(2), aggregate_id=identifier(3),
                       event_timestamp="2025-01-04T00:00:00+00:00", recorded_at="2025-01-04T00:00:02+00:00",
                       payload={"channel": "QR_WEB", "customer_token": "private"})
    return {**event, **changes}


@pytest.mark.parametrize(("changes", "code"), [
    ({"event_timestamp": "2025-01-04T00:00:00"}, "invalid_timestamp"),
    ({"schema_version": 2}, "unsupported_schema_version"),
    ({"schema_version": True}, "unsupported_schema_version"),
    ({"event_type": "vehicle.unknown"}, "unknown_event_type"),
    ({"payload": "not-an-object"}, "invalid_payload_fields"),
    ({"payload": {"customer_token": "private"}}, "invalid_payload_fields"),
    ({"business_id": "bad"}, "invalid_identifier"),
])
def test_invalid_contract(changes, code):
    with pytest.raises(InvalidEvent, match=code):
        validate(fixture(**changes))


def test_legacy_and_synthetic_share_contract():
    event = fixture()
    assert decode(encode(event)) == event
    assert event["payload"] == {"channel": "QR_WEB"}
    created = datetime.fromisoformat(event["recorded_at"])
    legacy = {"event_version": "1.0", "occurred_at": event["event_timestamp"],
              "event_id": event["event_id"], "event_type": event["event_type"],
              "business_id": event["business_id"], "payload": {"channel": "QR_WEB", "ticket_code": "private"}}
    assert adapt_outbox({**event, "created_at": created, "payload": legacy}) == event
    synthetic = normalize({
        "event_type": event["event_type"], "event_id": event["event_id"],
        "session_id": event["aggregate_id"], "is_synthetic": True,
        "event_timestamp": event["recorded_at"], "event_metadata": '{"channel":"WHATSAPP"}',
    }, event["business_id"], occurrence=event["event_timestamp"])
    assert validate(synthetic) == synthetic
    assert synthetic["is_synthetic"] and synthetic["event_timestamp"] != synthetic["recorded_at"]


def test_malformed_legacy_event_type_is_a_validation_error():
    event = fixture()
    legacy = {"event_version": "1.0", "event_type": [], "payload": {}}
    with pytest.raises(InvalidEvent, match="unsupported_producer_event"):
        adapt_outbox({**event, "created_at": datetime.now(timezone.utc), "payload": legacy})


def test_restart_duplicate_late_invalid_and_identity_conflict(tmp_path):
    path = tmp_path / "events.db"
    event = fixture()

    def row(offset, raw):
        return SimpleNamespace(topic="events", partition=0, offset=offset, value=raw,
                               key=event["aggregate_id"].encode(), kafka_timestamp=datetime.now(timezone.utc).isoformat())

    first = row(0, encode(event))
    malformed = row(1, b'{"customer_token":"private"')
    assert record_batch(path, iter([first, malformed]))["quarantined"] == 1
    late = fixture(event_id=identifier(4), event_timestamp="2020-01-04T00:00:00+00:00")
    counts = record_batch(path, iter([first, row(2, encode(event)), row(3, encode(late)),
                                     row(4, encode(fixture(payload={}))) ]))
    assert tuple(counts[key] for key in ("offset_replays", "duplicates", "quarantined", "validated")) == (1, 1, 1, 1)
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT count(*) FROM silver").fetchone() == (2,)
        assert db.execute("SELECT raw FROM bronze WHERE kafka_offset=1").fetchone() == (None,)
        assert set(db.execute("SELECT reason FROM quarantine")) == {("malformed_json",), ("conflicting_event_id",)}


def test_seeded_simulator_lifecycle_exports_canonical_wire_events():
    config = {
        "seed": 37, "operations": {"review_response_rate": 1.0},
        "anomalies": {"duplicate_event_rate": 1.0, "late_event_rate": 1.0,
                      "missing_optional_feedback_rate": 0.0, "missing_fuel_level_rate": 0.0},
    }
    epoch = datetime.fromisoformat("2025-01-01T00:00:00+00:00").timestamp()

    def run():
        metadata = {
            "col_ts": epoch + 60, "park_ts": epoch + 160, "t_ret_req": epoch + 400,
            "ret_start_ts": epoch + 450, "ready_ts": epoch + 520, "handover_ts": epoch + 600,
            "col_valet": {"valet_id": identifier(5)}, "ret_valet": {"valet_id": identifier(6), "baseline_rating": 5},
            "fac_id": identifier(7), "space_id": identifier(8), "alloc_method": "GREEDY", "queue_pressure": 1,
        }
        session = {"session_id": identifier(3), "business_id": identifier(2), "customer_id": identifier(4),
                   "ticket_code": "private", "request_timestamp": "2025-01-01T00:00:00+00:00",
                   "total_retrieval_time": 120.0, "_meta": metadata}
        occurrence = {}
        _, _, rows = generate_reviews_and_events([session], config, np.random.default_rng(37),
                                                 occurrence_by_id=occurrence)
        events = [normalize(row, session["business_id"], occurrence=occurrence.get(row["event_id"]))
                  for row in rows.to_dict("records")]
        return [event for event in events if event is not None]

    events = run()
    assert events == run()
    assert all(validate(event) == event and event["is_synthetic"] for event in events)
    assert {event["event_type"] for event in events} >= {
        "vehicle.requested", "valet.assigned", "vehicle.handed_over", "review.submitted",
    }
    assert any(event["event_timestamp"] < event["recorded_at"] for event in events)
    assert len({event["event_id"] for event in events}) < len(events)
