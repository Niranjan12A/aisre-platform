# models/

The forecasting service fits Holt-Winters exponential smoothing on the
history supplied in each `/forecast` request, so no persisted model artifact
is required to serve requests.

`scripts/train_model.py` is provided as a reference offline-training
workflow — it fits parameters against the bundled synthetic dataset and
writes them to `holt_winters_params.json` (gitignored) for inspection.

```bash
python scripts/generate_synthetic_history.py --out data/synthetic_history.csv
python scripts/train_model.py --data data/synthetic_history.csv --out models/holt_winters_params.json
```
