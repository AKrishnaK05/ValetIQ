"""Deterministic disposable-broker workload and downstream measurements."""
import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
import os
import sqlite3
from time import monotonic
from uuid import NAMESPACE_URL, uuid5

from confluent_kafka import Producer

from data_engineering.event_contract import encode, make_event


def workload(label, size):
    now = datetime.now(timezone.utc)
    for index in range(size):
        identifier = str(uuid5(NAMESPACE_URL, f"valetiq-verify/{label}/{index}"))
        occurrence = now - timedelta(days=30) if index == size - 1 else now
        yield make_event(event_id=identifier, event_type="vehicle.requested",
                         business_id=str(uuid5(NAMESPACE_URL, "valetiq-verify/venue")),
                         aggregate_id=identifier, event_timestamp=occurrence.isoformat(),
                         recorded_at=now.isoformat(), payload={"channel": "QR_WEB"}, is_synthetic=True)


def publish(label, size, duplicate_id=None):
    started = monotonic()
    events = list(workload(label, size))
    records = [(event["aggregate_id"].encode(), encode(event)) for event in events]
    records.extend([records[0], (records[-1][0], b'{"schema_version":99,"invalid":')])
    if duplicate_id:
        with closing(sqlite3.connect("file:/stream/events.sqlite?mode=ro", uri=True)) as db:
            prior = db.execute("""
                SELECT s.aggregate_id,b.raw FROM silver_synthetic s
                JOIN bronze b USING(topic,partition_id,kafka_offset) WHERE s.event_id=?
            """, (duplicate_id,)).fetchone()
        assert prior
        records.append((prior[0].encode(), prior[1]))
    generated = monotonic()
    producer = Producer({"bootstrap.servers": os.environ["KAFKA_BOOTSTRAP_SERVERS"],
                         "enable.idempotence": True, "acks": "all", "message.timeout.ms": 12000,
                         "log_level": 0})
    positions = []
    topic = os.environ["KAFKA_EVENT_TOPIC"]
    for key, raw in records:
        producer.produce(topic, key=key, value=raw, on_delivery=lambda error, message: positions.append(
            [message.partition(), message.offset()] if error is None else None))
    producer.flush(15)
    assert len(positions) == len(records) and all(position is not None for position in positions)
    return {"events": size, "bytes": sum(len(raw) for _, raw in records), "messages": len(records),
            "production_seconds": round(generated - started, 4), "publication_seconds": round(monotonic() - generated, 4),
            "positions": positions, "topic": topic, "event_ids": [event["event_id"] for event in events]}


def inspect(receipt):
    with closing(sqlite3.connect("file:/stream/events.sqlite?mode=ro", uri=True)) as db:
        dispositions = {}
        ingestions = []
        first_ingested = None
        for partition, offset in receipt["positions"]:
            row = db.execute("""
                SELECT disposition, ingested_at, kafka_timestamp FROM bronze
                WHERE topic=? AND partition_id=? AND kafka_offset=?
            """, (receipt["topic"], partition, offset)).fetchone()
            if not row:
                return {"ready": False}
            disposition, ingested, broker = row
            dispositions[disposition] = dispositions.get(disposition, 0) + 1
            if disposition == "validated":
                first_ingested = min(ingested, first_ingested) if first_ingested else ingested
                ingestions.append((datetime.fromisoformat(ingested) - datetime.fromisoformat(broker)).total_seconds())
        ids = receipt["event_ids"]
        found = sum(db.execute("SELECT count(*) FROM silver_synthetic WHERE event_id=?", (identifier,)).fetchone()[0]
                    for identifier in ids)
        late = db.execute("SELECT event_timestamp,recorded_at FROM silver_synthetic WHERE event_id=?", (ids[-1],)).fetchone()
    return {"ready": True, "counts": dispositions, "silver": found,
            "late_event_age_at_recording_days": (datetime.fromisoformat(late[1]) - datetime.fromisoformat(late[0])).days,
            "first_ingested_at": first_ingested, "kafka_to_ingestion_seconds_mean": round(sum(ingestions) / len(ingestions), 3),
            "kafka_to_ingestion_seconds_max": round(max(ingestions), 3)}


def acknowledge_without_receipt(session):
    """Exercise the crash window using the same publisher and a real broker."""
    import psycopg
    from psycopg.rows import dict_row

    from data_engineering.kafka.outbox_relay import deliver

    with psycopg.connect(os.environ["OUTBOX_PG_DSN"], row_factory=dict_row, connect_timeout=5) as db:
        row = db.execute("""
            SELECT * FROM outbox_events WHERE aggregate_id=%s AND published_at IS NULL
            ORDER BY created_at, event_id LIMIT 1
        """, (session,)).fetchone()
    assert row, "fixture requires a pending event and a stopped relay"
    producer = Producer({"bootstrap.servers": os.environ["KAFKA_BOOTSTRAP_SERVERS"],
                         "enable.idempotence": True, "acks": "all", "message.timeout.ms": 12000,
                         "log_level": 0})
    outcome = deliver(producer, os.environ["KAFKA_EVENT_TOPIC"], [row])
    error, receipt = outcome[row["event_id"]]
    assert error is None and receipt
    return {"event_id": row["event_id"], "unrecorded_receipt": receipt}


def outbox_status(session=None):
    import psycopg
    from psycopg.rows import dict_row

    with psycopg.connect(os.environ["OUTBOX_PG_DSN"], row_factory=dict_row, connect_timeout=5) as db:
        return db.execute("""
            SELECT count(*) FILTER (WHERE published_at IS NULL AND failed_at IS NULL) AS pending,
                coalesce(sum(retry_count), 0) AS retry_count,
                max(published_at) FILTER (WHERE kafka_offset IS NOT NULL)::text
                    AS last_confirmed_publication_at,
                extract(epoch FROM now() - min(created_at) FILTER (
                    WHERE published_at IS NULL AND failed_at IS NULL))::float8 AS oldest_pending_age_seconds
            FROM outbox_events WHERE (%s::text IS NULL OR aggregate_id = %s)
        """, (session, session)).fetchone()


def main():
    import sys
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish")
    parser.add_argument("--ack-without-receipt")
    parser.add_argument("--outbox-drained", action="store_true")
    parser.add_argument("--outage-session")
    parser.add_argument("--duplicate-id")
    parser.add_argument("--size", type=int, default=120)
    args = parser.parse_args()
    assert os.environ["OUTBOX_PG_DSN"].split("/")[-1].startswith("valetiq_test_"), "disposable database required"
    if args.ack_without_receipt:
        result = acknowledge_without_receipt(args.ack_without_receipt)
    elif args.outbox_drained:
        status = outbox_status()
        result = status if status["pending"] == 0 else None
    elif args.outage_session:
        status = outbox_status(args.outage_session)
        result = status if status["retry_count"] > 0 else None
    else:
        result = publish(args.publish, args.size, args.duplicate_id) if args.publish else inspect(json.load(sys.stdin))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
