# Synthetic Data Generation Design & Validation Report

## Methodology
ValetIQ uses a **chronological discrete-event simulator** (`data_generation/generators/simulator.py`) driven by inhomogeneous Poisson arrivals across 7 business types over 548 days (18 months):
- **Physical Slot Mutual Exclusion:** A min-heap releases slots strictly at `handover_timestamp`, preventing simultaneous occupation of the same `space_id` and automatically triggering remote facility spillover when nearest lots fill.
- **Valet Queueing & Congestion Physics:** Valets track shift availability (`MORNING`, `EVENING`, `NIGHT`), `free_at` clocks, and experience speed multipliers. Simultaneous retrievals elevate queue pressure, increasing actual retrieval duration.
- **Causal Reviews & Anomalies:** `waiting_time_rating` correlates negatively with actual retrieval time. Controlled anomalies (~0.4% duplicate events, ~0.3% late events, missing optional fields) are flagged for data-quality pipeline verification without corrupting OLTP invariants.

## Reproducibility
Run from repository root:
```bash
python data_generation/generate_dataset.py --config data_generation/config.yaml --seed 42
```
Validation statistics are written to `data/data_dictionary/dataset_statistics.json`.

## Verified Run Summary (`seed=42`)
- **Duration:** 548 days (`2025-05-01` onward)
- **Scale:** `35` businesses, `55` remote facilities, `3,519` parking spaces, `216` valets, `8,000` customers, `10,000` vehicles
- **Operations:** `120,928` valet sessions (`117,140` completed, `3,788` cancelled), `117,140` parking assignments, `234,280` valet assignments, `117,140` payments, `555,758` notification logs, `46,783` reviews, `1,343,903` operational events
- **Integrity:** `0` physical slot overlaps, `0` temporal ordering violations, `100%` FK integrity
- **Realism:** `retrieval_time_vs_wait_rating_corr = -0.8427`; median stay durations range from `77.5 min` (Cafe) and `101.5 min` (Restaurant) to `698.6 min` (Hotel); `4,792` flagged duplicate events and `3,565` late events injected for streaming deduplication testing.
