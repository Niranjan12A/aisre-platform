"""Unit tests for the model loading / scoring logic."""
from __future__ import annotations

import numpy as np

from app.model_loader import FEATURE_COLUMNS, load_model


def test_load_model_falls_back_gracefully_when_no_artifact() -> None:
    loaded = load_model(path="/nonexistent/path/model.joblib")
    assert loaded.is_fallback is True
    assert loaded.feature_columns == FEATURE_COLUMNS


def test_score_batch_returns_correct_shapes() -> None:
    loaded = load_model(path="/nonexistent/path/model.joblib")
    X = np.array(
        [
            [30.0, 40.0, 100.0, 0.5, 400.0],
            [95.0, 90.0, 3000.0, 50.0, 5.0],
        ]
    )
    scores, is_anomaly = loaded.score_batch(X)
    assert scores.shape == (2,)
    assert is_anomaly.shape == (2,)
    assert scores.dtype.kind == "f"
    assert is_anomaly.dtype == bool


def test_heuristic_flags_extreme_values_as_anomalous() -> None:
    loaded = load_model(path="/nonexistent/path/model.joblib")
    X = np.array([[99.9, 99.0, 9000.0, 95.0, 0.0]])
    scores, is_anomaly = loaded.score_batch(X)
    assert bool(is_anomaly[0]) is True
    assert scores[0] > 0


def test_heuristic_does_not_flag_typical_values() -> None:
    loaded = load_model(path="/nonexistent/path/model.joblib")
    X = np.array([[35.0, 45.0, 110.0, 0.4, 400.0]])
    _, is_anomaly = loaded.score_batch(X)
    assert bool(is_anomaly[0]) is False
