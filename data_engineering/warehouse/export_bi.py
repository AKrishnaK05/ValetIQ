"""Export one transactionally consistent, operational-only Power BI refresh generation."""
import argparse
import json
import os
from pathlib import Path
from uuid import uuid4

import psycopg

TABLES = {
    "businesses": "SELECT * FROM dw.dim_business ORDER BY business_id",
    "facilities": "SELECT * FROM dw.dim_facility ORDER BY facility_id",
    "sessions": """SELECT * FROM dw.session_metrics WHERE source='operational' ORDER BY session_id""",
    "reviews": "SELECT * FROM dw.review_metrics ORDER BY review_id",
    "workforce": """
        SELECT a.*,s.facility_id, (a.assigned_at AT TIME ZONE 'UTC')::date AS assigned_date,
            extract(epoch FROM a.completed_at-a.started_at) AS task_seconds
        FROM dw.fact_workforce a JOIN dw.fact_session s USING(source,session_id,business_id)
        ORDER BY assignment_id
    """,
    "parking": """
        SELECT *, (assigned_at AT TIME ZONE 'UTC')::date AS assigned_date
        FROM dw.parking_intervals ORDER BY assignment_id
    """,
    "capacity": """
        SELECT *, (observed_at AT TIME ZONE 'UTC')::date AS observation_date
        FROM dw.capacity_metrics ORDER BY observed_at,facility_id
    """,
    "quality": """
        SELECT r.run_id,r.finished_at,r.outcome, c.key AS check_name,
            c.value->>'severity' AS severity, (c.value->>'count')::bigint AS issue_count
        FROM dw.run r CROSS JOIN LATERAL jsonb_each(r.quality->'checks') c
        ORDER BY r.finished_at,c.key
    """,
}


def export(dsn, destination):
    destination.mkdir(parents=True, exist_ok=True)
    generation = str(uuid4())
    directory = destination / generation
    directory.mkdir()
    with psycopg.connect(dsn, connect_timeout=5) as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        db.execute("SET LOCAL TIME ZONE 'UTC'")
        row = db.execute("""
            SELECT run_id,finished_at FROM dw.run WHERE outcome='published'
            ORDER BY finished_at DESC LIMIT 1
        """).fetchone()
        if not row:
            raise RuntimeError("No warehouse publication is available")
        for name, query in TABLES.items():
            with (directory / f"{name}.csv").open("wb") as file, db.cursor() as cursor:
                with cursor.copy(f"COPY ({query}) TO STDOUT WITH (FORMAT CSV, HEADER)") as copy:
                    for block in copy:
                        file.write(block)
    manifest = {"generation": generation, "run_id": str(row[0]), "published_at": row[1].isoformat(),
                "source": "operational", "tables": list(TABLES)}
    pointer = destination / f"{generation}.json"
    pointer.write_text(json.dumps(manifest), encoding="utf-8")
    pointer.replace(destination / "current.json")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(json.dumps(export(os.environ["OUTBOX_PG_DSN"], args.destination)))


if __name__ == "__main__":
    main()
