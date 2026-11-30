"""Replay a sample of synthetic operational_events into local NDJSON spool or Kafka for streaming demos."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import pandas as pd


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=500)
    parser.add_argument("--spool-dir", default="data/raw/stream_spool")
    args = parser.parse_args()

    df = pd.read_parquet("data/synthetic/operational_events.parquet").head(args.limit)
    out_dir = Path(args.spool_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / "sample_replay.jsonl"
    with out_file.open("w", encoding="utf-8") as fh:
        for rec in df.to_dict("records"):
            fh.write(json.dumps(rec, default=str) + "\n")
    print(f"Replayed {len(df)} events to {out_file}")


if __name__ == "__main__":
    main()
