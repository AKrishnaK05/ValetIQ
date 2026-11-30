"""
Chronological Discrete-Event Operational Simulator for ValetIQ.

Simulates 12-18 months of valet operations across multiple businesses and shared
remote parking facilities while strictly enforcing:
1. Zero overlapping parking space occupancy (interval-locked via min-heap).
2. Realistic valet shift & concurrency queueing effects on retrieval duration.
3. Business-type temporal arrival curves, stay durations, and event-venue spikes.
4. Early customer retrieval vs. configurable reminders (cancelled on early retrieval).
"""

from __future__ import annotations

from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
import heapq
import json
import random
import uuid
import numpy as np
import pandas as pd

from .public_calibration import (
    DOW_MULTIPLIERS,
    HOURLY_ARRIVAL_PROFILES,
    STAY_DURATION_PARAMS,
)


COMPATIBLE_TIERS = {
    "COMPACT": ("COMPACT", "STANDARD", "LARGE"),
    "STANDARD": ("STANDARD", "LARGE"),
    "LARGE": ("LARGE",),
}


def _uuid(py_rng: random.Random) -> str:
    return str(uuid.UUID(int=py_rng.getrandbits(128), version=4))


def _iso(epoch_sec: float) -> str:
    return datetime.fromtimestamp(epoch_sec, tz=timezone.utc).isoformat()


def run_simulation(
    businesses_df: pd.DataFrame,
    facilities_df: pd.DataFrame,
    links_df: pd.DataFrame,
    spaces_df: pd.DataFrame,
    valets_df: pd.DataFrame,
    customers_df: pd.DataFrame,
    vehicles_df: pd.DataFrame,
    weather_df: pd.DataFrame,
    cfg: dict,
    rng: np.random.Generator,
) -> dict[str, pd.DataFrame]:
    sim_start_dt = datetime.fromisoformat(cfg["simulation"]["start_date"]).replace(tzinfo=timezone.utc)
    start_epoch = sim_start_dt.timestamp()
    duration_days = int(cfg["simulation"]["duration_days"])
    end_epoch = start_epoch + duration_days * 86400.0
    demand_scale = float(cfg["operations"].get("demand_scale", 1.0))
    cancel_rate = float(cfg["operations"]["cancellation_rate"])
    py_rng = random.Random(int(cfg["seed"]) + 101)

    # Fast lookup structures
    weather_by_date = weather_df.set_index("date").to_dict("index")
    fac_info = facilities_df.set_index("facility_id").to_dict("index")
    biz_rem_cfg = {row["business_id"]: json.loads(row["reminder_config"]) for _, row in businesses_df.iterrows()}
    biz_price_cfg = {row["business_id"]: json.loads(row["pricing_configuration"]) for _, row in businesses_df.iterrows()}

    biz_links: dict[str, list[dict]] = defaultdict(list)
    for _, row in links_df.sort_values(["business_id", "priority_rank"]).iterrows():
        biz_links[row["business_id"]].append(row.to_dict())

    # Free space pools: free_spaces[facility_id][size_tier] -> deque of space_id
    free_spaces: dict[str, dict[str, deque[str]]] = defaultdict(lambda: defaultdict(deque))
    fac_occupied: dict[str, int] = defaultdict(int)
    fac_capacity: dict[str, int] = {}
    space_tier_map: dict[str, str] = {}
    for _, sp in spaces_df.iterrows():
        f_id = sp["facility_id"]
        tier = sp["vehicle_size_compatibility"]
        s_id = sp["space_id"]
        free_spaces[f_id][tier].append(s_id)
        space_tier_map[s_id] = tier
    for f_id, info in fac_info.items():
        fac_capacity[f_id] = int(info["capacity"])

    # Valets per business
    biz_valets: dict[str, list[dict]] = defaultdict(list)
    for _, v in valets_df.iterrows():
        metrics = json.loads(v["performance_metrics"])
        biz_valets[v["business_id"]].append(
            {
                "valet_id": v["valet_id"],
                "experience_level": v["experience_level"],
                "shift_type": v["shift_type"],
                "speed_mult": float(metrics["speed_multiplier"]),
                "baseline_rating": float(metrics["baseline_rating"]),
                "free_at": 0.0,
            }
        )

    # Customer & Vehicle pools
    veh_records = vehicles_df.to_dict("records")
    cust_map = customers_df.set_index("customer_id").to_dict("index")
    n_vehicles = len(veh_records)
    # Weight repeat/VIP customers higher in arrival sampling
    veh_weights = np.array(
        [
            2.4 if cust_map[v["customer_id"]]["customer_type"] == "VIP"
            else (1.6 if cust_map[v["customer_id"]]["customer_type"] == "REPEAT" else 0.7)
            for v in veh_records
        ],
        dtype=np.float64,
    )
    veh_weights /= veh_weights.sum()

    # 1. Pre-generate inhomogeneous Poisson arrival stream across all businesses
    arrivals: list[tuple[float, dict, dict]] = []
    biz_records = businesses_df.to_dict("records")

    for day_idx in range(duration_days):
        day_dt = sim_start_dt + timedelta(days=day_idx)
        day_str = day_dt.date().isoformat()
        dow = day_dt.weekday()
        w = weather_by_date[day_str]
        w_demand_mult = float(w["demand_multiplier"])
        day_epoch = start_epoch + day_idx * 86400.0

        for biz in biz_records:
            b_type = biz["business_type"]
            hourly_weights = np.array(HOURLY_ARRIVAL_PROFILES[b_type], dtype=np.float64)
            # Event venues have strong evening spikes on Fri/Sat/Sun + periodic midweek events
            event_spike = 1.0
            is_event_night = False
            if b_type == "EVENT_VENUE" and (dow in (4, 5, 6) or rng.random() < 0.18):
                event_spike = float(rng.uniform(1.8, 3.2))
                is_event_night = True

            expected_daily = (
                float(biz["daily_base_demand"])
                * demand_scale
                * DOW_MULTIPLIERS[b_type][dow]
                * w_demand_mult
                * event_spike
            )
            n_arrivals = int(rng.poisson(expected_daily))
            if n_arrivals <= 0:
                continue

            hour_probs = hourly_weights / hourly_weights.sum()
            chosen_hours = rng.choice(24, size=n_arrivals, p=hour_probs)
            sec_offsets = chosen_hours * 3600.0 + rng.uniform(0.0, 3600.0, size=n_arrivals)

            for sec in sec_offsets:
                arrivals.append(
                    (
                        day_epoch + float(sec),
                        biz,
                        {
                            "date": day_str,
                            "weather": w,
                            "is_event_night": is_event_night,
                            "event_end_epoch": day_epoch + 22.0 * 3600.0 + float(rng.uniform(-600, 1200)),
                        },
                    )
                )

    arrivals.sort(key=lambda x: x[0])

    # Pre-sample candidate vehicle indices in bulk (avoids O(N*M) CDF rebuilds in rng.choice)
    n_arr = len(arrivals)
    sampled_veh_pool = rng.choice(n_vehicles, size=n_arr * 2 + 1000, p=veh_weights)
    veh_pool_ptr = 0

    # 2. Chronological Event Loop (merging Arrivals + Retrievals + Slot Releases)
    retrievals_heap: list[tuple[float, int]] = []
    slot_release_heap: list[tuple[float, str, str, str]] = []
    vehicle_busy_until: dict[str, float] = {}
    biz_active_retrievals: dict[str, int] = defaultdict(int)

    sessions: list[dict] = []
    parking_assignments: list[dict] = []
    valet_assignments: list[dict] = []
    payments: list[dict] = []
    notifications: list[dict] = []

    ticket_seq = 1000
    arr_idx = 0
    n_arr = len(arrivals)

    def _release_slots_up_to(clock: float) -> None:
        while slot_release_heap and slot_release_heap[0][0] <= clock:
            _, f_id, tier, s_id = heapq.heappop(slot_release_heap)
            free_spaces[f_id][tier].append(s_id)
            fac_occupied[f_id] -= 1

    def _pick_valet(business_id: str, clock: float) -> dict:
        candidates = biz_valets[business_id]
        # Prefer on-shift valets, else earliest-free valet
        hour = int((clock // 3600) % 24)
        preferred_shift = "MORNING" if 6 <= hour < 14 else ("EVENING" if 14 <= hour < 22 else "NIGHT")
        on_shift = [v for v in candidates if v["shift_type"] == preferred_shift]
        pool = on_shift if on_shift else candidates
        return min(pool, key=lambda v: v["free_at"])

    def _allocate_space(business_id: str, veh_size: str) -> tuple[dict, str, str] | None:
        links = biz_links[business_id]
        allowed_tiers = COMPATIBLE_TIERS[veh_size]

        # Score candidate facilities: balance distance, hourly cost, and occupancy pressure
        scored: list[tuple[float, dict, str, str]] = []
        for link in links:
            f_id = link["facility_id"]
            occ_ratio = fac_occupied[f_id] / max(fac_capacity[f_id], 1)
            if occ_ratio >= 1.0:
                continue
            chosen_tier = None
            for tier in allowed_tiers:
                if free_spaces[f_id][tier]:
                    chosen_tier = tier
                    break
            if chosen_tier is None:
                continue
            cost_val = float(fac_info[f_id]["parking_cost"])
            # Soft congestion penalty when facility > 85% full
            cong_pen = 600.0 * max(0.0, occ_ratio - 0.85)
            fit_pen = 0.0 if chosen_tier == veh_size else 40.0
            score = float(link["distance_meters"]) + 2.5 * cost_val + cong_pen + fit_pen
            scored.append((score, link, chosen_tier, f_id))

        if not scored:
            return None
        scored.sort(key=lambda x: x[0])
        _, best_link, best_tier, best_fac_id = scored[0]
        space_id = free_spaces[best_fac_id][best_tier].popleft()
        fac_occupied[best_fac_id] += 1
        return best_link, space_id, best_tier

    while arr_idx < n_arr or retrievals_heap:
        next_arr_t = arrivals[arr_idx][0] if arr_idx < n_arr else float("inf")
        next_ret_t = retrievals_heap[0][0] if retrievals_heap else float("inf")

        if next_arr_t <= next_ret_t:
            t_req, biz, ctx = arrivals[arr_idx]
            arr_idx += 1
            _release_slots_up_to(t_req)

            # Pick an available vehicle (never double-park the same vehicle)
            veh = None
            for _ in range(5):
                if veh_pool_ptr >= len(sampled_veh_pool):
                    sampled_veh_pool = rng.choice(n_vehicles, size=50000, p=veh_weights)
                    veh_pool_ptr = 0
                cand = veh_records[int(sampled_veh_pool[veh_pool_ptr])]
                veh_pool_ptr += 1
                if vehicle_busy_until.get(cand["vehicle_id"], 0.0) <= t_req:
                    veh = cand
                    break
            if veh is None:
                continue

            ticket_seq += 1
            session_id = _uuid(py_rng)
            ticket_code = f"VIQ-{ticket_seq:06d}"
            b_id = biz["business_id"]
            w = ctx["weather"]
            hour = int((t_req // 3600) % 24)
            is_peak = hour in (12, 13, 14, 19, 20, 21, 22)

            # Early cancellation before valet collection
            if py_rng.random() < cancel_rate:
                sessions.append(
                    {
                        "session_id": session_id,
                        "ticket_code": ticket_code,
                        "customer_id": veh["customer_id"],
                        "vehicle_id": veh["vehicle_id"],
                        "business_id": b_id,
                        "request_timestamp": _iso(t_req),
                        "collection_timestamp": None,
                        "parking_timestamp": None,
                        "retrieval_request_timestamp": None,
                        "retrieval_start_timestamp": None,
                        "vehicle_ready_timestamp": None,
                        "handover_timestamp": None,
                        "session_status": "CANCELLED",
                        "total_parking_duration": None,
                        "total_retrieval_time": None,
                        "weather_condition": w["weather_condition"],
                        "is_peak_hour": is_peak,
                        "is_synthetic": True,
                        "_meta": {"cancelled": True, "t_req": t_req},
                    }
                )
                continue

            # Allocate parking slot atomically
            alloc = _allocate_space(b_id, veh["vehicle_size"])
            if alloc is None:
                # All linked remote facilities full at this instant -> turn-away / cancelled
                continue
            link, space_id, space_tier = alloc
            fac_id = link["facility_id"]

            # Assign collection valet
            col_valet = _pick_valet(b_id, t_req)
            col_assigned_at = t_req + py_rng.uniform(4.0, 15.0)
            col_start_at = max(col_assigned_at, col_valet["free_at"]) + py_rng.uniform(12.0, 45.0)
            col_duration = py_rng.uniform(75.0, 150.0) * col_valet["speed_mult"]
            col_ts = col_start_at + col_duration

            drive_time = (
                float(link["driving_time_sec"])
                * float(w["retrieval_delay_multiplier"])
                * float(w["traffic_congestion_index"])
                * col_valet["speed_mult"]
            )
            park_ts = col_ts + drive_time + py_rng.uniform(20.0, 50.0)
            # Valet shuttles/walks back to business entrance
            col_valet["free_at"] = park_ts + float(link["walking_time_sec"]) * 0.55

            # Determine stay duration -> retrieval request timestamp
            med_min, sigma = STAY_DURATION_PARAMS[biz["business_type"]]
            stay_sec = float(np.clip(py_rng.lognormvariate(float(np.log(med_min * 60.0)), sigma), 18 * 60.0, 22 * 3600.0))
            ret_req_ts = park_ts + stay_sec

            if ctx["is_event_night"] and park_ts < ctx["event_end_epoch"]:
                # Event-venue burst retrieval near event end
                ret_req_ts = max(park_ts + 2700.0, ctx["event_end_epoch"] + py_rng.gauss(0.0, 540.0))

            # Cap slightly past simulation horizon? Allow completion cleanly
            ret_req_ts = min(ret_req_ts, end_epoch + 12 * 3600.0)

            s_idx = len(sessions)
            alloc_method = "MIP_OPTIMIZED" if py_rng.random() < 0.5 else "GREEDY"
            p_assign_id = _uuid(py_rng)
            col_va_id = _uuid(py_rng)

            sessions.append(
                {
                    "session_id": session_id,
                    "ticket_code": ticket_code,
                    "customer_id": veh["customer_id"],
                    "vehicle_id": veh["vehicle_id"],
                    "business_id": b_id,
                    "request_timestamp": _iso(t_req),
                    "collection_timestamp": _iso(col_ts),
                    "parking_timestamp": _iso(park_ts),
                    "retrieval_request_timestamp": None,
                    "retrieval_start_timestamp": None,
                    "vehicle_ready_timestamp": None,
                    "handover_timestamp": None,
                    "session_status": "PARKED",
                    "total_parking_duration": None,
                    "total_retrieval_time": None,
                    "weather_condition": w["weather_condition"],
                    "is_peak_hour": is_peak,
                    "is_synthetic": True,
                    "_meta": {
                        "cancelled": False,
                        "t_req": t_req,
                        "col_ts": col_ts,
                        "park_ts": park_ts,
                        "fac_id": fac_id,
                        "space_id": space_id,
                        "space_tier": space_tier,
                        "link": link,
                        "weather": w,
                        "biz": biz,
                        "veh": veh,
                        "col_valet": col_valet,
                        "p_assign_id": p_assign_id,
                        "alloc_method": alloc_method,
                    },
                }
            )

            parking_assignments.append(
                {
                    "assignment_id": p_assign_id,
                    "session_id": session_id,
                    "facility_id": fac_id,
                    "space_id": space_id,
                    "assigned_at": _iso(col_ts),
                    "parking_confirmed_at": _iso(park_ts),
                    "released_at": None,
                    "allocation_method": alloc_method,
                    "is_synthetic": True,
                }
            )

            valet_assignments.append(
                {
                    "assignment_id": col_va_id,
                    "session_id": session_id,
                    "valet_id": col_valet["valet_id"],
                    "assignment_type": "COLLECTION",
                    "assigned_at": _iso(col_assigned_at),
                    "started_at": _iso(col_start_at),
                    "completed_at": _iso(park_ts),
                    "estimated_duration": int(round(col_duration + drive_time)),
                    "actual_duration": int(round(park_ts - col_start_at)),
                    "is_synthetic": True,
                }
            )

            # Notifications: ticket created & parked location
            notifications.append(
                {
                    "notification_id": _uuid(py_rng),
                    "session_id": session_id,
                    "channel": "WHATSAPP",
                    "template_name": "TICKET_CREATED",
                    "delivery_status": "SENT",
                    "sent_at": _iso(t_req + 2.0),
                    "is_synthetic": True,
                }
            )
            notifications.append(
                {
                    "notification_id": _uuid(py_rng),
                    "session_id": session_id,
                    "channel": "WHATSAPP",
                    "template_name": "PARKED_LOCATION",
                    "delivery_status": "SENT",
                    "sent_at": _iso(park_ts + 2.0),
                    "is_synthetic": True,
                }
            )

            # Reminder notification check (early retrieval cancels reminder!)
            rem_cfg = biz_rem_cfg[b_id]
            if rem_cfg["enabled"]:
                rem_ts = park_ts + float(rem_cfg["default_delay_minutes"]) * 60.0
                if rem_ts < ret_req_ts:
                    notifications.append(
                        {
                            "notification_id": _uuid(py_rng),
                            "session_id": session_id,
                            "channel": "WHATSAPP",
                            "template_name": "RETRIEVAL_REMINDER",
                            "delivery_status": "SENT",
                            "sent_at": _iso(rem_ts),
                            "is_synthetic": True,
                        }
                    )
                else:
                    notifications.append(
                        {
                            "notification_id": _uuid(py_rng),
                            "session_id": session_id,
                            "channel": "WHATSAPP",
                            "template_name": "RETRIEVAL_REMINDER",
                            "delivery_status": "CANCELLED",
                            "sent_at": _iso(ret_req_ts),
                            "is_synthetic": True,
                        }
                    )

            # Reserve vehicle until predicted handover (updated accurately when retrieval completes)
            vehicle_busy_until[veh["vehicle_id"]] = ret_req_ts + 1200.0
            biz_active_retrievals[b_id] += 1
            heapq.heappush(retrievals_heap, (ret_req_ts, s_idx))

        else:
            t_ret_req, s_idx = heapq.heappop(retrievals_heap)
            _release_slots_up_to(t_ret_req)

            sess = sessions[s_idx]
            meta = sess["_meta"]
            b_id = sess["business_id"]
            link = meta["link"]
            w = meta["weather"]

            # Valet dispatch & queue delay physics
            ret_valet = _pick_valet(b_id, t_ret_req)
            queue_pressure = max(0, sum(1 for v in biz_valets[b_id] if v["free_at"] > t_ret_req) - 1)
            ret_assigned_at = t_ret_req + py_rng.uniform(3.0, 12.0)
            ret_start_ts = max(ret_assigned_at, ret_valet["free_at"]) + py_rng.uniform(10.0, 30.0)

            base_fetch_sec = (
                float(link["walking_time_sec"]) * 0.72
                + float(link["driving_time_sec"])
                + 40.0
            )
            congestion_mult = 1.0 + 0.065 * min(queue_pressure, 10)
            actual_fetch_sec = (
                base_fetch_sec
                * float(w["retrieval_delay_multiplier"])
                * float(w["traffic_congestion_index"])
                * ret_valet["speed_mult"]
                * congestion_mult
                * py_rng.uniform(0.90, 1.16)
            )
            ready_ts = ret_start_ts + actual_fetch_sec
            handover_ts = ready_ts + py_rng.uniform(30.0, 150.0)

            ret_valet["free_at"] = handover_ts + 15.0
            biz_active_retrievals[b_id] = max(0, biz_active_retrievals[b_id] - 1)
            vehicle_busy_until[meta["veh"]["vehicle_id"]] = handover_ts + 300.0

            # Schedule exact physical slot release at handover_ts
            heapq.heappush(
                slot_release_heap,
                (handover_ts, meta["fac_id"], meta["space_tier"], meta["space_id"]),
            )

            total_parking_dur = int(round(handover_ts - meta["park_ts"]))
            total_ret_time = int(round(ready_ts - t_ret_req))

            sess["retrieval_request_timestamp"] = _iso(t_ret_req)
            sess["retrieval_start_timestamp"] = _iso(ret_start_ts)
            sess["vehicle_ready_timestamp"] = _iso(ready_ts)
            sess["handover_timestamp"] = _iso(handover_ts)
            sess["session_status"] = "COMPLETED"
            sess["total_parking_duration"] = total_parking_dur
            sess["total_retrieval_time"] = total_ret_time

            meta["t_ret_req"] = t_ret_req
            meta["ret_start_ts"] = ret_start_ts
            meta["ready_ts"] = ready_ts
            meta["handover_ts"] = handover_ts
            meta["ret_valet"] = ret_valet
            meta["queue_pressure"] = queue_pressure

            valet_assignments.append(
                {
                    "assignment_id": _uuid(py_rng),
                    "session_id": sess["session_id"],
                    "valet_id": ret_valet["valet_id"],
                    "assignment_type": "RETRIEVAL",
                    "assigned_at": _iso(ret_assigned_at),
                    "started_at": _iso(ret_start_ts),
                    "completed_at": _iso(handover_ts),
                    "estimated_duration": int(round(base_fetch_sec * ret_valet["speed_mult"])),
                    "actual_duration": int(round(ready_ts - ret_start_ts)),
                    "is_synthetic": True,
                }
            )

            # Payment record
            price_cfg = biz_price_cfg[b_id]
            if price_cfg["mode"] == "CUSTOMER_PAYS":
                amt = float(price_cfg["flat_fee"])
                u_pay = py_rng.random()
                pay_method = "UPI" if u_pay < 0.62 else ("CARD" if u_pay < 0.87 else "CASH")
                pay_status = "PAID"
                paid_at = _iso(handover_ts - 15.0)
            else:
                amt = 0.0
                pay_method = "WAIVED_BY_BUSINESS"
                pay_status = "WAIVED"
                paid_at = None

            payments.append(
                {
                    "payment_id": _uuid(py_rng),
                    "session_id": sess["session_id"],
                    "amount": amt,
                    "currency": "INR",
                    "payment_method": pay_method,
                    "payment_status": pay_status,
                    "paid_at": paid_at,
                    "is_synthetic": True,
                }
            )

            notifications.append(
                {
                    "notification_id": _uuid(py_rng),
                    "session_id": sess["session_id"],
                    "channel": "WHATSAPP",
                    "template_name": "RETRIEVAL_UPDATE",
                    "delivery_status": "SENT",
                    "sent_at": _iso(ret_start_ts),
                    "is_synthetic": True,
                }
            )
            notifications.append(
                {
                    "notification_id": _uuid(py_rng),
                    "session_id": sess["session_id"],
                    "channel": "WHATSAPP",
                    "template_name": "HANDOVER_OTP",
                    "delivery_status": "SENT",
                    "sent_at": _iso(ready_ts + 1.0),
                    "is_synthetic": True,
                }
            )

    # Backfill parking_assignments.released_at directly from completed sessions
    handover_by_sess = {s["session_id"]: s["handover_timestamp"] for s in sessions}
    for pa in parking_assignments:
        pa["released_at"] = handover_by_sess[pa["session_id"]]

    return {
        "sessions_raw": sessions,
        "parking_assignments": pd.DataFrame(parking_assignments),
        "valet_assignments": pd.DataFrame(valet_assignments),
        "payments": pd.DataFrame(payments),
        "notification_logs": pd.DataFrame(notifications),
    }
