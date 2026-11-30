"""
Unified ML Training & Optimization Benchmark Runner.
Trains Models 1, 2, and 3, runs controlled peak-surge optimization experiments,
and exports comparative evaluation metrics to `machine_learning/evaluation/evaluation_report.json`.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from machine_learning.demand_forecasting.train import train_demand_models
from machine_learning.departure_prediction.train import train_departure_models
from machine_learning.optimization.parking_optimizer import (
    FacilityPool,
    VehicleRequest,
    allocate_greedy_baseline,
    allocate_mip_optimized,
)
from machine_learning.optimization.valet_dispatcher import (
    RetrievalTask,
    ValetCandidate,
    assign_bipartite_optimized,
    assign_fcfs_baseline,
)
from machine_learning.retrieval_prediction.train import train_retrieval_models


def benchmark_optimizers(seed: int = 42, trials: int = 40) -> dict:
    rng = np.random.default_rng(seed)

    # 1. Parking Allocation Surge Benchmark (16 vehicles across 3 remote facilities)
    greedy_costs, mip_costs = [], []
    greedy_dists, mip_dists = [], []
    for t in range(trials):
        reqs = [
            VehicleRequest(
                session_id=f"s-{t}-{i}",
                vehicle_size=str(rng.choice(["COMPACT", "STANDARD", "LARGE"], p=[0.28, 0.52, 0.20])),
                predicted_short_stay_prob=float(rng.uniform(0.1, 0.95)),
            )
            for i in range(16)
        ]
        facs = [
            FacilityPool("fac-A", 320.0, 60.0, 40, int(rng.integers(30, 36)), {"COMPACT": 2, "STANDARD": 3, "LARGE": 2}),
            FacilityPool("fac-B", 580.0, 40.0, 50, int(rng.integers(20, 32)), {"COMPACT": 4, "STANDARD": 6, "LARGE": 3}),
            FacilityPool("fac-C", 950.0, 25.0, 70, int(rng.integers(10, 25)), {"COMPACT": 6, "STANDARD": 10, "LARGE": 5}),
        ]
        g_res = allocate_greedy_baseline(reqs, facs)
        m_res = allocate_mip_optimized(reqs, facs)
        greedy_costs.append(g_res["total_cost"])
        mip_costs.append(m_res["total_cost"])
        greedy_dists.append(g_res["avg_distance_m"])
        mip_dists.append(m_res["avg_distance_m"])

    # 2. Valet Retrieval Dispatch Surge Benchmark (14 retrieval requests across 5 valets)
    fcfs_eta, bip_eta = [], []
    fcfs_p95, bip_p95 = [], []
    fcfs_std, bip_std = [], []
    for t in range(trials):
        tasks = [
            RetrievalTask(
                session_id=f"r-{t}-{i}",
                facility_id=str(rng.choice(["fac-A", "fac-B", "fac-C"])),
                base_fetch_sec=float(rng.uniform(210.0, 420.0)),
                priority_weight=float(rng.choice([1.0, 1.35], p=[0.8, 0.2])),
            )
            for i in range(14)
        ]
        valets = [
            ValetCandidate(
                valet_id=f"v-{j}",
                current_facility_id=str(rng.choice(["fac-A", "fac-B", None])),
                active_tasks=int(rng.integers(0, 2)),
                speed_multiplier=float(rng.uniform(0.85, 1.15)),
                relocation_sec=float(rng.uniform(110.0, 220.0)),
            )
            for j in range(5)
        ]
        f_res = assign_fcfs_baseline(tasks, valets)
        b_res = assign_bipartite_optimized(tasks, valets)
        fcfs_eta.append(f_res["avg_eta_sec"])
        bip_eta.append(b_res["avg_eta_sec"])
        fcfs_p95.append(f_res["p95_eta_sec"])
        bip_p95.append(b_res["p95_eta_sec"])
        fcfs_std.append(f_res["workload_std"])
        bip_std.append(b_res["workload_std"])

    mean_g_cost = float(np.mean(greedy_costs))
    mean_m_cost = float(np.mean(mip_costs))
    mean_f_eta = float(np.mean(fcfs_eta))
    mean_b_eta = float(np.mean(bip_eta))

    return {
        "parking_allocation": {
            "greedy_avg_batch_cost": round(mean_g_cost, 2),
            "mip_avg_batch_cost": round(mean_m_cost, 2),
            "cost_reduction_pct": round(((mean_g_cost - mean_m_cost) / max(mean_g_cost, 1e-6)) * 100.0, 2),
            "greedy_avg_distance_m": round(float(np.mean(greedy_dists)), 2),
            "mip_avg_distance_m": round(float(np.mean(mip_dists)), 2),
        },
        "valet_assignment": {
            "fcfs_avg_eta_sec": round(mean_f_eta, 2),
            "bipartite_avg_eta_sec": round(mean_b_eta, 2),
            "eta_reduction_pct": round(((mean_f_eta - mean_b_eta) / max(mean_f_eta, 1e-6)) * 100.0, 2),
            "fcfs_p95_eta_sec": round(float(np.mean(fcfs_p95)), 2),
            "bipartite_p95_eta_sec": round(float(np.mean(bip_p95)), 2),
            "fcfs_workload_std": round(float(np.mean(fcfs_std)), 4),
            "bipartite_workload_std": round(float(np.mean(bip_std)), 4),
        },
    }


def main() -> None:
    print("[1/4] Training Demand Forecasting Models...", flush=True)
    demand_metrics = train_demand_models()
    print("[2/4] Training Retrieval-Time Prediction Models...", flush=True)
    retrieval_metrics = train_retrieval_models()
    print("[3/4] Training Customer Departure Prediction Models...", flush=True)
    departure_metrics = train_departure_models()
    print("[4/4] Benchmarking MIP & Bipartite Optimizers vs Baselines...", flush=True)
    opt_metrics = benchmark_optimizers()

    report = {
        "demand_forecasting": demand_metrics,
        "retrieval_prediction": retrieval_metrics,
        "departure_prediction": departure_metrics,
        "optimization": opt_metrics,
    }
    out_path = Path("machine_learning/evaluation/evaluation_report.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
