"""Verify a completed session across outbox, broker offsets and the analytical sink."""
import argparse
from collections import Counter
from contextlib import ExitStack, closing
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
from uuid import uuid4

from confluent_kafka import Consumer, TopicPartition
import psycopg
from psycopg.rows import dict_row

from data_engineering.event_contract import adapt_outbox, decode, validate


def reconcile(session, required, store=None):
    with psycopg.connect(os.environ["OUTBOX_PG_DSN"], row_factory=dict_row, connect_timeout=5) as pg:
        rows = pg.execute("SELECT * FROM outbox_events WHERE aggregate_id=%s ORDER BY created_at,event_id",
                          (session,)).fetchall()
    differences = []
    actual = Counter(row["event_type"] for row in rows)
    expected = Counter(required)
    missing = expected - actual
    differences.extend({"event_type": kind, "missing_commits": count} for kind, count in missing.items())
    differences.extend({"event_type": kind, "unexpected_commits": count}
                       for kind, count in (actual - expected).items())
    consumer = Consumer({"bootstrap.servers": os.environ["KAFKA_BOOTSTRAP_SERVERS"],
                         "group.id": "valetiq-reconcile-" + str(uuid4()), "enable.auto.commit": False,
                         "auto.offset.reset": "error", "log_level": 0})
    checks = []
    with ExitStack() as resources:
        resources.enter_context(closing(consumer))
        db = resources.enter_context(closing(sqlite3.connect(store.resolve().as_uri() + "?mode=ro", uri=True))) if store else None
        for row in rows:
            identifier = row["event_id"]
            if row["published_at"] is None or row["kafka_offset"] is None:
                differences.append({"event_id": identifier, "reason": "not_confirmed"})
                continue
            position = (row["kafka_topic"], row["kafka_partition"], row["kafka_offset"])
            consumer.assign([TopicPartition(*position)])
            message = consumer.poll(5)
            if message is None or message.error() or message.offset() != position[2]:
                differences.append({"event_id": identifier, "reason": "receipt_offset_unavailable"})
                continue
            event = adapt_outbox(row)
            if validate(decode(message.value())) != event or message.key() != event["aggregate_id"].encode():
                differences.append({"event_id": identifier, "reason": "kafka_event_mismatch"})
                continue
            verified = {"event_id": identifier, "event_type": event["event_type"],
                        "event_timestamp": event["event_timestamp"], "business_id": event["business_id"],
                        "kafka_position": position}
            if db is None:
                checks.append(verified)
                continue
            bronze = db.execute("""
                SELECT digest,disposition FROM bronze WHERE (topic,partition_id,kafka_offset)=(?,?,?)
            """, position).fetchone()
            silver = db.execute("""
                SELECT event_timestamp,business_id,is_synthetic,topic,partition_id,kafka_offset
                FROM silver WHERE event_id=?
            """, (identifier,)).fetchone()
            if not bronze or bronze[0] != sha256(message.value()).hexdigest() or bronze[1] == "quarantined":
                differences.append({"event_id": identifier, "reason": "bronze_mismatch"})
            elif not silver or silver[:3] != (event["event_timestamp"], event["business_id"], 0):
                differences.append({"event_id": identifier, "reason": "silver_mismatch"})
            else:
                checks.append({**verified, "bronze_disposition": bronze[1]})
    return {"committed": len(rows), "reconciled": checks, "differences": differences}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session")
    parser.add_argument("--expect", action="append", required=True)
    parser.add_argument("--store", type=Path, default=Path("/stream/events.sqlite"))
    parser.add_argument("--kafka-only", action="store_true")
    args = parser.parse_args()
    result = reconcile(args.session, args.expect, None if args.kafka_only else args.store)
    print(json.dumps(result))
    if result["differences"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
