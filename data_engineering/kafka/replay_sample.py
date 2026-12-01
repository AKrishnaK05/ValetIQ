"""Validate JSONL or export approved Bronze records into an isolated replay topic."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3

from data_engineering.event_contract import adapt_outbox, decode, encode, is_uuid, validate


def events(args):
    if args.unconfirmed_outbox:
        import psycopg
        from psycopg.rows import dict_row

        with psycopg.connect(os.environ["OUTBOX_PG_DSN"], row_factory=dict_row, connect_timeout=5) as db:
            rows = db.execute("""
                SELECT * FROM outbox_events WHERE aggregate_id=%s AND published_at IS NOT NULL AND kafka_offset IS NULL
                ORDER BY created_at, event_id LIMIT %s
            """, (args.unconfirmed_outbox, args.limit)).fetchall()
            return [adapt_outbox(row) for row in rows]
    if args.bronze:
        with closing(sqlite3.connect(args.bronze.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            rows = db.execute("""
                SELECT raw FROM bronze WHERE disposition IN ('validated', 'duplicates')
                ORDER BY topic, partition_id, kafka_offset LIMIT ?
            """, (args.limit,))
            return [validate(decode(row[0])) for row in rows]
    with args.jsonl.open("rb") as source:
        from itertools import islice
        return [validate(decode(line)) for line in islice(source, args.limit)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--jsonl", type=Path)
    source.add_argument("--bronze", type=Path)
    source.add_argument("--unconfirmed-outbox", metavar="SESSION_UUID")
    parser.add_argument("--limit", type=int, default=500)
    parser.add_argument("--publish-to", help="Explicit pre-created valetiq.replay.* topic; defaults to dry run.")
    args = parser.parse_args()
    if not 1 <= args.limit <= 10000:
        parser.error("limit must be between 1 and 10000")
    if args.unconfirmed_outbox and not is_uuid(args.unconfirmed_outbox):
        parser.error("expected a canonical session UUID")
    records = events(args)
    if not args.publish_to:
        print(json.dumps({"valid_records": len(records), "published": 0}))
        return
    if not re.fullmatch(r"valetiq\.replay\.[a-z0-9][a-z0-9.-]{0,50}", args.publish_to):
        parser.error("destination must be a dedicated valetiq.replay.* topic")
    from confluent_kafka import Producer
    producer = Producer({"bootstrap.servers": os.environ["KAFKA_BOOTSTRAP_SERVERS"],
                         "acks": "all", "enable.idempotence": True, "message.timeout.ms": 12000,
                         "log_level": 0})
    topic = producer.list_topics(timeout=5).topics.get(args.publish_to)
    if not topic or topic.error:
        parser.error("create the isolated replay topic before publishing")
    acknowledged = []
    for event in records:
        producer.produce(args.publish_to, key=event["aggregate_id"].encode(), value=encode(event),
                         on_delivery=lambda error, _: acknowledged.append(error is None))
    producer.flush(15)
    print(json.dumps({"valid_records": len(records), "published": sum(acknowledged)}))
    if sum(acknowledged) != len(records):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
