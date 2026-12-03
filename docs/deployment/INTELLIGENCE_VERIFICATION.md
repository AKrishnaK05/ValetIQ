# Reproduce Phase 6 intelligence

Use the pinned research config and a new ignored output directory. The checked-in legacy evaluation report and bundles are historical evidence.

```powershell
$root = 'data/warehouse/phase06-local'
python -B data_generation/generate_dataset.py --config data_generation/config.intelligence_research.yaml --output-dir "$root/dataset"
python -B -m machine_learning.evaluation.phase06 "$root/dataset/stream_events.v1.jsonl" "$root/models" --start 2025-05-01 --train-end 2025-05-29 --validation-end 2025-06-12 --end 2025-06-26
python -B -m machine_learning.optimization.simulation "$root/simulation.json"
python -B infrastructure/testing/verify_intelligence_stack.py
```

The research run used Python 3.11.5, LightGBM 4.6.0, NumPy 1.26.4, pandas 2.2.1, scikit-learn 1.7.1 and SciPy 1.16.1. Install the generator requirements for Parquet generation. Each publication directory records training parameters, dataset hash, versions, metric slices, calibration and artifact checksums. The simulator uses identical seeded input per policy and stores every replication and summary. The Docker verifier uses a disposable project with PostgreSQL, Redis, Kafka, Spark and the Phase 5 publisher. It removes its containers and preserves its volumes.
