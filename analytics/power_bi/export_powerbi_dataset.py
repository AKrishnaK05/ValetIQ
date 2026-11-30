"""
Power BI Analytical Mart Exporter:
Exports clean star-schema CSVs + ML Forecast & Staffing Recommendation tables
into `analytics/power_bi/datasets/` for zero-friction Power BI Desktop import.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
import joblib
import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from analytics.nlp_feedback_analysis import run_feedback_analytics


def export_all_bi_datasets(
    warehouse_dir: str = "data/warehouse",
    ml_artifacts_dir: str = "machine_learning/artifacts",
    out_dir: str = "analytics/power_bi/datasets",
) -> dict:
    w_root = Path(warehouse_dir)
    o_root = Path(out_dir)
    o_root.mkdir(parents=True, exist_ok=True)

    # 1. Export clean Star Schema Dimensions & Aggregated KPI Tables for Power BI
    star_exports = [
        "dim_business",
        "dim_parking_facility",
        "dim_valet",
        "dim_date",
        "dim_time",
        "gold_business_daily_kpis",
        "fact_valet_sessions",
        "fact_retrievals",
        "fact_reviews",
        "fact_payments",
    ]
    exported_counts: dict[str, int] = {}
    for tbl in star_exports:
        df = pd.read_parquet(w_root / tbl)
        df.to_csv(o_root / f"{tbl}.csv", index=False)
        exported_counts[tbl] = int(len(df))

    # 2. Export Held-Out ML Demand Forecast vs Actual + Recommended Valet Staffing
    demand_df = pd.read_parquet(w_root / "gold_hourly_demand")
    demand_df["date_dt"] = pd.to_datetime(demand_df["date_key"])
    test_demand = demand_df[demand_df["date_dt"] >= "2026-08-01"].copy()
    test_demand["month"] = test_demand["date_dt"].dt.month

    bundle = joblib.load(Path(ml_artifacts_dir) / "demand_models.joblib")
    for col, cats in bundle["categories"].items():
        test_demand[col] = pd.Categorical(test_demand[col], categories=cats)

    test_demand["predicted_next_60m"] = np.clip(bundle["model_60m"].predict(test_demand[bundle["features"]]), 0.0, None).round(2)
    test_demand["predicted_next_120m"] = np.clip(bundle["model_120m"].predict(test_demand[bundle["features"]]), 0.0, None).round(2)
    # Staffing heuristic: ~3.5 handled vehicles per valet per hour -> ceil(pred_60m / 3.5), min 1 during open hours
    test_demand["recommended_valets"] = np.maximum(1, np.ceil(test_demand["predicted_next_60m"] / 3.5)).astype(int)

    forecast_cols = [
        "business_id",
        "business_type",
        "date_key",
        "hour",
        "is_weekend",
        "weather_condition",
        "target_next_60m",
        "predicted_next_60m",
        "target_next_120m",
        "predicted_next_120m",
        "recommended_valets",
    ]
    test_demand[forecast_cols].to_csv(o_root / "bi_ml_demand_forecasts.csv", index=False)
    exported_counts["bi_ml_demand_forecasts"] = int(len(test_demand))

    # 3. Run NLP Customer Feedback Analytics
    nlp_summary = run_feedback_analytics(warehouse_dir, out_dir)

    summary = {"exported_csv_rows": exported_counts, "nlp_summary": nlp_summary}
    (o_root / "bi_export_manifest.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    out = export_all_bi_datasets()
    print(json.dumps({"exported_csv_rows": out["exported_csv_rows"], "nlp_avg_rating": out["nlp_summary"]["overall_avg_rating"]}, indent=2))
