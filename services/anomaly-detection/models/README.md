# models/

Trained model artifacts (`isolation_forest.joblib`) are generated locally and
are **gitignored** — they are not committed to the repository.

To generate one:

```bash
python scripts/generate_synthetic_data.py --out data/synthetic_metrics.csv
python scripts/train_model.py --data data/synthetic_metrics.csv --out models/isolation_forest.joblib
```

If no artifact is present, the service automatically falls back to a small
heuristic scorer so it still boots and responds (see `app/model_loader.py`).
This keeps `make up` / CI green out of the box while still letting you train
and swap in a real model for the LinkedIn demo.
