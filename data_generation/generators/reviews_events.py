"""
Generate Causal Customer Reviews & Operational Event Streams from Simulated Sessions.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import random
import uuid
import numpy as np
import pandas as pd


POSITIVE_FEEDBACK = [
    "Super smooth WhatsApp experience and quick car delivery!",
    "Valet was very polite and brought the car right on time.",
    "Loved not needing another app. Retrieval was effortless.",
    "Fast handover with OTP, felt very secure.",
    "Great service even during dinner rush.",
]
NEUTRAL_FEEDBACK = [
    "Service was okay, took a little longer than expected.",
    "Decent experience, parking location update was helpful.",
    "Average wait time during weekend crowd.",
    "Good staff behavior, slight delay in getting the car back.",
]
NEGATIVE_FEEDBACK = [
    "Wait time was way too long during peak hour.",
    "Had to wait over 15 minutes after requesting my vehicle.",
    "Valet seemed overwhelmed and took too long to retrieve.",
    "Slow retrieval response, needs better staffing on weekends.",
]


def _uuid(py_rng: random.Random) -> str:
    return str(uuid.UUID(int=py_rng.getrandbits(128), version=4))


def _iso(epoch_sec: float) -> str:
    return datetime.fromtimestamp(epoch_sec, tz=timezone.utc).isoformat()


def generate_reviews_and_events(
    sessions_raw: list[dict],
    cfg: dict,
    rng: np.random.Generator,
    *,
    occurrence_by_id: dict | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    py_rng = random.Random(int(cfg["seed"]) + 202)
    review_rate = float(cfg["operations"]["review_response_rate"])
    dup_rate = float(cfg["anomalies"]["duplicate_event_rate"])
    late_rate = float(cfg["anomalies"]["late_event_rate"])
    missing_fb_rate = float(cfg["anomalies"]["missing_optional_feedback_rate"])
    missing_fuel_rate = float(cfg["anomalies"]["missing_fuel_level_rate"])

    reviews_rows: list[dict] = []
    event_rows: list[dict] = []
    clean_sessions: list[dict] = []

    for s in sessions_raw:
        meta = s.pop("_meta")
        clean_sessions.append(s)
        s_id = s["session_id"]

        # Base request event
        event_rows.append(
            {
                "event_id": _uuid(py_rng),
                "session_id": s_id,
                "event_type": "vehicle.requested",
                "event_timestamp": s["request_timestamp"],
                "event_metadata": json.dumps({"ticket_code": s["ticket_code"], "channel": "WHATSAPP"}),
                "source_system": "whatsapp-gateway",
                "is_duplicate_injected": False,
                "is_late_arriving": False,
                "is_synthetic": True,
            }
        )

        if meta.get("cancelled"):
            continue

        col_ts = meta["col_ts"]
        park_ts = meta["park_ts"]
        t_ret_req = meta["t_ret_req"]
        ret_start_ts = meta["ret_start_ts"]
        ready_ts = meta["ready_ts"]
        handover_ts = meta["handover_ts"]

        fuel_val = None if py_rng.random() < missing_fuel_rate else py_rng.randint(15, 98)
        damage_flag = py_rng.random() < 0.04

        lifecycle = [
            ("vehicle.received", col_ts, {"valet_id": meta["col_valet"]["valet_id"]}, "valet-mobile"),
            ("vehicle.inspected", col_ts + 22.0, {"fuel_level_pct": fuel_val, "damage_flag": damage_flag}, "valet-mobile"),
            ("vehicle.assigned", col_ts + 25.0, {"facility_id": meta["fac_id"], "space_id": meta["space_id"], "allocation_method": meta["alloc_method"]}, "allocation-engine"),
            ("vehicle.parking_started", col_ts + 35.0, {"valet_id": meta["col_valet"]["valet_id"]}, "valet-mobile"),
            ("vehicle.parked", park_ts, {"facility_id": meta["fac_id"], "space_id": meta["space_id"]}, "valet-mobile"),
            ("retrieval.requested", t_ret_req, {"triggered_by": "WHATSAPP_BUTTON"}, "whatsapp-gateway"),
            ("valet.assigned", t_ret_req + 8.0, {"valet_id": meta["ret_valet"]["valet_id"], "queue_pressure": meta["queue_pressure"]}, "dispatch-engine"),
            ("retrieval.started", ret_start_ts, {"valet_id": meta["ret_valet"]["valet_id"]}, "valet-mobile"),
            ("vehicle.ready", ready_ts, {"actual_retrieval_sec": s["total_retrieval_time"]}, "valet-mobile"),
            ("vehicle.handed_over", handover_ts, {"otp_verified": True, "space_id": meta["space_id"]}, "valet-mobile"),
        ]

        for ev_type, ev_ts, ev_meta, src in lifecycle:
            is_late = py_rng.random() < late_rate
            recorded_ts = ev_ts + py_rng.uniform(45.0, 240.0) if is_late else ev_ts
            ev_id = _uuid(py_rng)
            if occurrence_by_id is not None:
                occurrence_by_id[ev_id] = _iso(ev_ts)
            ev_row = {
                "event_id": ev_id,
                "session_id": s_id,
                "event_type": ev_type,
                "event_timestamp": _iso(recorded_ts),
                "event_metadata": json.dumps(ev_meta),
                "source_system": src,
                "is_duplicate_injected": False,
                "is_late_arriving": is_late,
                "is_synthetic": True,
            }
            event_rows.append(ev_row)

            # Controlled duplicate event injection for streaming dedup tests
            if py_rng.random() < dup_rate:
                dup_row = dict(ev_row)
                dup_row["is_duplicate_injected"] = True
                event_rows.append(dup_row)

        # Causal review generation
        if py_rng.random() < review_rate:
            wait_min = float(s["total_retrieval_time"]) / 60.0
            # Higher retrieval wait time reduces waiting_time_rating realistically
            raw_wait_score = 5.15 - 0.19 * max(0.0, wait_min - 3.5) + py_rng.gauss(0.0, 0.45)
            wait_rating = max(1, min(5, round(raw_wait_score)))

            valet_base = float(meta["ret_valet"]["baseline_rating"])
            staff_rating = max(1, min(5, round(valet_base + py_rng.gauss(0.0, 0.55))))
            handling_rating = max(1, min(5, round(4.65 - (0.4 if damage_flag else 0.0) + py_rng.gauss(0.0, 0.50))))
            comm_rating = max(1, min(5, round(4.60 - 0.08 * max(0.0, wait_min - 6.0) + py_rng.gauss(0.0, 0.50))))

            overall = max(
                1,
                min(5, round(0.42 * wait_rating + 0.25 * staff_rating + 0.18 * handling_rating + 0.15 * comm_rating)),
            )

            if overall >= 4:
                sentiment = "POSITIVE"
                fb_pool = POSITIVE_FEEDBACK
            elif overall == 3:
                sentiment = "NEUTRAL"
                fb_pool = NEUTRAL_FEEDBACK
            else:
                sentiment = "NEGATIVE"
                fb_pool = NEGATIVE_FEEDBACK

            feedback = None if py_rng.random() < missing_fb_rate else py_rng.choice(fb_pool)
            rev_ts = handover_ts + py_rng.uniform(120.0, 3600.0)
            rev_id = _uuid(py_rng)

            reviews_rows.append(
                {
                    "review_id": rev_id,
                    "session_id": s_id,
                    "customer_id": s["customer_id"],
                    "business_id": s["business_id"],
                    "overall_rating": overall,
                    "waiting_time_rating": wait_rating,
                    "staff_behavior_rating": staff_rating,
                    "vehicle_handling_rating": handling_rating,
                    "communication_rating": comm_rating,
                    "written_feedback": feedback,
                    "sentiment_label": sentiment,
                    "review_timestamp": _iso(rev_ts),
                    "is_synthetic": True,
                }
            )

            event_rows.append(
                {
                    "event_id": _uuid(py_rng),
                    "session_id": s_id,
                    "event_type": "review.submitted",
                    "event_timestamp": _iso(rev_ts),
                    "event_metadata": json.dumps({"review_id": rev_id, "overall_rating": overall, "sentiment_label": sentiment}),
                    "source_system": "whatsapp-gateway",
                    "is_duplicate_injected": False,
                    "is_late_arriving": False,
                    "is_synthetic": True,
                }
            )

    return pd.DataFrame(clean_sessions), pd.DataFrame(reviews_rows), pd.DataFrame(event_rows)
