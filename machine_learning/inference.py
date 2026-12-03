"""Low-cost operational advisory estimators with explicit provenance."""
from datetime import datetime, timezone

from machine_learning.point_in_time import SCHEMA_VERSION

MODEL_VERSION = "rule-1"


def metadata(status, source, reason=None):
    return {"status":status,"model_source":source,"model_version":MODEL_VERSION if status=="available" else None,
            "feature_schema_version":SCHEMA_VERSION,"reason":reason,"predicted_at":datetime.now(timezone.utc)}


def predict_demand(features=None):
    if features is None:
        return {"expected_30m":None,"expected_60m":None,"expected_120m":None,
                **metadata("unavailable","operational","insufficient_published_history")}
    recent = features["recent_hour"]
    return {"expected_30m":recent/2,"expected_60m":recent,"expected_120m":2*recent,
            **metadata("available","operational_rolling_hour")}


def predict_retrieval_time(walking=None, driving=None, *, hypothetical=False):
    available = walking is not None and driving is not None
    return {"estimated_minutes":round((walking*0.75+driving+45)/60,2) if available else None,
            "p90_upper_minutes":None,"prediction_interval":None,
            **metadata("available" if available else "unavailable",
                       "hypothetical_travel_rule" if hypothetical else "operational_travel_rule",
                       None if available else "linked_travel_estimate_unavailable")}


def predict_departure():
    return {"prob_15m":None,"prob_30m":None,"prob_60m":None,
            **metadata("unavailable","operational","no_approved_parked_model")}
