"""Single-writer durable local analytical sink for bounded Spark batches."""
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import sqlite3
from time import monotonic

from data_engineering.event_contract import InvalidEvent, decode, encode, is_uuid, validate

SCHEMA = """
CREATE TABLE IF NOT EXISTS bronze (
    topic TEXT NOT NULL, partition_id INTEGER NOT NULL, kafka_offset INTEGER NOT NULL,
    kafka_timestamp TEXT NOT NULL, ingested_at TEXT NOT NULL, raw BLOB, digest TEXT,
    disposition TEXT NOT NULL,
    PRIMARY KEY (topic, partition_id, kafka_offset)
);
CREATE TABLE IF NOT EXISTS silver (
    event_id TEXT PRIMARY KEY, schema_version INTEGER NOT NULL, event_type TEXT NOT NULL,
    event_timestamp TEXT NOT NULL, recorded_at TEXT NOT NULL, business_id TEXT NOT NULL,
    aggregate_type TEXT NOT NULL, aggregate_id TEXT NOT NULL, correlation_id TEXT NOT NULL,
    source_system TEXT NOT NULL, is_synthetic INTEGER NOT NULL, payload_json TEXT NOT NULL,
    topic TEXT NOT NULL, partition_id INTEGER NOT NULL, kafka_offset INTEGER NOT NULL,
    FOREIGN KEY (topic, partition_id, kafka_offset) REFERENCES bronze
);
CREATE VIEW IF NOT EXISTS silver_operational AS SELECT * FROM silver WHERE is_synthetic=0;
CREATE VIEW IF NOT EXISTS silver_synthetic AS SELECT * FROM silver WHERE is_synthetic=1;
CREATE TABLE IF NOT EXISTS quarantine (
    topic TEXT NOT NULL, partition_id INTEGER NOT NULL, kafka_offset INTEGER NOT NULL,
    reason TEXT NOT NULL, schema_version INTEGER, correlation_id TEXT,
    PRIMARY KEY (topic, partition_id, kafka_offset),
    FOREIGN KEY (topic, partition_id, kafka_offset) REFERENCES bronze
);
"""


def record_batch(path, rows):
    started = monotonic()
    now = datetime.now(timezone.utc).isoformat()
    counts = dict(received=0, validated=0, quarantined=0, duplicates=0, offset_replays=0,
                  operational_validated=0, synthetic_validated=0)
    with closing(sqlite3.connect(path, timeout=20)) as db, db:
        db.execute("PRAGMA synchronous=FULL")
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        for row in rows:
            counts["received"] += 1
            position = (row.topic, row.partition, row.offset)
            if db.execute("SELECT 1 FROM bronze WHERE (topic,partition_id,kafka_offset)=(?,?,?)", position).fetchone():
                counts["offset_replays"] += 1
                continue
            raw = bytes(row.value) if row.value is not None else None
            parsed, event, reason, previous = None, None, None, None
            try:
                parsed = decode(raw)
                event = validate(parsed)
                if row.key != event["aggregate_id"].encode():
                    reason = "invalid_partition_key"
                previous = db.execute("""
                    SELECT b.raw FROM silver s JOIN bronze b USING (topic,partition_id,kafka_offset)
                    WHERE s.event_id=?
                """, (event["event_id"],)).fetchone()
                if previous and encode(validate(decode(previous[0]))) != encode(event):
                    reason = "conflicting_event_id"
            except InvalidEvent as exc:
                reason = str(exc)
            disposition = "quarantined" if reason else "duplicates" if previous else "validated"
            counts[disposition] += 1
            db.execute("INSERT INTO bronze VALUES (?,?,?,?,?,?,?,?)", (
                *position, row.kafka_timestamp, now, raw if event else None,
                sha256(raw).hexdigest() if raw is not None else None, disposition,
            ))
            if reason:
                metadata = parsed if isinstance(parsed, dict) else {}
                version, correlation = metadata.get("schema_version"), metadata.get("correlation_id")
                db.execute("INSERT INTO quarantine VALUES (?,?,?,?,?,?)", (
                    *position, reason, version if type(version) is int and 0 < version < 2**31 else None,
                    correlation if is_uuid(correlation) else None,
                ))
            elif not previous:
                counts["synthetic_validated" if event["is_synthetic"] else "operational_validated"] += 1
                fields = ("event_id", "schema_version", "event_type", "event_timestamp", "recorded_at",
                          "business_id", "aggregate_type", "aggregate_id", "correlation_id",
                          "source_system", "is_synthetic")
                db.execute("INSERT INTO silver VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                           (*(event[field] for field in fields), encode(event["payload"]).decode(), *position))
        last_ingested, last_event = db.execute("""
            SELECT max(b.ingested_at), max(s.event_timestamp)
            FROM silver_operational s JOIN bronze b USING (topic,partition_id,kafka_offset)
        """).fetchone()
    return {**counts, "batch_processing_seconds": round(monotonic() - started, 3),
            "last_operational_ingested_at": last_ingested, "latest_operational_event_timestamp": last_event}
