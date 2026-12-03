"""
CLI Entrypoint for Reproducible ValetIQ Synthetic Dataset Generation.

Usage:
    python data_generation/generate_dataset.py --config data_generation/config.yaml
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import time
import numpy as np
import yaml

# Allow running from repo root
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from data_generation.event_export import normalize
from data_engineering.event_contract import encode

from generators.entities import (
    generate_businesses,
    generate_customers_and_vehicles,
    generate_facilities_and_links,
    generate_valet_staff,
)
from generators.public_calibration import generate_weather_calendar
from generators.reviews_events import generate_reviews_and_events
from generators.simulator import run_simulation
from validators.validate_dataset import validate_all


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate ValetIQ synthetic operational dataset.")
    parser.add_argument("--config", default="data_generation/config.yaml", help="Path to YAML config.")
    parser.add_argument("--seed", type=int, default=None, help="Override random seed.")
    parser.add_argument("--output-dir", default=None, help="Override output directory.")
    args = parser.parse_args()

    t0 = time.perf_counter()
    cfg_path = Path(args.config)
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))

    seed = int(args.seed if args.seed is not None else cfg["seed"])
    out_dir = Path(args.output_dir if args.output_dir is not None else cfg["output"]["directory"])
    out_dir.mkdir(parents=True, exist_ok=True)

    rng = np.random.default_rng(seed)
    print(f"[ValetIQ DataGen] Starting generation with seed={seed} -> {out_dir}", flush=True)

    businesses_df = generate_businesses(cfg["entities"]["businesses"], cfg, rng)
    facilities_df, spaces_df, links_df = generate_facilities_and_links(
        cfg["entities"]["facilities"], businesses_df, cfg, rng
    )
    valets_df = generate_valet_staff(businesses_df, cfg, rng)
    customers_df, vehicles_df = generate_customers_and_vehicles(
        cfg["entities"]["customers"], cfg["entities"]["vehicles"], cfg, rng
    )
    weather_df = generate_weather_calendar(
        cfg["simulation"]["start_date"], cfg["simulation"]["duration_days"], rng
    )
    print(f"[ValetIQ DataGen] Entities ready in {time.perf_counter() - t0:.2f}s", flush=True)

    t_sim = time.perf_counter()
    sim_out = run_simulation(
        businesses_df=businesses_df,
        facilities_df=facilities_df,
        links_df=links_df,
        spaces_df=spaces_df,
        valets_df=valets_df,
        customers_df=customers_df,
        vehicles_df=vehicles_df,
        weather_df=weather_df,
        cfg=cfg,
        rng=rng,
    )
    print(f"[ValetIQ DataGen] Simulation ({len(sim_out['sessions_raw']):,} sessions) in {time.perf_counter() - t_sim:.2f}s", flush=True)

    t_rev = time.perf_counter()
    occurrence_by_id = {}
    sessions_df, reviews_df, events_df = generate_reviews_and_events(
        sim_out["sessions_raw"], cfg, rng, occurrence_by_id=occurrence_by_id
    )
    print(f"[ValetIQ DataGen] Reviews & {len(events_df):,} events in {time.perf_counter() - t_rev:.2f}s", flush=True)

    tables = {
        "businesses": businesses_df,
        "parking_facilities": facilities_df,
        "business_facility_links": links_df,
        "parking_spaces": spaces_df,
        "valet_staff": valets_df,
        "customers": customers_df,
        "vehicles": vehicles_df,
        "weather_daily": weather_df,
        "valet_sessions": sessions_df,
        "parking_assignments": sim_out["parking_assignments"],
        "valet_assignments": sim_out["valet_assignments"],
        "payments": sim_out["payments"],
        "notification_logs": sim_out["notification_logs"],
        "reviews": reviews_df,
        "operational_events": events_df,
    }

    formats = cfg["output"]["formats"]
    for name, df in tables.items():
        if "csv" in formats:
            df.to_csv(out_dir / f"{name}.csv", index=False)
        if "parquet" in formats:
            df.to_parquet(out_dir / f"{name}.parquet", index=False)
        print(f"  Exported {name}: {len(df):,} rows")

    stats_path = (out_dir / "dataset_statistics.json" if cfg["output"].get("statistics_in_output")
                  else Path("data/data_dictionary/dataset_statistics.json"))
    stats = validate_all(tables, stats_path)
    elapsed = time.perf_counter() - t0
    print(f"[ValetIQ DataGen] Validation passed={stats['validation_passed']} in {elapsed:.2f}s")
    if not stats["validation_passed"]:
        print("VALIDATION ERRORS:", stats["errors"])
        sys.exit(1)
    businesses_by_session = dict(zip(sessions_df["session_id"], sessions_df["business_id"]))
    with (out_dir / "stream_events.v1.jsonl").open("wb") as output:
        for row in events_df.to_dict("records"):
            event = normalize(row, businesses_by_session[row["session_id"]],
                              occurrence=occurrence_by_id.get(row["event_id"]))
            if event is not None:
                output.write(encode(event) + b"\n")


if __name__ == "__main__":
    main()
