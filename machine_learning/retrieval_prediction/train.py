"""
Model 2: Vehicle Retrieval-Time Prediction (Point ETA + P90 Uncertainty Bound).

Strict temporal split; benchmarks LightGBM point + quantile models against
historical (business_id, facility_id) mean baseline.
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
    "distance_meters",
    "walking_time_sec",
    "driving_time_sec",
    "total_valets",
    "concurrent_retrievals_10m",
    "retrieval_hour",
    "traffic_congestion_index",
    "temp_c",
    "precipitation_mm",
    "is_weekend",
    "experience_level",
    "business_type",
    "weather_condition",
]
CAT_COLS = ["experience_level", "business_type", "weather_condition"]


def train_retrieval_models(
    data_path: str = "data/warehouse/gold_retrieval_features",
    artifacts_dir: str = "machine_learning/artifacts",
) -> dict:
    df = pd.read_parquet(data_path)
    df["date_dt"] = pd.to_datetime(df["date_key"])
    df["is_weekend"] = df["is_weekend"].astype(int)
    for c in CAT_COLS:
        df[c] = df[c].astype("category")

    train_df = df[df["date_dt"] < "2026-05-01"].copy()
    val_df = df[(df["date_dt"] >= "2026-05-01") & (df["date_dt"] < "2026-08-01")].copy()
    test_df = df[df["date_dt"] >= "2026-08-01"].copy()

    # Baseline: historical (business_id, facility_id) mean
    pair_means = (
        train_df.groupby(["business_id", "facility_id"], observed=True)["retrieval_duration_min"]
        .mean()
        .rename("base_pred")
        .reset_index()
    )
    global_mean = float(train_df["retrieval_duration_min"].mean())
    test_base = test_df.merge(pair_means, on=["business_id", "facility_id"], how="left")["base_pred"].fillna(global_mean).to_numpy()
    y_test = test_df["retrieval_duration_min"].to_numpy(dtype=float)

    point_model = lgb.LGBMRegressor(
        n_estimators=260,
        learning_rate=0.05,
        num_leaves=31,
        random_state=42,
        n_jobs=-1,
        verbose=-1,
    )
    point_model.fit(
        train_df[FEATURES],
        train_df["retrieval_duration_min"],
        eval_set=[(val_df[FEATURES], val_df["retrieval_duration_min"])],
        callbacks=[lgb.early_stopping(25, verbose=False)],
    )
    pred_point = np.clip(point_model.predict(test_df[FEATURES]), 1.0, None)

    p90_model = lgb.LGBMRegressor(
        objective="quantile",
        alpha=0.90,
        n_estimators=220,
        learning_rate=0.05,
        num_leaves=31,
        random_state=42,
        n_jobs=-1,
        verbose=-1,
    )
    p90_model.fit(
        train_df[FEATURES],
        train_df["retrieval_duration_min"],
        eval_set=[(val_df[FEATURES], val_df["retrieval_duration_min"])],
        callbacks=[lgb.early_stopping(25, verbose=False)],
    )
    pred_p90 = np.clip(p90_model.predict(test_df[FEATURES]), 1.5, None)
    residuals = y_test - pred_point

    out_dir = Path(artifacts_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    categories = {c: df[c].cat.categories.tolist() for c in CAT_COLS}
    joblib.dump(
        {"point_model": point_model, "p90_model": p90_model, "features": FEATURES, "categories": categories},
        out_dir / "retrieval_models.joblib",
    )

    return {
        "train_rows": int(len(train_df)),
        "val_rows": int(len(val_df)),
        "test_rows": int(len(test_df)),
        "baseline_facility_mean": {
            "mae_min": round(float(mean_absolute_error(y_test, test_base)), 4),
            "rmse_min": round(float(root_mean_squared_error(y_test, test_base)), 4),
        },
        "lightgbm": {
            "mae_min": round(float(mean_absolute_error(y_test, pred_point)), 4),
            "rmse_min": round(float(root_mean_squared_error(y_test, pred_point)), 4),
            "p90_empirical_coverage": round(float(np.mean(y_test <= pred_p90)), 4),
            "residual_mean_min": round(float(np.mean(residuals)), 4),
            "residual_std_min": round(float(np.std(residuals)), 4),
        },
    }


if __name__ == "__main__":
    print(json.dumps(train_retrieval_models(), indent=2))
