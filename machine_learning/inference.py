"""
Runtime ML Inference Service with Safe Deterministic Fallbacks.
Never blocks core valet transactions if trained joblib artifacts are absent.
"""

from __future__ import annotations

from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
import joblib
import pandas as pd

ARTIFACTS_ROOT = Path(__file__).resolve().parent / "artifacts"


@lru_cache
def _load_bundle(filename: str) -> dict | None:
    p = ARTIFACTS_ROOT / filename
    if not p.exists():
        return None
    try:
        return joblib.load(p)
    except Exception:
        return None


def _prepare_df(row: dict, features: list[str], categories: dict[str, list]) -> pd.DataFrame:
    df = pd.DataFrame([row])[features]
    for col, cats in categories.items():
        val = df.at[0, col]
        if val not in cats and cats:
            df[col] = cats[0]
        df[col] = pd.Categorical(df[col], categories=cats)
    return df


def predict_demand(payload: dict) -> dict:
    now_iso = datetime.now(timezone.utc).isoformat()
    bundle = _load_bundle("demand_models.joblib")
    if bundle is None:
        base = float(payload.get("lag_168h", 2.0))
        return {
            "expected_30m": round(base * 0.5, 2),
            "expected_60m": round(base, 2),
            "expected_120m": round(base * 2.0, 2),
            "model_source": "deterministic_fallback",
            "predicted_at": now_iso,
        }

    row = {
        "hour": payload["hour"],
        "day_of_week": payload["day_of_week"],
        "is_weekend": int(payload.get("is_weekend", 0)),
        "month": payload.get("month", 6),
        "temp_c": payload.get("temp_c", 28.0),
        "precipitation_mm": payload.get("precipitation_mm", 0.0),
        "traffic_congestion_index": payload.get("traffic_congestion_index", 1.1),
        "lag_1h": payload.get("lag_1h", 1.0),
        "lag_24h": payload.get("lag_24h", 2.0),
        "lag_168h": payload.get("lag_168h", 2.0),
        "business_type": payload.get("business_type", "RESTAURANT"),
        "business_id": payload.get("business_id", ""),
        "weather_condition": payload.get("weather_condition", "CLEAR"),
    }
    X = _prepare_df(row, bundle["features"], bundle["categories"])
    p60 = max(0.0, float(bundle["model_60m"].predict(X)[0]))
    p120 = max(p60, float(bundle["model_120m"].predict(X)[0]))
    return {
        "expected_30m": round(p60 * 0.5, 2),
        "expected_60m": round(p60, 2),
        "expected_120m": round(p120, 2),
        "model_source": "lightgbm_v1",
        "predicted_at": now_iso,
    }


def predict_retrieval_time(payload: dict) -> dict:
    now_iso = datetime.now(timezone.utc).isoformat()
    bundle = _load_bundle("retrieval_models.joblib")
    if bundle is None:
        est = max(2.0, (payload.get("walking_time_sec", 250) + payload.get("driving_time_sec", 90)) / 60.0 + 1.5)
        return {
            "estimated_minutes": round(est, 2),
            "p90_upper_minutes": round(est * 1.45, 2),
            "model_source": "deterministic_fallback",
            "predicted_at": now_iso,
        }

    row = {
        "distance_meters": payload.get("distance_meters", 450),
        "walking_time_sec": payload.get("walking_time_sec", 320),
        "driving_time_sec": payload.get("driving_time_sec", 100),
        "total_valets": payload.get("total_valets", 5),
        "concurrent_retrievals_10m": payload.get("concurrent_retrievals_10m", 1),
        "retrieval_hour": payload.get("retrieval_hour", 20),
        "traffic_congestion_index": payload.get("traffic_congestion_index", 1.15),
        "temp_c": payload.get("temp_c", 28.0),
        "precipitation_mm": payload.get("precipitation_mm", 0.0),
        "is_weekend": int(payload.get("is_weekend", 0)),
        "experience_level": payload.get("experience_level", "MID"),
        "business_type": payload.get("business_type", "RESTAURANT"),
        "weather_condition": payload.get("weather_condition", "CLEAR"),
    }
    X = _prepare_df(row, bundle["features"], bundle["categories"])
    est = max(1.0, float(bundle["point_model"].predict(X)[0]))
    p90 = max(est, float(bundle["p90_model"].predict(X)[0]))
    return {
        "estimated_minutes": round(est, 2),
        "p90_upper_minutes": round(p90, 2),
        "model_source": "lightgbm_quantile_v1",
        "predicted_at": now_iso,
    }


def predict_departure(payload: dict) -> dict:
    now_iso = datetime.now(timezone.utc).isoformat()
    bundle = _load_bundle("departure_models.joblib")
    if bundle is None:
        return {
            "prob_15m": 0.25,
            "prob_30m": 0.45,
            "prob_60m": 0.70,
            "model_source": "deterministic_fallback",
            "predicted_at": now_iso,
        }

    row = {
        "arrival_hour": payload.get("arrival_hour", 19),
        "day_of_week": payload.get("day_of_week", 6),
        "elapsed_min": payload.get("elapsed_min", 60),
        "business_type": payload.get("business_type", "RESTAURANT"),
        "customer_type": payload.get("customer_type", "WALK_IN"),
    }
    X = _prepare_df(row, bundle["features"], bundle["categories"])
    models = bundle["models"]
    return {
        "prob_15m": round(float(models["depart_within_15m"].predict_proba(X)[0, 1]), 4),
        "prob_30m": round(float(models["depart_within_30m"].predict_proba(X)[0, 1]), 4),
        "prob_60m": round(float(models["depart_within_60m"].predict_proba(X)[0, 1]), 4),
        "model_source": "lightgbm_survival_v1",
        "predicted_at": now_iso,
    }
