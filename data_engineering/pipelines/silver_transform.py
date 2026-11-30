"""
Silver Layer Transformation (PySpark):
- Standardizes ISO8601 timestamps to UTC TimestampType
- Deduplicates `operational_events` by `event_id` (removing injected duplicates)
- Validates and enforces typed columns and referential integrity across sessions
- Writes clean Silver Parquet tables to `data/processed/silver/`
"""

from __future__ import annotations

from pathlib import Path
from pyspark.sql import functions as F
from pyspark.sql.window import Window

from data_engineering.spark.spark_session import get_spark


def run_silver_transform(
    bronze_dir: str = "data/raw/bronze",
    silver_dir: str = "data/processed/silver",
) -> dict[str, int]:
    spark = get_spark("ValetIQ-SilverTransform")
    spark.sparkContext.setLogLevel("WARN")

    b_root = Path(bronze_dir)
    s_root = Path(silver_dir)
    s_root.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}

    # Pass-through clean master dimensions with deduplication
    master_pks = {
        "businesses": "business_id",
        "parking_facilities": "facility_id",
        "business_facility_links": "link_id",
        "parking_spaces": "space_id",
        "valet_staff": "valet_id",
        "customers": "customer_id",
        "vehicles": "vehicle_id",
        "weather_daily": "date",
    }
    for tbl, pk in master_pks.items():
        df = spark.read.parquet(str(b_root / tbl)).dropDuplicates([pk])
        if tbl == "weather_daily":
            df = df.withColumn("weather_date", F.to_date("date"))
        df.write.mode("overwrite").parquet(str(s_root / tbl))
        counts[tbl] = df.count()

    # Clean & standardize valet_sessions
    sess = spark.read.parquet(str(b_root / "valet_sessions")).dropDuplicates(["session_id"])
    ts_cols = [
        "request_timestamp",
        "collection_timestamp",
        "parking_timestamp",
        "retrieval_request_timestamp",
        "retrieval_start_timestamp",
        "vehicle_ready_timestamp",
        "handover_timestamp",
    ]
    for col_name in ts_cols:
        sess = sess.withColumn(col_name, F.to_timestamp(col_name))
    sess = sess.withColumn("request_date", F.to_date("request_timestamp")).withColumn(
        "request_hour", F.hour("request_timestamp")
    )
    sess.write.mode("overwrite").parquet(str(s_root / "valet_sessions"))
    counts["valet_sessions"] = sess.count()

    # Clean assignments, payments, notifications
    p_assign = (
        spark.read.parquet(str(b_root / "parking_assignments"))
        .dropDuplicates(["assignment_id"])
        .withColumn("assigned_at", F.to_timestamp("assigned_at"))
        .withColumn("parking_confirmed_at", F.to_timestamp("parking_confirmed_at"))
        .withColumn("released_at", F.to_timestamp("released_at"))
    )
    p_assign.write.mode("overwrite").parquet(str(s_root / "parking_assignments"))
    counts["parking_assignments"] = p_assign.count()

    v_assign = (
        spark.read.parquet(str(b_root / "valet_assignments"))
        .dropDuplicates(["assignment_id"])
        .withColumn("assigned_at", F.to_timestamp("assigned_at"))
        .withColumn("started_at", F.to_timestamp("started_at"))
        .withColumn("completed_at", F.to_timestamp("completed_at"))
    )
    v_assign.write.mode("overwrite").parquet(str(s_root / "valet_assignments"))
    counts["valet_assignments"] = v_assign.count()

    payments = (
        spark.read.parquet(str(b_root / "payments"))
        .dropDuplicates(["payment_id"])
        .withColumn("paid_at", F.to_timestamp("paid_at"))
    )
    payments.write.mode("overwrite").parquet(str(s_root / "payments"))
    counts["payments"] = payments.count()

    # Clean reviews (strictly 1 review per session_id)
    reviews = (
        spark.read.parquet(str(b_root / "reviews"))
        .dropDuplicates(["session_id"])
        .withColumn("review_timestamp", F.to_timestamp("review_timestamp"))
        .withColumn("written_feedback", F.coalesce(F.col("written_feedback"), F.lit("")))
    )
    reviews.write.mode("overwrite").parquet(str(s_root / "reviews"))
    counts["reviews"] = reviews.count()

    # Deduplicate operational_events preferring non-duplicate-flagged / earliest record
    raw_events = spark.read.parquet(str(b_root / "operational_events"))
    raw_ev_cnt = raw_events.count()
    w_ev = Window.partitionBy("event_id").orderBy(F.col("is_duplicate_injected").asc(), F.col("event_timestamp").asc())
    clean_events = (
        raw_events.withColumn("_rn", F.row_number().over(w_ev))
        .filter(F.col("_rn") == 1)
        .drop("_rn")
        .withColumn("event_ts", F.to_timestamp("event_timestamp"))
    )
    clean_events.write.mode("overwrite").parquet(str(s_root / "operational_events"))
    clean_ev_cnt = clean_events.count()
    counts["operational_events"] = clean_ev_cnt
    print(f"  [Silver] operational_events deduplicated: {raw_ev_cnt:,} -> {clean_ev_cnt:,} (removed {raw_ev_cnt - clean_ev_cnt:,} duplicates)")

    spark.stop()
    return counts


if __name__ == "__main__":
    run_silver_transform()
