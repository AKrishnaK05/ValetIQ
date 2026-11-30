"""
Production Transactional Outbox Relay Worker -> Apache Kafka (and Local NDJSON Spool).

Supports both PostgreSQL (`--pg-dsn`, using FOR UPDATE SKIP LOCKED) and SQLite (`--sqlite-db`).
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import time

try:
    import psycopg2  # type: ignore
    import psycopg2.extras  # type: ignore
except ImportError:
    psycopg2 = None

try:
    from kafka import KafkaProducer  # type: ignore
except ImportError:
    KafkaProducer = None


def _deliver_rows(rows: list[dict], topic: str, bootstrap_servers: str | None, spool_dir: Path) -> list[str]:
    producer = None
    if bootstrap_servers and KafkaProducer is not None:
        try:
            producer = KafkaProducer(
                bootstrap_servers=bootstrap_servers.split(","),
                key_serializer=lambda k: k.encode("utf-8"),
                value_serializer=lambda v: json.dumps(v).encode("utf-8"),
                acks="all",
            )
        except Exception:
            producer = None

    spool_dir.mkdir(parents=True, exist_ok=True)
    spool_file = spool_dir / f"events_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.jsonl"

    published_ids = []
    with spool_file.open("a", encoding="utf-8") as fh:
        for row in rows:
            payload = json.loads(row["payload"]) if isinstance(row["payload"], str) else row["payload"]
            if producer is not None:
                producer.send(topic, key=str(row["aggregate_id"]), value=payload)
            fh.write(json.dumps(payload) + "\n")
            published_ids.append(str(row["event_id"]))

    if producer is not None:
        producer.flush()
        producer.close()
    return published_ids


def publish_outbox_batch(
    *,
    pg_dsn: str | None = None,
    sqlite_db: str = "backend/valetiq_dev.db",
    topic: str = "valetiq.operations.events",
    bootstrap_servers: str | None = None,
    spool_dir: Path = Path("data/raw/stream_spool"),
    batch_size: int = 200,
) -> int:
    if pg_dsn and psycopg2 is not None:
        with psycopg2.connect(pg_dsn) as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    """
                    SELECT event_id, aggregate_id, event_type, payload
                    FROM outbox_events
                    WHERE published_at IS NULL
                    ORDER BY created_at ASC
                    LIMIT %s
                    FOR UPDATE SKIP LOCKED
                    """,
                    (batch_size,),
                )
                rows = [dict(r) for r in cur.fetchall()]
                if not rows:
                    return 0
                published_ids = _deliver_rows(rows, topic, bootstrap_servers, spool_dir)
                now = datetime.now(timezone.utc)
                cur.execute(
                    "UPDATE outbox_events SET published_at = %s WHERE event_id = ANY(%s)",
                    (now, published_ids),
                )
            conn.commit()
            return len(published_ids)

    conn = sqlite3.connect(sqlite_db)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    rows = [
        dict(r)
        for r in cur.execute(
            "SELECT event_id, aggregate_id, event_type, payload FROM outbox_events WHERE published_at IS NULL ORDER BY created_at ASC LIMIT ?",
            (batch_size,),
        ).fetchall()
    ]
    if not rows:
        conn.close()
        return 0
    published_ids = _deliver_rows(rows, topic, bootstrap_servers, spool_dir)
    now_iso = datetime.now(timezone.utc).isoformat()
    cur.executemany(
        "UPDATE outbox_events SET published_at = ? WHERE event_id = ?",
        [(now_iso, eid) for eid in published_ids],
    )
    conn.commit()
    conn.close()
    return len(published_ids)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="ValetIQ Production Outbox Relay Worker")
    parser.add_argument("--pg-dsn", default=os.getenv("OUTBOX_PG_DSN", ""))
    parser.add_argument("--sqlite-db", default="backend/valetiq_dev.db")
    parser.add_argument("--bootstrap", default=os.getenv("KAFKA_BOOTSTRAP_SERVERS", ""))
    parser.add_argument("--topic", default="valetiq.operations.events")
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()

    while True:
        cnt = publish_outbox_batch(
            pg_dsn=args.pg_dsn or None,
            sqlite_db=args.sqlite_db,
            topic=args.topic,
            bootstrap_servers=args.bootstrap or None,
        )
        print(f"[OutboxRelay] Published {cnt} events")
        if args.once:
            break
        time.sleep(2)
