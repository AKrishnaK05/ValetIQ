"""Tests for ML Inference Endpoints & MIP / Bipartite Optimization APIs."""

from __future__ import annotations

import pytest
from .conftest import login_as


@pytest.mark.anyio
async def test_ml_prediction_and_optimization_endpoints(test_env):
    client = test_env["client"]
    admin_token = await login_as(client, "admina@valetiq.com", "Admin@123")
    headers = {"Authorization": f"Bearer {admin_token}"}

    # 1. Demand forecast endpoint
    dem = await client.post(
        "/api/v1/ml/predict/demand",
        json={"business_id": test_env["biz_a_id"], "business_type": "RESTAURANT", "hour": 20, "day_of_week": 6, "is_weekend": True},
        headers=headers,
    )
    assert dem.status_code == 200, dem.text
    assert dem.json()["expected_60m"] is None
    assert dem.json()["reason"] == "insufficient_published_history"
    assert "predicted_at" in dem.json()

    # 2. Retrieval ETA prediction endpoint
    ret = await client.post(
        "/api/v1/ml/predict/retrieval-time",
        json={"distance_meters": 550, "walking_time_sec": 400, "driving_time_sec": 120, "concurrent_retrievals_10m": 3},
        headers=headers,
    )
    assert ret.status_code == 200, ret.text
    assert ret.json()["estimated_minutes"] == 7.75
    assert ret.json()["p90_upper_minutes"] is None
    assert ret.json()["model_source"] == "hypothetical_travel_rule"

    # 3. Departure likelihood prediction endpoint
    dep = await client.post(
        "/api/v1/ml/predict/departure",
        json={"business_type": "RESTAURANT", "customer_type": "REPEAT", "arrival_hour": 20, "day_of_week": 6, "elapsed_min": 90},
        headers=headers,
    )
    assert dep.status_code == 200, dep.text
    assert dep.json()["prob_30m"] is None
    assert dep.json()["reason"] == "no_approved_parked_model"
    status = await client.get("/api/v1/ml/status",headers=headers)
    assert status.json()["trained_model_status"] == "research_only"
    assert "process_observations" not in status.json()

    # 4. MIP vs Greedy Parking Allocation Optimization
    p_opt = await client.post(
        "/api/v1/optimize/parking-allocation",
        json={
            "requests": [
                {"session_id": "s1", "vehicle_size": "COMPACT", "predicted_short_stay_prob": 0.9},
                {"session_id": "s2", "vehicle_size": "STANDARD", "predicted_short_stay_prob": 0.1},
                {"session_id": "s3", "vehicle_size": "LARGE", "predicted_short_stay_prob": 0.7},
            ],
            "facilities": [
                {"facility_id": "fac-1", "distance_meters": 300, "hourly_cost": 60, "capacity": 10, "current_occupied": 8, "free_by_size": {"COMPACT": 1, "STANDARD": 1, "LARGE": 0}},
                {"facility_id": "fac-2", "distance_meters": 700, "hourly_cost": 30, "capacity": 20, "current_occupied": 5, "free_by_size": {"COMPACT": 5, "STANDARD": 5, "LARGE": 5}},
            ],
        },
        headers=headers,
    )
    assert p_opt.status_code == 200, p_opt.text
    assert p_opt.json()["optimized"]["assigned_count"] == 3
    assert p_opt.json()["optimized"]["total_cost"] <= p_opt.json()["baseline"]["total_cost"]

    # 5. Bipartite vs FCFS Valet Assignment Optimization
    v_opt = await client.post(
        "/api/v1/optimize/valet-assignment",
        json={
            "tasks": [
                {"session_id": "r1", "facility_id": "fac-1", "base_fetch_sec": 240, "priority_weight": 1.3},
                {"session_id": "r2", "facility_id": "fac-2", "base_fetch_sec": 320, "priority_weight": 1.0},
                {"session_id": "r3", "facility_id": "fac-1", "base_fetch_sec": 250, "priority_weight": 1.0},
            ],
            "valets": [
                {"valet_id": "v1", "current_facility_id": "fac-2", "active_tasks": 0, "speed_multiplier": 0.9},
                {"valet_id": "v2", "current_facility_id": "fac-1", "active_tasks": 0, "speed_multiplier": 1.0},
            ],
        },
        headers=headers,
    )
    assert v_opt.status_code == 200, v_opt.text
    assert len(v_opt.json()["optimized"]["assignments"]) == 3

    scoped = await client.get("/api/v1/optimize/shadow",headers=headers)
    assert scoped.status_code == 200, scoped.text
    assert scoped.json()["advisory_only"]
    forbidden = await client.get("/api/v1/optimize/shadow?business_id=another-business",headers=headers)
    assert forbidden.status_code == 403
