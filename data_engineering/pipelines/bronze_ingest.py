"""
Bronze Layer Ingestion (PySpark):
Ingests raw synthetic/operational Parquet tables into `data/raw/bronze/`
adding ingestion lineage metadata (`_bronze_ingested_at`, `_source_system`).
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from pyspark.sql import functions as F

from data_engineering.spark.spark_session import get_spark

TABLES = [
    "businesses",
    "parking_facilities",
    "business_facility_links",
    "parking_spaces",
    "valet_staff",
    "customers",
    "vehicles",
    "weather_daily",
    "valet_sessions",
    "parking_assignments",
    "valet_assignments",
    "payments",
    "notification_logs",
    "reviews",
    "operational_events",
]


def run_bronze_ingest(
    source_dir: str = "data/synthetic",
    bronze_dir: str = "data/raw/bronze",
) -> dict[str, int]:
    spark = get_spark("ValetIQ-BronzeIngest")
    spark.sparkContext.setLogLevel("WARN")
    ingested_at = datetime.now(timezone.utc).isoformat()
    counts: dict[str, int] = {}

    src_root = Path(source_dir)
    out_root = Path(bronze_dir)
    out_root.mkdir(parents=True, exist_ok=True)

    for tbl in TABLES:
        src_path = src_root / f"{tbl}.parquet"
        if not src_path.exists():
            continue
        df = spark.read.parquet(str(src_path))
        bronze_df = df.withColumn("_bronze_ingested_at", F.lit(ingested_at)).withColumn(
            "_source_batch", F.lit(source_dir)
        )
        out_path = str(out_root / tbl)
        bronze_df.write.mode("overwrite").parquet(out_path)
        counts[tbl] = bronze_df.count()
        print(f"  [Bronze] {tbl}: {counts[tbl]:,} rows")

    spark.stop()
    return counts


if __name__ == "__main__":
    run_bronze_ingest()
