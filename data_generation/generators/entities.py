"""
Generate Core Master Entities for ValetIQ Synthetic Dataset:
- businesses
- parking_facilities
- business_facility_links
- parking_spaces
- valet_staff
- customers
- vehicles
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import json
import uuid
import numpy as np
import pandas as pd


VEHICLE_CATALOG = [
    ("Maruti Swift", "HATCHBACK", "COMPACT", ["PETROL", "CNG"]),
    ("Hyundai i20", "HATCHBACK", "COMPACT", ["PETROL", "DIESEL"]),
    ("Tata Tiago EV", "EV", "COMPACT", ["EV"]),
    ("Honda City", "SEDAN", "STANDARD", ["PETROL", "HYBRID"]),
    ("Hyundai Verna", "SEDAN", "STANDARD", ["PETROL"]),
    ("Skoda Slavia", "SEDAN", "STANDARD", ["PETROL"]),
    ("Tata Nexon EV", "EV", "STANDARD", ["EV"]),
    ("Hyundai Creta", "SUV", "STANDARD", ["PETROL", "DIESEL"]),
    ("Kia Seltos", "SUV", "STANDARD", ["PETROL", "DIESEL"]),
    ("Mahindra XUV700", "SUV", "LARGE", ["PETROL", "DIESEL"]),
    ("Toyota Fortuner", "SUV", "LARGE", ["DIESEL"]),
    ("Toyota Innova Hycross", "MPV", "LARGE", ["HYBRID", "PETROL"]),
    ("BMW 3 Series", "LUXURY", "STANDARD", ["PETROL"]),
    ("Mercedes-Benz E-Class", "LUXURY", "LARGE", ["PETROL", "DIESEL"]),
]

BUSINESS_TYPE_WEIGHTS = [
    ("RESTAURANT", 0.32),
    ("HOTEL", 0.14),
    ("CAFE", 0.16),
    ("HOSPITAL", 0.10),
    ("EVENT_VENUE", 0.10),
    ("MALL", 0.10),
    ("COMMERCIAL", 0.08),
]

FIRST_NAMES = [
    "Aarav", "Vivaan", "Aditya", "Vihaan", "Arjun", "Reyansh", "Kabir", "Rohan",
    "Ananya", "Diya", "Isha", "Kavya", "Meera", "Neha", "Priya", "Riya",
    "Siddharth", "Karan", "Vikram", "Nikhil", "Tanvi", "Sneha", "Pooja", "Rahul",
]
LAST_NAMES = [
    "Sharma", "Verma", "Gupta", "Mehta", "Malhotra", "Kapoor", "Singh", "Kaur",
    "Nair", "Menon", "Patel", "Reddy", "Iyer", "Joshi", "Chopra", "Bhatia",
]
DISTRICT_NAMES = [
    "Connaught Plaza", "Cyber Hub", "Banjara Central", "Indiranagar Square",
    "Jubilee Walk", "Sector 17 Promenade", "MG Boulevard", "Koramangala Cross",
]
STATE_CODES = ["PB08", "DL01", "MH12", "KA03", "HR26", "TS09", "CH01"]


def _det_uuid(rng: np.random.Generator) -> str:
    return str(uuid.UUID(bytes=rng.bytes(16)))


def generate_businesses(
    count: int,
    cfg: dict,
    rng: np.random.Generator,
) -> pd.DataFrame:
    types, probs = zip(*BUSINESS_TYPE_WEIGHTS)
    rows = []
    base_lat, base_lng = 28.5355, 77.2100

    for i in range(count):
        b_type = str(rng.choice(types, p=probs))
        district = DISTRICT_NAMES[i % len(DISTRICT_NAMES)]
        lat = round(float(base_lat + rng.uniform(-0.04, 0.04)), 6)
        lng = round(float(base_lng + rng.uniform(-0.04, 0.04)), 6)
        paid = bool(rng.random() < cfg["operations"]["base_paid_business_rate"])
        flat_fee = int(rng.choice([100, 150, 200, 250])) if paid else 0
        rem_enabled = bool(rng.random() < cfg["operations"]["reminder_opt_in_business_rate"])
        rem_delay = 180 if b_type == "HOTEL" else int(rng.choice([60, 90, 120]))

        # Base daily arrival rate calibrated per business type
        daily_base = {
            "RESTAURANT": rng.uniform(8.0, 15.0),
            "CAFE": rng.uniform(5.0, 10.0),
            "HOTEL": rng.uniform(6.0, 12.0),
            "HOSPITAL": rng.uniform(7.0, 13.0),
            "EVENT_VENUE": rng.uniform(4.0, 9.0),
            "MALL": rng.uniform(10.0, 16.0),
            "COMMERCIAL": rng.uniform(6.0, 11.0),
        }[b_type]

        rows.append(
            {
                "business_id": _det_uuid(rng),
                "business_code": f"BIZ-{i + 1:03d}",
                "business_name": f"{b_type.title().replace('_', ' ')} {district.split()[0]} #{i + 1}",
                "business_type": b_type,
                "location": f"{district}, Metro Zone",
                "latitude": lat,
                "longitude": lng,
                "operating_hours": json.dumps({"open": "07:00", "close": "23:59" if b_type != "HOTEL" else "24:00"}),
                "pricing_configuration": json.dumps(
                    {
                        "mode": "CUSTOMER_PAYS" if paid else "WAIVED_BY_BUSINESS",
                        "flat_fee": flat_fee,
                        "currency": "INR",
                    }
                ),
                "reminder_config": json.dumps(
                    {
                        "enabled": rem_enabled,
                        "default_delay_minutes": rem_delay,
                        "use_ml_prediction": bool(i % 3 == 0),
                    }
                ),
                "daily_base_demand": round(float(daily_base), 2),
                "is_synthetic": True,
            }
        )

    return pd.DataFrame(rows)


def generate_facilities_and_links(
    facilities_count: int,
    businesses_df: pd.DataFrame,
    cfg: dict,
    rng: np.random.Generator,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    min_sp = int(cfg["entities"]["min_spaces_per_facility"])
    max_sp = int(cfg["entities"]["max_spaces_per_facility"])
    base_lat, base_lng = 28.5355, 77.2100

    fac_rows = []
    space_rows = []

    for i in range(facilities_count):
        fac_id = _det_uuid(rng)
        cap = int(rng.integers(min_sp, max_sp + 1))
        lat = round(float(base_lat + rng.uniform(-0.045, 0.045)), 6)
        lng = round(float(base_lng + rng.uniform(-0.045, 0.045)), 6)
        hourly_cost = float(rng.choice([30.0, 40.0, 50.0, 60.0, 80.0]))
        primary_dist = int(rng.integers(200, 1250))

        fac_rows.append(
            {
                "facility_id": fac_id,
                "facility_name": f"Remote Lot {chr(65 + (i % 26))}-{i + 1:02d}",
                "location": f"Sector {(i % 18) + 1}, Remote Parking Zone",
                "latitude": lat,
                "longitude": lng,
                "distance_from_business": primary_dist,
                "capacity": cap,
                "operating_hours": json.dumps({"open": "00:00", "close": "24:00"}),
                "parking_cost": hourly_cost,
                "facility_status": "ACTIVE",
                "is_synthetic": True,
            }
        )

        # Generate zones, rows, and spaces with realistic vehicle size tiers
        zones = ["A", "B", "C"]
        for s_idx in range(cap):
            zone = zones[(s_idx * len(zones)) // cap]
            row_num = (s_idx // 10) + 1
            slot_num = (s_idx % 10) + 1
            r = float(rng.random())
            # ~28% compact, ~52% standard, ~20% large
            size_compat = "COMPACT" if r < 0.28 else ("STANDARD" if r < 0.80 else "LARGE")

            space_rows.append(
                {
                    "space_id": _det_uuid(rng),
                    "facility_id": fac_id,
                    "zone": f"Zone {zone}",
                    "row": f"Row {row_num}",
                    "slot_number": f"{slot_num:02d}",
                    "vehicle_size_compatibility": size_compat,
                    "occupancy_status": "AVAILABLE",
                    "is_synthetic": True,
                }
            )

    facilities_df = pd.DataFrame(fac_rows)
    spaces_df = pd.DataFrame(space_rows)

    # Link every business to 2-4 remote facilities with realistic distance tiers
    link_rows = []
    fac_ids = facilities_df["facility_id"].tolist()
    seen_pairs: set[tuple[str, str]] = set()

    for b_idx, biz in businesses_df.iterrows():
        n_links = int(rng.integers(2, 5))
        # Ensure every facility gets used while keeping local clusters realistic
        chosen = []
        primary_fac = fac_ids[b_idx % len(fac_ids)]
        chosen.append(primary_fac)
        others = rng.choice(fac_ids, size=n_links + 2, replace=False).tolist()
        for f_id in others:
            if f_id not in chosen and len(chosen) < n_links:
                chosen.append(f_id)

        distances = sorted(rng.integers(180, 1450, size=len(chosen)).tolist())
        for rank, (f_id, dist_m) in enumerate(zip(chosen, distances), start=1):
            if (biz["business_id"], f_id) in seen_pairs:
                continue
            seen_pairs.add((biz["business_id"], f_id))
            walk_sec = int(round(dist_m / 1.35))
            drive_sec = int(round(dist_m / 6.5 + rng.integers(25, 65)))
            link_rows.append(
                {
                    "link_id": _det_uuid(rng),
                    "business_id": biz["business_id"],
                    "facility_id": f_id,
                    "distance_meters": int(dist_m),
                    "walking_time_sec": walk_sec,
                    "driving_time_sec": drive_sec,
                    "priority_rank": rank,
                    "is_active": True,
                }
            )

    links_df = pd.DataFrame(link_rows)
    return facilities_df, spaces_df, links_df


def generate_valet_staff(
    businesses_df: pd.DataFrame,
    cfg: dict,
    rng: np.random.Generator,
) -> pd.DataFrame:
    min_v = int(cfg["entities"]["valets_per_business_min"])
    max_v = int(cfg["entities"]["valets_per_business_max"])
    sim_start = date.fromisoformat(cfg["simulation"]["start_date"])
    rows = []

    for _, biz in businesses_df.iterrows():
        n_valets = int(rng.integers(min_v, max_v + 1))
        for j in range(n_valets):
            exp = str(rng.choice(["JUNIOR", "MID", "SENIOR"], p=[0.30, 0.45, 0.25]))
            shift = ["MORNING", "EVENING", "NIGHT"][j % 3] if biz["business_type"] == "HOTEL" else (
                "MORNING" if j % 2 == 0 else "EVENING"
            )
            join_offset = int(rng.integers(30, 900))
            speed_mult = {"JUNIOR": 1.15, "MID": 1.00, "SENIOR": 0.86}[exp]
            base_rating = {"JUNIOR": 4.25, "MID": 4.55, "SENIOR": 4.80}[exp]

            rows.append(
                {
                    "valet_id": _det_uuid(rng),
                    "business_id": biz["business_id"],
                    "employee_name": f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}",
                    "joining_date": (sim_start - timedelta(days=join_offset)).isoformat(),
                    "experience_level": exp,
                    "shift_type": shift,
                    "availability_status": "AVAILABLE",
                    "performance_metrics": json.dumps(
                        {
                            "speed_multiplier": speed_mult,
                            "baseline_rating": base_rating,
                        }
                    ),
                    "is_synthetic": True,
                }
            )

    return pd.DataFrame(rows)


def generate_customers_and_vehicles(
    customers_count: int,
    vehicles_count: int,
    cfg: dict,
    rng: np.random.Generator,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    sim_start = datetime.fromisoformat(cfg["simulation"]["start_date"]).replace(tzinfo=timezone.utc)
    cust_rows = []
    used_phones: set[int] = set()

    for i in range(customers_count):
        # Synthetic non-real phone range +919000xxxxxx
        phone_num = 9000000000 + i
        while phone_num in used_phones:
            phone_num += 1
        used_phones.add(phone_num)

        ctype = str(rng.choice(["WALK_IN", "REPEAT", "VIP"], p=[0.52, 0.38, 0.10]))
        segment = str(rng.choice(["DINING", "HOSPITALITY", "COMMUTER", "EVENT_GOER"], p=[0.42, 0.22, 0.20, 0.16]))
        reg_dt = sim_start - timedelta(days=int(rng.integers(0, 365)))

        cust_rows.append(
            {
                "customer_id": _det_uuid(rng),
                "customer_name": f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}",
                "phone_number": f"+91{phone_num}",
                "registration_date": reg_dt.isoformat(),
                "customer_type": ctype,
                "customer_segment": segment,
                "is_synthetic": True,
            }
        )

    customers_df = pd.DataFrame(cust_rows)

    # Guarantee at least 1 vehicle per first min(customers, vehicles), extras assigned to repeat/VIP
    veh_rows = []
    cust_ids = customers_df["customer_id"].tolist()
    repeat_vip_indices = customers_df.index[customers_df["customer_type"].isin(["REPEAT", "VIP"])].tolist()

    for v_idx in range(vehicles_count):
        if v_idx < customers_count:
            c_id = cust_ids[v_idx]
        else:
            c_idx = int(rng.choice(repeat_vip_indices))
            c_id = cust_ids[c_idx]

        model, v_type, v_size, fuels = VEHICLE_CATALOG[int(rng.integers(0, len(VEHICLE_CATALOG)))]
        fuel = str(rng.choice(fuels))
        state = STATE_CODES[v_idx % len(STATE_CODES)]
        reg_no = f"{state}VQ{v_idx + 1000:04d}"

        veh_rows.append(
            {
                "vehicle_id": _det_uuid(rng),
                "customer_id": c_id,
                "registration_number": reg_no,
                "vehicle_model": model,
                "vehicle_type": v_type,
                "vehicle_size": v_size,
                "fuel_type": fuel,
                "is_synthetic": True,
            }
        )

    vehicles_df = pd.DataFrame(veh_rows)
    return customers_df, vehicles_df
