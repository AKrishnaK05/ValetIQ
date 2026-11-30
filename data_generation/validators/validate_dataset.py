"""
Dataset Integrity, Relational, Temporal, Physical Overlap & Realism Validator.
"""

from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import numpy as np
import pandas as pd


def validate_all(tables: dict[str, pd.DataFrame], stats_out_path: Path) -> dict:
    errors: list[str] = []

    businesses = tables["businesses"]
    facilities = tables["parking_facilities"]
    links = tables["business_facility_links"]
    spaces = tables["parking_spaces"]
    valets = tables["valet_staff"]
    customers = tables["customers"]
    vehicles = tables["vehicles"]
    sessions = tables["valet_sessions"]
    p_assign = tables["parking_assignments"]
    v_assign = tables["valet_assignments"]
    payments = tables["payments"]
    reviews = tables["reviews"]
    notifications = tables["notification_logs"]
    events = tables["operational_events"]

    # 1. Primary Key Uniqueness
    pk_checks = [
        ("businesses", businesses, "business_id"),
        ("parking_facilities", facilities, "facility_id"),
        ("parking_spaces", spaces, "space_id"),
        ("valet_staff", valets, "valet_id"),
        ("customers", customers, "customer_id"),
        ("vehicles", vehicles, "vehicle_id"),
        ("valet_sessions", sessions, "session_id"),
        ("parking_assignments", p_assign, "assignment_id"),
        ("valet_assignments", v_assign, "assignment_id"),
        ("payments", payments, "payment_id"),
        ("reviews", reviews, "review_id"),
    ]
    for name, df, col in pk_checks:
        if df[col].duplicated().any():
            errors.append(f"Duplicate PK detected in {name}.{col}")

    if reviews["session_id"].duplicated().any():
        errors.append("Duplicate review for same session_id detected")

    # 2. Foreign Key Referential Integrity
    fk_checks = [
        ("vehicles.customer_id", vehicles["customer_id"], customers["customer_id"]),
        ("valet_staff.business_id", valets["business_id"], businesses["business_id"]),
        ("parking_spaces.facility_id", spaces["facility_id"], facilities["facility_id"]),
        ("links.business_id", links["business_id"], businesses["business_id"]),
        ("links.facility_id", links["facility_id"], facilities["facility_id"]),
        ("sessions.customer_id", sessions["customer_id"], customers["customer_id"]),
        ("sessions.vehicle_id", sessions["vehicle_id"], vehicles["vehicle_id"]),
        ("sessions.business_id", sessions["business_id"], businesses["business_id"]),
        ("parking_assignments.session_id", p_assign["session_id"], sessions["session_id"]),
        ("parking_assignments.space_id", p_assign["space_id"], spaces["space_id"]),
        ("valet_assignments.valet_id", v_assign["valet_id"], valets["valet_id"]),
        ("reviews.session_id", reviews["session_id"], sessions["session_id"]),
        ("payments.session_id", payments["session_id"], sessions["session_id"]),
        ("events.session_id", events["session_id"], sessions["session_id"]),
    ]
    for label, child_s, parent_s in fk_checks:
        missing = ~child_s.isin(set(parent_s))
        if missing.any():
            errors.append(f"FK violation in {label}: {int(missing.sum())} orphan rows")

    # 3. Zero Simultaneous Slot Overlap Check (Interval Sweep per space_id)
    overlap_count = 0
    pa_sorted = p_assign.sort_values(["space_id", "assigned_at"])
    prev_space = None
    prev_released = None
    for row in pa_sorted[["space_id", "assigned_at", "released_at"]].itertuples(index=False):
        sp_id, ass_at, rel_at = row
        if sp_id == prev_space and prev_released is not None and ass_at < prev_released:
            overlap_count += 1
        prev_space = sp_id
        prev_released = rel_at
    if overlap_count > 0:
        errors.append(f"Physical slot overlap violation: {overlap_count} overlapping assignments")

    # 4. Chronological Ordering Check on Completed Sessions
    comp = sessions[sessions["session_status"] == "COMPLETED"].copy()
    ts_cols = [
        "request_timestamp",
        "collection_timestamp",
        "parking_timestamp",
        "retrieval_request_timestamp",
        "retrieval_start_timestamp",
        "vehicle_ready_timestamp",
        "handover_timestamp",
    ]
    for c in ts_cols:
        comp[c] = pd.to_datetime(comp[c], format="ISO8601", utc=True)
    bad_order = (
        (comp["request_timestamp"] > comp["collection_timestamp"])
        | (comp["collection_timestamp"] > comp["parking_timestamp"])
        | (comp["parking_timestamp"] > comp["retrieval_request_timestamp"])
        | (comp["retrieval_request_timestamp"] > comp["retrieval_start_timestamp"])
        | (comp["retrieval_start_timestamp"] > comp["vehicle_ready_timestamp"])
        | (comp["vehicle_ready_timestamp"] > comp["handover_timestamp"])
    )
    if bad_order.any():
        errors.append(f"Temporal ordering violation in {int(bad_order.sum())} completed sessions")

    # 5. Realism & Statistical Checks
    merged_rev = reviews.merge(
        comp[["session_id", "total_retrieval_time", "total_parking_duration"]],
        on="session_id",
        how="inner",
    )
    wait_rating_corr = float(merged_rev["total_retrieval_time"].corr(merged_rev["waiting_time_rating"]))

    biz_durations = (
        comp.merge(businesses[["business_id", "business_type"]], on="business_id")
        .groupby("business_type")["total_parking_duration"]
        .median()
        .div(60.0)
        .round(1)
        .to_dict()
    )

    stats = {
        "row_counts": {k: int(len(v)) for k, v in tables.items()},
        "completed_sessions": int(len(comp)),
        "cancelled_sessions": int((sessions["session_status"] == "CANCELLED").sum()),
        "slot_overlaps_detected": int(overlap_count),
        "temporal_violations": int(bad_order.sum()),
        "retrieval_time_vs_wait_rating_corr": round(wait_rating_corr, 4),
        "median_parking_minutes_by_business_type": biz_durations,
        "avg_retrieval_seconds": round(float(comp["total_retrieval_time"].mean()), 1),
        "p95_retrieval_seconds": round(float(comp["total_retrieval_time"].quantile(0.95)), 1),
        "duplicate_events_injected": int(events["is_duplicate_injected"].sum()),
        "late_events_injected": int(events["is_late_arriving"].sum()),
        "validation_passed": len(errors) == 0,
        "errors": errors,
    }

    stats_out_path.parent.mkdir(parents=True, exist_ok=True)
    stats_out_path.write_text(json.dumps(stats, indent=2), encoding="utf-8")
    return stats


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Validate exported ValetIQ parquet datasets.")
    parser.add_argument("--data-dir", default="data/synthetic")
    parser.add_argument("--stats-out", default="data/data_dictionary/dataset_statistics.json")
    args = parser.parse_args()

    d = Path(args.data_dir)
    loaded = {p.stem: pd.read_parquet(p) for p in sorted(d.glob("*.parquet"))}
    result = validate_all(loaded, Path(args.stats_out))
    print(json.dumps(result, indent=2))
    if not result["validation_passed"]:
        raise SystemExit(1)
