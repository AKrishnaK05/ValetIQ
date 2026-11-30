"""
Automated Data Quality Gate for Silver & Gold Warehouse Tables.
"""

from __future__ import annotations

import json
from pathlib import Path
from pyspark.sql import functions as F

from data_engineering.spark.spark_session import get_spark


def run_data_quality_checks(
    silver_dir: str = "data/processed/silver",
    warehouse_dir: str = "data/warehouse",
    report_path: str = "data/warehouse/dq_report.json",
) -> dict:
    spark = get_spark("ValetIQ-DataQualityGate")
    spark.sparkContext.setLogLevel("WARN")

    s_root = Path(silver_dir)
    w_root = Path(warehouse_dir)

    ev = spark.read.parquet(str(s_root / "operational_events"))
    dup_events = ev.groupBy("event_id").count().filter(F.col("count") > 1).count()

    silver_sess = spark.read.parquet(str(s_root / "valet_sessions"))
    fact_sess = spark.read.parquet(str(w_root / "fact_valet_sessions"))
    fact_ret = spark.read.parquet(str(w_root / "fact_retrievals"))
    fact_rev = spark.read.parquet(str(w_root / "fact_reviews"))
    gold_daily = spark.read.parquet(str(w_root / "gold_business_daily_kpis"))

    neg_durations = fact_sess.filter(
        (F.col("total_parking_duration_sec") < 0) | (F.col("total_retrieval_time_sec") < 0)
    ).count()
    null_fks = fact_sess.filter(
        F.col("business_id").isNull() | F.col("customer_id").isNull() | F.col("vehicle_id").isNull()
    ).count()
    dup_reviews = fact_rev.groupBy("session_id").count().filter(F.col("count") > 1).count()

    silver_cnt = silver_sess.count()
    fact_cnt = fact_sess.count()
    reconciliation_match = silver_cnt == fact_cnt

    checks = {
        "silver_events_duplicate_ids": int(dup_events),
        "silver_sessions_count": int(silver_cnt),
        "fact_sessions_count": int(fact_cnt),
        "fact_retrievals_count": int(fact_ret.count()),
        "fact_reviews_count": int(fact_rev.count()),
        "gold_daily_kpi_rows": int(gold_daily.count()),
        "reconciliation_match": bool(reconciliation_match),
        "negative_durations": int(neg_durations),
        "null_fact_foreign_keys": int(null_fks),
        "duplicate_review_sessions": int(dup_reviews),
        "all_checks_passed": (
            dup_events == 0
            and reconciliation_match
            and neg_durations == 0
            and null_fks == 0
            and dup_reviews == 0
        ),
    }

    Path(report_path).parent.mkdir(parents=True, exist_ok=True)
    Path(report_path).write_text(json.dumps(checks, indent=2), encoding="utf-8")
    spark.stop()
    return checks


if __name__ == "__main__":
    res = run_data_quality_checks()
    print(json.dumps(res, indent=2))
    if not res["all_checks_passed"]:
        raise SystemExit(1)
