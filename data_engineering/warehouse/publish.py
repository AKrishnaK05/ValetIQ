"""Publish the local analytical warehouse from canonical Silver and operational projections."""
import argparse
from collections import Counter
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
from time import monotonic
from uuid import uuid4

import psycopg
from psycopg.types.json import Jsonb

SQL_DIR = Path(__file__).parent
LOCK_ID = 589237421
BATCH_SIZE = 2000

CHECKS = {
    "tenant_or_missing_session": ("blocking", """
        SELECT count(*) FROM dw.fact_event e LEFT JOIN dw.fact_session s
            ON s.session_id=e.session_id AND s.source=e.source AND s.business_id=e.business_id
        WHERE e.source='operational' AND s.session_id IS NULL
    """),
    "synthetic_session_multiple_businesses": ("blocking", """
        SELECT count(*) FROM (
          SELECT session_id FROM dw.fact_event WHERE source='synthetic'
          GROUP BY session_id HAVING count(DISTINCT business_id)>1
        ) a
    """),
    "invalid_duration": ("blocking", """
        SELECT count(*) FROM dw.session_metrics WHERE invalid_duration
    """),
    "missing_request_event": ("warning", """
        SELECT count(*) FROM dw.session_metrics WHERE source='operational' AND missing_request_event
    """),
    "completed_missing_milestones": ("warning", """
        SELECT count(*) FROM dw.session_metrics WHERE status='COMPLETED'
        AND (received_at IS NULL OR parked_at IS NULL OR retrieval_requested_at IS NULL
             OR ready_at IS NULL OR handed_over_at IS NULL)
    """),
    "duplicate_milestone": ("warning", """
        SELECT count(*) FROM (
          SELECT source,session_id,event_type FROM dw.fact_event
          WHERE event_type IN ('vehicle.requested','vehicle.received','vehicle.parked',
                               'retrieval.requested','vehicle.ready','vehicle.handed_over')
          GROUP BY source,session_id,event_type HAVING count(*)>1
        ) duplicates
    """),
    "parking_facility_mismatch": ("blocking", """
        SELECT count(*) FROM dw.fact_parking p JOIN dw.dim_space s USING(space_id)
        WHERE p.facility_id<>s.facility_id
    """),
    "overlapping_space_holds": ("blocking", """
        SELECT count(*) FROM (
            SELECT assigned_at,
                max(coalesce(released_at,'infinity')) OVER (
                    PARTITION BY space_id ORDER BY assigned_at,assignment_id
                    ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
                ) AS previous_release
            FROM dw.fact_parking WHERE released_at IS DISTINCT FROM assigned_at
        ) a WHERE previous_release>assigned_at
    """),
    "capacity_mismatch": ("warning", """
        SELECT count(*) FROM dw.capacity_metrics
        WHERE observed_at=date_trunc('hour',transaction_timestamp(),'UTC')
        AND nominal<>allocatable+blocked
    """),
    "space_state_mismatch": ("warning", """
        SELECT count(*) FROM public.parking_spaces s
        LEFT JOIN dw.fact_parking p ON p.space_id=s.space_id::uuid AND p.released_at IS NULL
        WHERE s.occupancy_status::text IN ('OCCUPIED','RESERVED') IS DISTINCT FROM (p.assignment_id IS NOT NULL)
           OR (p.assignment_id IS NOT NULL
               AND s.occupancy_status::text IS DISTINCT FROM
                   CASE WHEN p.parked_at IS NULL THEN 'RESERVED' ELSE 'OCCUPIED' END)
    """),
    "operational_session_discrepancy": ("warning", """
        SELECT count(*) FROM (
            SELECT session_id::uuid,business_id::uuid FROM public.valet_sessions WHERE NOT is_synthetic
            EXCEPT SELECT session_id,business_id FROM dw.fact_session WHERE source='operational'
        ) a
    """),
    "retained_sessions_missing_upstream": ("warning", """
        SELECT count(*) FROM dw.fact_session s WHERE source='operational'
        AND NOT EXISTS (SELECT 1 FROM public.valet_sessions v WHERE v.session_id=s.session_id::text)
    """),
}


class QualityFailure(RuntimeError):
    pass


def connect_store(path):
    return sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=20)


def ingest_silver(pg, source, topic, backfill):
    pg.execute("INSERT INTO dw.source_topic(topic) VALUES (%s) ON CONFLICT DO NOTHING", (topic,))
    if pg.execute("SELECT topic FROM dw.source_topic").fetchone()[0] != topic:
        raise QualityFailure("Configured topic differs from warehouse lineage")
    cursor = pg.execute("SELECT silver_rowid,event_id FROM dw.cursor WHERE topic=%s", (topic,)).fetchone()
    if cursor:
        source_row = source.execute("SELECT event_id FROM silver WHERE rowid=? AND topic=?",
                                    (cursor[0], topic)).fetchone()
        if source_row != (str(cursor[1]),):
            raise QualityFailure("Silver cursor lineage changed")
    last = cursor[0] if cursor and not backfill else 0
    count = 0
    while True:
        rows = source.execute("""
            SELECT s.rowid,s.event_id,s.is_synthetic,s.aggregate_id,s.business_id,s.event_type,s.schema_version,
                   s.event_timestamp,s.recorded_at,b.ingested_at,s.topic,s.partition_id,s.kafka_offset
            FROM silver s JOIN bronze b USING(topic,partition_id,kafka_offset)
            WHERE s.rowid>? AND s.topic=? ORDER BY s.rowid LIMIT ?
        """, (last, topic, BATCH_SIZE)).fetchall()
        if not rows:
            return count
        with pg.cursor() as target:
            target.executemany("""
                INSERT INTO dw.fact_event VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (event_id) DO NOTHING
            """, ((row[1], "synthetic" if row[2] else "operational", *row[3:]) for row in rows))
        last, identifier = rows[-1][:2]
        pg.execute("""
            INSERT INTO dw.cursor VALUES (%s,%s,%s)
            ON CONFLICT (topic) DO UPDATE SET silver_rowid=excluded.silver_rowid,event_id=excluded.event_id
            WHERE dw.cursor.silver_rowid<excluded.silver_rowid
        """, (topic,last,identifier))
        count += len(rows)


def reconciliation(pg, silver, topic):
    dispositions = Counter(dict(silver.execute(
        "SELECT disposition,count(*) FROM bronze WHERE topic=? GROUP BY disposition", (topic,)
    )))
    sources = pg.execute("""
        SELECT source,count(*),max(ingested_at),max(occurred_at) FROM dw.fact_event
        WHERE topic=%s GROUP BY source
    """, (topic,)).fetchall()
    silver_count = silver.execute("SELECT count(*) FROM silver WHERE topic=?", (topic,)).fetchone()[0]
    quarantine = silver.execute("SELECT count(*) FROM quarantine WHERE topic=?", (topic,)).fetchone()[0]
    outbox = pg.execute("""
        SELECT count(*) FILTER (WHERE o.published_at IS NULL AND o.failed_at IS NULL),
               count(*) FILTER (WHERE o.failed_at IS NOT NULL),
               count(*) FILTER (WHERE o.published_at IS NOT NULL AND o.kafka_offset IS NULL),
               count(*) FILTER (WHERE o.kafka_topic=%s AND o.kafka_offset IS NOT NULL AND e.event_id IS NULL),
               count(*) FILTER (WHERE o.kafka_topic=%s AND o.kafka_offset IS NOT NULL
                   AND e.event_id IS NULL AND o.published_at < transaction_timestamp()-interval '10 minutes'),
               count(*) FILTER (WHERE o.kafka_topic<>%s AND o.kafka_offset IS NOT NULL),
               count(*) FILTER (WHERE e.event_id IS NOT NULL
                   AND (e.session_id::text<>o.aggregate_id OR e.event_type<>o.event_type))
        FROM public.outbox_events o LEFT JOIN dw.fact_event e ON e.event_id::text=o.event_id
    """, (topic,topic,topic)).fetchone()
    return {
        "bronze": dict(dispositions), "silver": silver_count, "gold_events": sum(row[1] for row in sources),
        "quarantine": quarantine,
        "sources": {source: {"event_count": count, "last_ingested_at": ingested.isoformat(),
                             "latest_occurred_at": occurred.isoformat()}
                    for source,count,ingested,occurred in sources},
        "pending_outbox": outbox[0], "failed_outbox": outbox[1], "legacy_unconfirmed": outbox[2],
        "confirmed_not_in_gold": outbox[3], "confirmed_over_10_minutes_missing": outbox[4],
        "other_topic_receipts": outbox[5], "outbox_identity_mismatch": outbox[6],
    }


def publish(dsn, path, topic, *, backfill=False):
    started = monotonic()
    run_id = uuid4()
    quality = {}
    with psycopg.connect(dsn, autocommit=True, connect_timeout=5) as pg:
        pg.execute("SELECT pg_advisory_lock(%s)", (LOCK_ID,))
        if not pg.execute("SELECT to_regclass('dw.run')").fetchone()[0]:
            with pg.transaction():
                for filename in ("schema.sql", "views.sql"):
                    pg.execute((SQL_DIR / filename).read_text(encoding="utf-8"))
        pg.execute("""
            UPDATE dw.run SET outcome='failed',finished_at=clock_timestamp(),error_type='Interrupted'
            WHERE outcome='running'
        """)
        pg.execute("INSERT INTO dw.run(run_id,outcome) VALUES (%s,'running')", (run_id,))
        try:
            with closing(connect_store(path)) as silver, pg.transaction():
                silver.execute("BEGIN")
                pg.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
                quality = {"dataset": "dw", "topic": topic, "mode": "backfill" if backfill else "incremental",
                           "airflow_run_id": os.environ.get("AIRFLOW_CTX_DAG_RUN_ID")}
                stage = monotonic()
                quality["silver_rows_read"] = ingest_silver(pg, silver, topic, backfill)
                quality["silver_seconds"] = round(monotonic()-stage,3)
                stage = monotonic()
                pg.execute((SQL_DIR / "snapshot.sql").read_text(encoding="utf-8"))
                quality["snapshot_seconds"] = round(monotonic()-stage,3)
                stage = monotonic()
                results = quality["checks"] = {
                    name: {"severity": severity, "count": pg.execute(sql).fetchone()[0]}
                    for name, (severity, sql) in CHECKS.items()
                }
                stats = quality["reconciliation"] = reconciliation(pg, silver, topic)
                results["silver_gold_lineage"] = {"severity": "blocking", "count": int(
                    stats["silver"] != stats["gold_events"]
                    or stats["silver"] != stats["bronze"].get("validated",0)
                    or stats["quarantine"] != stats["bronze"].get("quarantined",0)
                )}
                results["outbox_identity_mismatch"] = {"severity": "blocking", "count": stats["outbox_identity_mismatch"]}
                results["overdue_outbox_receipts"] = {"severity": "warning", "count": stats["confirmed_over_10_minutes_missing"]}
                quality["quality_seconds"] = round(monotonic()-stage,3)
                if any(check["severity"] == "blocking" and check["count"] for check in results.values()):
                    raise QualityFailure("Blocking warehouse quality checks failed")
                quality["duration_seconds"] = round(monotonic()-started,3)
                pg.execute("""
                    UPDATE dw.run SET finished_at=clock_timestamp(),outcome='published',quality=%s WHERE run_id=%s
                """, (Jsonb(quality),run_id))
        except Exception as exc:
            quality["duration_seconds"] = round(monotonic()-started,3)
            pg.execute("""
                UPDATE dw.run SET finished_at=clock_timestamp(), outcome='failed',quality=%s,error_type=%s
                WHERE run_id=%s
            """, (Jsonb(quality),type(exc).__name__,run_id))
            raise RuntimeError(f"Warehouse run {run_id} failed ({type(exc).__name__})") from None
    return {"run_id": str(run_id), **quality}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backfill", action="store_true", help="Re-read the configured canonical topic")
    args = parser.parse_args()
    print(json.dumps(publish(os.environ["OUTBOX_PG_DSN"],
                            os.environ.get("WAREHOUSE_SILVER_PATH", "/stream/events.sqlite"),
                            os.environ["KAFKA_EVENT_TOPIC"], backfill=args.backfill)))


if __name__ == "__main__":
    main()
