"""
Public Data Calibration Profiles for ValetIQ Synthetic Dataset.

NOTE ON PROVENANCE:
All generated operational records are explicitly tagged `is_synthetic = True`.
This module encodes normalized empirical priors inspired by public urban parking
occupancy curves (e.g., municipal smart-parking hourly profiles) and seasonal
monsoon/summer meteorological patterns (Open-Meteo regional baselines) solely to
calibrate realistic temporal dynamics—never to represent generated rows as real
observations.
"""

from __future__ import annotations

from datetime import date, timedelta
import numpy as np
import pandas as pd


# Normalized 24-hour arrival weights by business type (0..23h)
HOURLY_ARRIVAL_PROFILES: dict[str, list[float]] = {
    "RESTAURANT": [
        0.02, 0.01, 0.00, 0.00, 0.00, 0.00, 0.01, 0.02, 0.04, 0.06, 0.12, 0.35,
        0.85, 1.00, 0.72, 0.28, 0.18, 0.25, 0.48, 0.92, 1.15, 0.98, 0.55, 0.15,
    ],
    "CAFE": [
        0.00, 0.00, 0.00, 0.00, 0.00, 0.00, 0.02, 0.10, 0.35, 0.65, 0.80, 0.75,
        0.65, 0.55, 0.50, 0.65, 0.85, 1.00, 0.95, 0.78, 0.52, 0.28, 0.10, 0.02,
    ],
    "HOTEL": [
        0.08, 0.05, 0.03, 0.02, 0.02, 0.04, 0.08, 0.15, 0.25, 0.35, 0.42, 0.50,
        0.62, 0.85, 1.00, 0.95, 0.85, 0.78, 0.75, 0.72, 0.62, 0.45, 0.28, 0.14,
    ],
    "HOSPITAL": [
        0.05, 0.04, 0.03, 0.03, 0.04, 0.08, 0.22, 0.55, 0.92, 1.00, 0.95, 0.88,
        0.72, 0.65, 0.75, 0.80, 0.72, 0.55, 0.38, 0.25, 0.18, 0.12, 0.08, 0.06,
    ],
    "EVENT_VENUE": [
        0.02, 0.01, 0.00, 0.00, 0.00, 0.00, 0.01, 0.02, 0.05, 0.08, 0.12, 0.18,
        0.22, 0.25, 0.30, 0.38, 0.55, 0.88, 1.15, 1.05, 0.60, 0.25, 0.10, 0.04,
    ],
    "MALL": [
        0.00, 0.00, 0.00, 0.00, 0.00, 0.00, 0.00, 0.02, 0.08, 0.20, 0.42, 0.68,
        0.85, 0.90, 0.88, 0.92, 1.00, 1.05, 1.00, 0.85, 0.58, 0.22, 0.05, 0.01,
    ],
    "COMMERCIAL": [
        0.01, 0.01, 0.00, 0.00, 0.00, 0.01, 0.05, 0.25, 0.85, 1.05, 0.95, 0.65,
        0.48, 0.55, 0.62, 0.50, 0.35, 0.22, 0.12, 0.06, 0.03, 0.02, 0.01, 0.01,
    ],
}

# Day-of-week multipliers (0=Mon .. 6=Sun)
DOW_MULTIPLIERS: dict[str, list[float]] = {
    "RESTAURANT": [0.75, 0.80, 0.88, 0.95, 1.25, 1.48, 1.42],
    "CAFE": [0.85, 0.85, 0.90, 0.95, 1.15, 1.35, 1.30],
    "HOTEL": [0.85, 0.90, 0.95, 1.05, 1.25, 1.30, 1.10],
    "HOSPITAL": [1.15, 1.12, 1.08, 1.05, 1.02, 0.82, 0.60],
    "EVENT_VENUE": [0.40, 0.45, 0.55, 0.70, 1.30, 1.65, 1.50],
    "MALL": [0.72, 0.75, 0.80, 0.88, 1.15, 1.50, 1.45],
    "COMMERCIAL": [1.15, 1.18, 1.15, 1.12, 1.05, 0.42, 0.22],
}

# Stay duration lognormal parameters (median_minutes, sigma)
STAY_DURATION_PARAMS: dict[str, tuple[float, float]] = {
    "RESTAURANT": (92.0, 0.38),
    "CAFE": (65.0, 0.42),
    "HOTEL": (680.0, 0.48),
    "HOSPITAL": (135.0, 0.45),
    "EVENT_VENUE": (165.0, 0.25),
    "MALL": (125.0, 0.45),
    "COMMERCIAL": (260.0, 0.55),
}


def generate_weather_calendar(
    start_date_str: str,
    duration_days: int,
    rng: np.random.Generator,
) -> pd.DataFrame:
    """
    Generate realistic daily weather & traffic conditions across the simulation
    horizon, calibrated to seasonal North-Indian / subtropical monsoon & summer cycles.
    """
    start = date.fromisoformat(start_date_str)
    rows = []

    for offset in range(duration_days):
        cur_date = start + timedelta(days=offset)
        month = cur_date.month
        dow = cur_date.weekday()

        # Seasonal temperature & rain probability
        if month in (7, 8, 9):  # Monsoon
            rain_prob = 0.42
            base_temp = 30.0
        elif month in (5, 6):  # Hot summer
            rain_prob = 0.10
            base_temp = 38.5
        elif month in (12, 1, 2):  # Winter
            rain_prob = 0.08
            base_temp = 17.5
        else:  # Spring / Autumn
            rain_prob = 0.12
            base_temp = 27.5

        temp_c = round(float(base_temp + rng.normal(0.0, 2.8)), 1)
        u = float(rng.random())
        if u < rain_prob * 0.32:
            condition = "HEAVY_RAIN"
            precip_mm = round(float(rng.uniform(18.0, 55.0)), 1)
            demand_mult = 0.84
            delay_mult = 1.35
        elif u < rain_prob:
            condition = "RAIN"
            precip_mm = round(float(rng.uniform(2.0, 17.5)), 1)
            demand_mult = 0.93
            delay_mult = 1.18
        elif temp_c >= 40.0:
            condition = "HEATWAVE"
            precip_mm = 0.0
            demand_mult = 0.90
            delay_mult = 1.08
        elif rng.random() < 0.30:
            condition = "CLOUDY"
            precip_mm = 0.0
            demand_mult = 1.02
            delay_mult = 1.02
        else:
            condition = "CLEAR"
            precip_mm = 0.0
            demand_mult = 1.00
            delay_mult = 1.00

        # Weekend + rain increases traffic congestion around venues
        base_traffic = 1.15 if dow in (4, 5, 6) else 1.05
        traffic_idx = round(
            float(np.clip(base_traffic * delay_mult + rng.normal(0.0, 0.06), 0.95, 1.85)),
            2,
        )

        rows.append(
            {
                "date": cur_date.isoformat(),
                "city": "Metro-NCR-Zone",
                "weather_condition": condition,
                "temp_c": temp_c,
                "precipitation_mm": precip_mm,
                "traffic_congestion_index": traffic_idx,
                "demand_multiplier": demand_mult,
                "retrieval_delay_multiplier": delay_mult,
                "data_origin": "synthetic_calibrated_seasonal_profile",
                "is_synthetic": True,
            }
        )

    return pd.DataFrame(rows)
