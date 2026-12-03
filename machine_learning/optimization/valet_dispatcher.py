"""
Intelligent Valet Assignment Engine:
- Baseline: First-Come-First-Served (FCFS) + nearest available valet
- Optimized: Rolling-horizon Bipartite Min-Cost Assignment (Hungarian algorithm)
  jointly minimizing total retrieval ETA and progressive workload imbalance across valets.
"""

from __future__ import annotations

from dataclasses import dataclass
import numpy as np


@dataclass
class RetrievalTask:
    session_id: str
    facility_id: str
    base_fetch_sec: float
    priority_weight: float = 1.0  # >1.0 for VIP or long-waiting customers


@dataclass
class ValetCandidate:
    valet_id: str
    current_facility_id: str | None
    active_tasks: int
    speed_multiplier: float = 1.0
    relocation_sec: float = 120.0  # Time if valet is at business/another facility


def _task_eta_sec(task: RetrievalTask, valet: ValetCandidate, slot_index: int) -> float:
    same_fac = valet.current_facility_id == task.facility_id and slot_index == 0
    walk_overhead = 25.0 if same_fac else valet.relocation_sec
    queue_delay = (valet.active_tasks + slot_index) * (task.base_fetch_sec * 0.75)
    return float((walk_overhead + task.base_fetch_sec * valet.speed_multiplier + queue_delay))


def assign_fcfs_baseline(
    tasks: list[RetrievalTask],
    valets: list[ValetCandidate],
    *,
    capacity: int | None = None,
) -> dict:
    loads = {v.valet_id: v.active_tasks for v in valets}
    loc = {v.valet_id: v.current_facility_id for v in valets}

    assignments = []
    etas = []

    for task in tasks:
        eligible = [v for v in valets if capacity is None or loads[v.valet_id]<capacity]
        if not eligible:
            break
        # FCFS picks valet with lowest current load (breaking ties by same facility)
        chosen = min(
            eligible,
            key=lambda v: (loads[v.valet_id], 0 if loc[v.valet_id] == task.facility_id else 1, v.speed_multiplier),
        )
        slot_idx = loads[chosen.valet_id] - chosen.active_tasks
        eta = _task_eta_sec(task, chosen, slot_idx)
        loads[chosen.valet_id] += 1
        loc[chosen.valet_id] = None  # Returned to business entrance
        etas.append(eta)
        assignments.append({"session_id": task.session_id, "valet_id": chosen.valet_id, "estimated_eta_sec": round(eta, 1)})

    load_vals = np.array(list(loads.values()), dtype=float)
    return {
        "method": "FCFS_BASELINE",
        "avg_eta_sec": round(float(np.mean(etas)) if etas else 0.0, 2),
        "p95_eta_sec": round(float(np.percentile(etas, 95)) if etas else 0.0, 2),
        "workload_std": round(float(np.std(load_vals)) if len(load_vals) else 0.0, 4),
        "assignments": assignments,
    }


def assign_bipartite_optimized(
    tasks: list[RetrievalTask],
    valets: list[ValetCandidate],
    max_slots_per_valet: int = 4,
    imbalance_penalty: float = 95.0,
    *,
    capacity: int | None = None,
) -> dict:
    """
    Expands each valet into progressive workload slots (k = 0..K-1) with convex
    load-balancing penalty, then solves exact minimum-cost bipartite matching.
    """
    if not tasks or not valets:
        return {"method": "BIPARTITE_OPTIMIZED", "avg_eta_sec": 0.0, "p95_eta_sec": 0.0, "workload_std": 0.0, "assignments": []}

    needed_slots = max(max_slots_per_valet, (len(tasks) // max(len(valets), 1)) + 2)
    slot_pool: list[tuple[ValetCandidate, int]] = []
    for v in valets:
        slots = needed_slots if capacity is None else max(0,capacity-v.active_tasks)
        for k in range(slots):
            slot_pool.append((v, k))

    cost_matrix = np.zeros((len(tasks), len(slot_pool)), dtype=float)
    eta_matrix = np.zeros((len(tasks), len(slot_pool)), dtype=float)

    for i, task in enumerate(tasks):
        for j, (v, k) in enumerate(slot_pool):
            eta = _task_eta_sec(task, v, k)
            total_load_after = v.active_tasks + k + 1
            fairness_pen = imbalance_penalty * (total_load_after ** 1.5)
            eta_matrix[i, j] = eta
            cost_matrix[i, j] = task.priority_weight * eta + fairness_pen

    try:
        from scipy.optimize import linear_sum_assignment

        row_ind, col_ind = linear_sum_assignment(cost_matrix)
    except (ImportError, ValueError, RuntimeError):
        if capacity is None:
            raise
        return {**assign_fcfs_baseline(tasks,valets,capacity=capacity),"fallback_reason":"solver_unavailable"}
    loads = {v.valet_id: v.active_tasks for v in valets}
    assignments = []
    etas = []

    for i, j in zip(row_ind, col_ind):
        v, _ = slot_pool[j]
        eta = float(eta_matrix[i, j])
        loads[v.valet_id] += 1
        etas.append(eta)
        assignments.append({"session_id": tasks[i].session_id, "valet_id": v.valet_id, "estimated_eta_sec": round(eta, 1)})

    load_vals = np.array(list(loads.values()), dtype=float)
    return {
        "method": "BIPARTITE_OPTIMIZED",
        "avg_eta_sec": round(float(np.mean(etas)) if etas else 0.0, 2),
        "p95_eta_sec": round(float(np.percentile(etas, 95)) if etas else 0.0, 2),
        "workload_std": round(float(np.std(load_vals)) if len(load_vals) else 0.0, 4),
        "assignments": assignments,
    }
