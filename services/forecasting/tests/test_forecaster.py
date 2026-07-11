"""Unit tests for the forecasting logic module."""
from __future__ import annotations

import numpy as np

from app.forecaster import assess_risk, fit_and_forecast


def test_fit_and_forecast_shapes() -> None:
    history = [50.0 + 0.1 * i for i in range(50)]
    forecast, lower, upper, model_type = fit_and_forecast(history, horizon=10)
    assert len(forecast) == 10
    assert len(lower) == 10
    assert len(upper) == 10
    assert all(lower[i] <= forecast[i] <= upper[i] for i in range(10))


def test_fit_and_forecast_handles_short_series_with_naive_fallback() -> None:
    history = [10.0, 12.0, 11.0, 13.0]
    forecast, lower, upper, model_type = fit_and_forecast(history, horizon=5)
    assert len(forecast) == 5
    assert model_type == "naive_trend"


def test_fit_and_forecast_handles_constant_series() -> None:
    history = [42.0] * 30
    forecast, lower, upper, model_type = fit_and_forecast(history, horizon=5)
    assert len(forecast) == 5
    assert np.all(np.isfinite(forecast))


def test_assess_risk_flags_breach() -> None:
    forecast = np.array([50.0, 60.0, 92.0, 95.0])
    flagged, reason, step = assess_risk(forecast, critical_threshold=90.0, metric_name="disk_usage_pct")
    assert flagged is True
    assert step == 3
    assert reason is not None


def test_assess_risk_no_breach() -> None:
    forecast = np.array([50.0, 55.0, 58.0])
    flagged, reason, step = assess_risk(forecast, critical_threshold=90.0, metric_name="disk_usage_pct")
    assert flagged is False
    assert reason is None
    assert step is None
