"""
End-to-End Local Batch Runner for ValetIQ Medallion Lake & Data Warehouse.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
import time

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from data_engineering.pipelines.bronze_ingest import run_bronze_ingest
from data_engineering.pipelines.data_quality import run_data_quality_checks
from data_engineering.pipelines.gold_warehouse import run_gold_warehouse
from data_engineering.pipelines.silver_transform import run_silver_transform


def main() -> None:
    t0 = time.perf_counter()
    print("[1/4] Bronze Ingest...", flush=True)
    bronze_counts = run_bronze_ingest()

    print("[2/4] Silver Transform & Deduplication...", flush=True)
    silver_counts = run_silver_transform()

    print("[3/4] Gold Star Schema & ML Feature Marts...", flush=True)
    gold_counts = run_gold_warehouse()

    print("[4/4] Data Quality Gate...", flush=True)
    dq = run_data_quality_checks()
    print(json.dumps({"bronze": bronze_counts, "silver": silver_counts, "gold": gold_counts, "dq": dq}, indent=2))
    print(f"Medallion Pipeline finished in {time.perf_counter() - t0:.2f}s", flush=True)
    if not dq["all_checks_passed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
