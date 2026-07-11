"""Loads and wraps the trained IsolationForest anomaly-detection artifact.

If no trained model artifact is present (e.g. fresh checkout before running
`make train`), the loader falls back to a small in-memory heuristic model so
the service still boots and responds — this keeps local demos and CI green
without requiring a pre-trained binary to be committed to the repo.
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field

import joblib
import numpy as np

logger = logging.getLogger("anomaly_detection.model_loader")

FEATURE_COLUMNS = [
    "cpu_pct",
    "memory_pct",
    "latency_ms",
    "error_rate_pct",
    "request_volume",
]

DEFAULT_MODEL_PATH = os.environ.get(
    "ANOMALY_MODEL_PATH",
    os.path.join(os.path.dirname(__file__), "..", "models", "isolation_forest.joblib"),
)

# Rough "normal operating range" used only by the heuristic fallback model.
_FALLBACK_RANGES = {
    "cpu_pct": (10, 70),
    "memory_pct": (20, 75),
    "latency_ms": (30, 250),
    "error_rate_pct": (0, 3),
    "request_volume": (20, 1200),
}


@dataclass
class LoadedModel:
    model: object | None
    scaler: object | None
    feature_columns: list[str] = field(default_factory=lambda: list(FEATURE_COLUMNS))
    version: str = "fallback-heuristic-v1"
    is_fallback: bool = True

    def score_batch(self, X: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Returns (anomaly_scores, is_anomaly) for a (n_samples, n_features) array.

        anomaly_scores: higher = more anomalous.
        is_anomaly: boolean array.
        """
        if not self.is_fallback and self.model is not None and self.scaler is not None:
            X_scaled = self.scaler.transform(X)
            # decision_function: higher = more normal. Negate so higher = more anomalous.
            raw_scores = -self.model.decision_function(X_scaled)
            predictions = self.model.predict(X_scaled)
            is_anomaly = predictions == -1
            return raw_scores, is_anomaly

        return self._heuristic_score(X)

    @staticmethod
    def _heuristic_score(X: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        scores = np.zeros(X.shape[0], dtype=float)
        for i, col in enumerate(FEATURE_COLUMNS):
            lo, hi = _FALLBACK_RANGES[col]
            span = max(hi - lo, 1e-6)
            values = X[:, i]
            deviation = np.where(
                values < lo, (lo - values) / span, np.where(values > hi, (values - hi) / span, 0.0)
            )
            scores += deviation
        scores = scores / len(FEATURE_COLUMNS)
        is_anomaly = scores > 0.15
        return scores, is_anomaly


def load_model(path: str | None = None) -> LoadedModel:
    model_path = path or DEFAULT_MODEL_PATH
    model_path = os.path.abspath(model_path)

    if os.path.exists(model_path):
        try:
            artifact = joblib.load(model_path)
            return LoadedModel(
                model=artifact["model"],
                scaler=artifact["scaler"],
                feature_columns=artifact.get("feature_columns", FEATURE_COLUMNS),
                version=artifact.get("trained_at", "unknown"),
                is_fallback=False,
            )
        except Exception:  # noqa: BLE001 - defensive: never let a bad artifact crash boot
            logger.exception("Failed to load model artifact at %s; using fallback heuristic", model_path)

    logger.warning(
        "No trained model artifact found at %s. Using fallback heuristic model. "
        "Run `python scripts/generate_synthetic_data.py` and `python scripts/train_model.py` "
        "to train a real IsolationForest model.",
        model_path,
    )
    return LoadedModel(model=None, scaler=None)
