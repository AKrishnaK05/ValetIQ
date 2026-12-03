"""
Intelligent Parking Allocation Optimization:
- Greedy Baseline: Sequential nearest-compatible facility assignment
- MIP Optimizer (SciPy HiGHS): Jointly minimizes distance, parking cost,
  occupancy congestion pressure, and departure-horizon mismatch across a batch
  of incoming vehicles while respecting capacity and size-compatibility constraints.
"""

from __future__ import annotations

from dataclasses import dataclass
import numpy as np


SIZE_ORDER = {"COMPACT": 0, "STANDARD": 1, "LARGE": 2}


def milp(**options):
    from scipy.optimize import milp as solve
    return solve(**options)


@dataclass
class VehicleRequest:
    session_id: str
    vehicle_size: str
    predicted_short_stay_prob: float = 0.5  # From Model 3 (high -> prefer closer lot)


@dataclass
class FacilityPool:
    facility_id: str
    distance_meters: float
    hourly_cost: float
    capacity: int
    current_occupied: int
    free_by_size: dict[str, int]  # e.g. {"COMPACT": 4, "STANDARD": 10, "LARGE": 3}


def _compatible_tiers(veh_size: str) -> list[str]:
    v_rank = SIZE_ORDER.get(veh_size, 1)
    return [t for t, r in SIZE_ORDER.items() if r >= v_rank]


def _pair_cost(req: VehicleRequest, fac: FacilityPool, tier: str) -> float:
    occ_ratio = fac.current_occupied / max(fac.capacity, 1)
    congestion_pen = 650.0 * max(0.0, occ_ratio - 0.80)
    size_waste_pen = 35.0 * max(0, SIZE_ORDER[tier] - SIZE_ORDER.get(req.vehicle_size, 1))
    # Short-stay vehicles get higher penalty for distant lots; long-stay tolerate distance for lower cost
    stay_dist_weight = 0.7 + 0.8 * req.predicted_short_stay_prob
    return float(
        stay_dist_weight * fac.distance_meters
        + 2.8 * fac.hourly_cost
        + congestion_pen
        + size_waste_pen
    )


def allocate_greedy_baseline(
    requests: list[VehicleRequest],
    facilities: list[FacilityPool],
    *,
    strict: bool = False,
) -> dict:
    # Copy mutable capacities
    free = {f.facility_id: dict(f.free_by_size) for f in facilities}
    occ = {f.facility_id: f.current_occupied for f in facilities}
    fac_map = {f.facility_id: f for f in facilities}

    assignments = []
    total_cost = 0.0
    total_distance = 0.0

    for req in requests:
        best = None
        for fac in sorted(facilities, key=lambda x: x.distance_meters):
            if strict and occ[fac.facility_id] >= fac.capacity:
                continue
            for tier in _compatible_tiers(req.vehicle_size):
                if free[fac.facility_id].get(tier, 0) > 0:
                    cost = _pair_cost(
                        req,
                        FacilityPool(
                            fac.facility_id,
                            fac.distance_meters,
                            fac.hourly_cost,
                            fac.capacity,
                            occ[fac.facility_id],
                            free[fac.facility_id],
                        ),
                        tier,
                    )
                    best = (fac.facility_id, tier, cost)
                    break
            if best is not None:
                break

        if best is None:
            assignments.append({"session_id": req.session_id, "facility_id": None, "tier": None, "cost": None})
        else:
            f_id, tier, cost = best
            free[f_id][tier] -= 1
            occ[f_id] += 1
            total_cost += cost
            total_distance += fac_map[f_id].distance_meters
            assignments.append({"session_id": req.session_id, "facility_id": f_id, "tier": tier, "cost": round(cost, 2)})

    assigned_cnt = sum(1 for a in assignments if a["facility_id"] is not None)
    return {
        "method": "GREEDY_BASELINE",
        "assigned_count": assigned_cnt,
        "total_cost": round(total_cost, 2),
        "avg_distance_m": round(total_distance / max(assigned_cnt, 1), 2),
        "assignments": assignments,
    }


def allocate_mip_optimized(
    requests: list[VehicleRequest],
    facilities: list[FacilityPool],
    *,
    strict: bool = False,
) -> dict:
    """
    Exact Mixed-Integer Linear Program assigning all incoming vehicles jointly
    across (facility, size_tier) capacity pools.
    """
    if not requests or not facilities:
        return allocate_greedy_baseline(requests, facilities, strict=strict)

    # Decision variables x_{i, f, t} in {0, 1} for compatible triples
    vars_meta: list[tuple[int, int, str, float]] = []  # (req_idx, fac_idx, tier, cost)
    for i, req in enumerate(requests):
        for f_idx, fac in enumerate(facilities):
            for tier in _compatible_tiers(req.vehicle_size):
                if fac.free_by_size.get(tier, 0) > 0:
                    c = _pair_cost(req, fac, tier)
                    vars_meta.append((i, f_idx, tier, c))

    if not vars_meta:
        return allocate_greedy_baseline(requests, facilities, strict=strict)

    n_vars = len(vars_meta)
    c_vec = np.array([v[3] for v in vars_meta], dtype=float)
    # Maximize assigned vehicles first, then minimize cost (big-M reward per assigned car)
    big_m = float(np.max(c_vec) * (len(requests)+1) + 1 if strict else np.max(c_vec)*2+10000)
    obj = c_vec - big_m

    rows_A = []
    lb = []
    ub = []

    # Constraint 1: Each vehicle assigned to at most 1 (facility, tier)
    for i in range(len(requests)):
        row = np.zeros(n_vars, dtype=float)
        for idx, meta in enumerate(vars_meta):
            if meta[0] == i:
                row[idx] = 1.0
        if np.any(row):
            rows_A.append(row)
            lb.append(0.0)
            ub.append(1.0)

    # Constraint 2: Do not exceed free spaces per (facility, tier)
    for f_idx, fac in enumerate(facilities):
        if strict:
            row = np.array([float(meta[1] == f_idx) for meta in vars_meta])
            if row.any():
                rows_A.append(row)
                lb.append(0.0)
                ub.append(float(max(0,fac.capacity-fac.current_occupied)))
        for tier, cap in fac.free_by_size.items():
            if cap <= 0:
                continue
            row = np.zeros(n_vars, dtype=float)
            for idx, meta in enumerate(vars_meta):
                if meta[1] == f_idx and meta[2] == tier:
                    row[idx] = 1.0
            if np.any(row):
                rows_A.append(row)
                lb.append(0.0)
                ub.append(float(cap))

    A = np.vstack(rows_A)
    try:
        from scipy.optimize import Bounds, LinearConstraint

        res = milp(c=obj, integrality=np.ones(n_vars, dtype=int), bounds=Bounds(0, 1),
                   constraints=LinearConstraint(A, lb, ub),
                   options={"time_limit": 0.15} if strict else None)
    except (ValueError, RuntimeError, ImportError):
        if not strict:
            raise
        return {**allocate_greedy_baseline(requests,facilities,strict=True),"fallback_reason":"solver_unavailable"}
    if not res.success:
        fallback = allocate_greedy_baseline(requests, facilities, strict=strict)
        return {**fallback,"fallback_reason":"solver_timeout_or_infeasible"} if strict else fallback

    chosen_by_req: dict[int, dict] = {}
    total_cost = 0.0
    total_distance = 0.0
    for idx, val in enumerate(res.x):
        if val > 0.5:
            i, f_idx, tier, cost = vars_meta[idx]
            fac = facilities[f_idx]
            total_cost += cost
            total_distance += fac.distance_meters
            chosen_by_req[i] = {
                "session_id": requests[i].session_id,
                "facility_id": fac.facility_id,
                "tier": tier,
                "cost": round(cost, 2),
            }

    assignments = [
        chosen_by_req.get(i, {"session_id": req.session_id, "facility_id": None, "tier": None, "cost": None})
        for i, req in enumerate(requests)
    ]
    assigned_cnt = len(chosen_by_req)
    return {
        "method": "MIP_OPTIMIZED",
        "assigned_count": assigned_cnt,
        "total_cost": round(total_cost, 2),
        "avg_distance_m": round(total_distance / max(assigned_cnt, 1), 2),
        "assignments": assignments,
    }
