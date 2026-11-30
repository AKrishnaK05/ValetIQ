"""
Model 3: Customer Departure Prediction (15m / 30m / 60m departure likelihood).

Supports optional proactive reminder timing ONLY (never restricts manual retrieval).
Benchmarks LightGBM Classifiers against empirical (business_type, elapsed_min) rates.
"""

from __future__ import annotations

import json
from pathlib import Path
import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, f1_score, precision_score, recall_score, roc_auc_score

FEATURES = [
    "arrival_hour",
    "day_of_week",
    "elapsed_min",
    "business_type",
    "customer_type",
]
CAT_COLS = ["business_type", "customer_type"]
HORIZONS = ["depart_within_15m", "depart_within_30m", "depart_within_60m"]


def train_departure_models(
    data_path: str = "data/warehouse/gold_departure_features",
    artifacts_dir: str = "machine_learning/artifacts",
) -> dict:
    df = pd.read_parquet(data_path)
    df["date_dt"] = pd.to_datetime(df["date_key"])
    for c in CAT_COLS:
        df[c] = df[c].astype("category")

    train_df = df[df["date_dt"] < "2026-05-01"].copy()
    val_df = df[(df["date_dt"] >= "2026-05-01") & (df["date_dt"] < "2026-08-01")].copy()
    test_df = df[df["date_dt"] >= "2026-08-01"].copy()

    models = {}
    results: dict = {
        "train_rows": int(len(train_df)),
        "val_rows": int(len(val_df)),
        "test_rows": int(len(test_df)),
        "horizons": {},
    }

    for target in HORIZONS:
        # Empirical survival lookup baseline
        emp = (
            train_df.groupby(["business_type", "elapsed_min"], observed=True)[target]
            .mean()
            .rename("base_prob")
            .reset_index()
        )
        base_prob = test_df.merge(emp, on=["business_type", "elapsed_min"], how="left")["base_prob"].fillna(0.2).to_numpy()
        y_test = test_df[target].to_numpy(dtype=int)

        clf = lgb.LGBMClassifier(
            n_estimators=180,
            learning_rate=0.05,
            num_leaves=31,
            class_weight="balanced",
            random_state=42,
            n_jobs=-1,
            verbose=-1,
        )
        clf.fit(
            train_df[FEATURES],
            train_df[target],
            eval_set=[(val_df[FEATURES], val_df[target])],
            callbacks=[lgb.early_stopping(20, verbose=False)],
        )
        prob = clf.predict_proba(test_df[FEATURES])[:, 1]
        pred_bin = (prob >= 0.5).astype(int)
        models[target] = clf

        results["horizons"][target] = {
            "baseline_empirical_roc_auc": round(float(roc_auc_score(y_test, base_prob)), 4),
            "lightgbm": {
                "roc_auc": round(float(roc_auc_score(y_test, prob)), 4),
                "pr_auc": round(float(average_precision_score(y_test, prob)), 4),
                "f1": round(float(f1_score(y_test, pred_bin, zero_division=0)), 4),
                "precision": round(float(precision_score(y_test, pred_bin, zero_division=0)), 4),
                "recall": round(float(recall_score(y_test, pred_bin, zero_division=0)), 4),
            },
        }

    out_dir = Path(artifacts_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    categories = {c: df[c].cat.categories.tolist() for c in CAT_COLS}
    joblib.dump({"models": models, "features": FEATURES, "categories": categories}, out_dir / "departure_models.joblib")
    return results


if __name__ == "__main__":
    print(json.dumps(train_departure_models(), indent=2))
