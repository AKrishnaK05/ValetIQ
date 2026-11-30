"""
Model 1: Parking Demand Forecasting (30m / 60m / 120m horizons).

Uses strict temporal splits (Train: Months 1-12, Val: 13-15, Test: 16-18)
and benchmarks LightGBM Regressors against a Seasonal Naive (lag-168h) baseline.
"""

from __future__ import annotations

import json
from pathlib import Path
import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, root_mean_squared_error

FEATURES = [
    "hour",
    "day_of_week",
    "is_weekend",
    "month",
    "temp_c",
    "precipitation_mm",
    "traffic_congestion_index",
    "lag_1h",
    "lag_24h",
    "lag_168h",
    "business_type",
    "business_id",
    "weather_condition",
]
CAT_COLS = ["business_type", "business_id", "weather_condition"]


def _wape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    denom = float(np.sum(np.abs(y_true)))
    return float(np.sum(np.abs(y_true - y_pred)) / denom) if denom > 0 else 0.0


def train_demand_models(
    data_path: str = "data/warehouse/gold_hourly_demand",
    artifacts_dir: str = "machine_learning/artifacts",
) -> dict:
    df = pd.read_parquet(data_path)
    df["date_dt"] = pd.to_datetime(df["date_key"])
    df["month"] = df["date_dt"].dt.month

    for c in CAT_COLS:
        df[c] = df[c].astype("category")

    train_df = df[df["date_dt"] < "2026-05-01"].copy()
    val_df = df[(df["date_dt"] >= "2026-05-01") & (df["date_dt"] < "2026-08-01")].copy()
    test_df = df[df["date_dt"] >= "2026-08-01"].copy()

    out_dir = Path(artifacts_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Seasonal Naive Baseline (same hour last week = lag_168h)
    y_test_60 = test_df["target_next_60m"].to_numpy(dtype=float)
    baseline_pred_60 = test_df["lag_168h"].to_numpy(dtype=float)

    y_test_120 = test_df["target_next_120m"].to_numpy(dtype=float)
    baseline_pred_120 = baseline_pred_60 * 2.0

    params = dict(
        n_estimators=220,
        learning_rate=0.06,
        num_leaves=31,
        subsample_for_bin=50000,
        random_state=42,
        n_jobs=-1,
        verbose=-1,
    )

    model_60 = lgb.LGBMRegressor(**params)
    model_60.fit(
        train_df[FEATURES],
        train_df["target_next_60m"],
        eval_set=[(val_df[FEATURES], val_df["target_next_60m"])],
        callbacks=[lgb.early_stopping(25, verbose=False)],
    )
    pred_60 = np.clip(model_60.predict(test_df[FEATURES]), 0.0, None)

    model_120 = lgb.LGBMRegressor(**params)
    model_120.fit(
        train_df[FEATURES],
        train_df["target_next_120m"],
        eval_set=[(val_df[FEATURES], val_df["target_next_120m"])],
        callbacks=[lgb.early_stopping(25, verbose=False)],
    )
    pred_120 = np.clip(model_120.predict(test_df[FEATURES]), 0.0, None)

    # Save artifacts & category mappings
    categories = {c: df[c].cat.categories.tolist() for c in CAT_COLS}
    joblib.dump(
        {"model_60m": model_60, "model_120m": model_120, "features": FEATURES, "categories": categories},
        out_dir / "demand_models.joblib",
    )

    metrics = {
        "train_rows": int(len(train_df)),
        "val_rows": int(len(val_df)),
        "test_rows": int(len(test_df)),
        "horizon_60m": {
            "baseline_seasonal_naive": {
                "mae": round(float(mean_absolute_error(y_test_60, baseline_pred_60)), 4),
                "rmse": round(float(root_mean_squared_error(y_test_60, baseline_pred_60)), 4),
                "wape": round(_wape(y_test_60, baseline_pred_60), 4),
            },
            "lightgbm": {
                "mae": round(float(mean_absolute_error(y_test_60, pred_60)), 4),
                "rmse": round(float(root_mean_squared_error(y_test_60, pred_60)), 4),
                "wape": round(_wape(y_test_60, pred_60), 4),
            },
        },
        "horizon_120m": {
            "baseline_seasonal_naive": {
                "mae": round(float(mean_absolute_error(y_test_120, baseline_pred_120)), 4),
                "rmse": round(float(root_mean_squared_error(y_test_120, baseline_pred_120)), 4),
                "wape": round(_wape(y_test_120, baseline_pred_120), 4),
            },
            "lightgbm": {
                "mae": round(float(mean_absolute_error(y_test_120, pred_120)), 4),
                "rmse": round(float(root_mean_squared_error(y_test_120, pred_120)), 4),
                "wape": round(_wape(y_test_120, pred_120), 4),
            },
        },
    }
    return metrics


if __name__ == "__main__":
    print(json.dumps(train_demand_models(), indent=2))
