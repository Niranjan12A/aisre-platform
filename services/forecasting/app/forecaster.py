"""Forecasting logic: fits Holt-Winters exponential smoothing on the provided
history and produces a point forecast + approximate confidence interval +
capacity/failure risk flag.

Fitting is done at request time on the caller-supplied history (rather than
loading a single static model artifact) because forecasting endpoints in
practice are given a fresh window of recent history per call. A
`scripts/train_model.py` companion script is still provided to demonstrate
an offline training workflow and to sanity-check parameter choices against
the bundled synthetic dataset.
"""
from __future__ import annotations

import logging

import numpy as np

logger = logging.getLogger("forecasting.forecaster")

try:
    from statsmodels.tsa.holtwinters import ExponentialSmoothing

    _STATSMODELS_AVAILABLE = True
except Exception:  # pragma: no cover - defensive import guard
    _STATSMODELS_AVAILABLE = False


def _naive_trend_forecast(history: np.ndarray, horizon: int) -> tuple[np.ndarray, float]:
    """Simple linear-trend fallback used when statsmodels fitting is not viable
    (e.g. too little history, or a degenerate/constant series)."""
    n = len(history)
    x = np.arange(n)
    if n >= 2 and np.std(history) > 1e-9:
        slope, intercept = np.polyfit(x, history, 1)
    else:
        slope, intercept = 0.0, float(history[-1]) if n else 0.0

    future_x = np.arange(n, n + horizon)
    forecast = slope * future_x + intercept
    resid_std = float(np.std(history - (slope * x + intercept))) if n > 1 else 1.0
    return forecast, max(resid_std, 1e-6)


def fit_and_forecast(
    history: list[float],
    horizon: int,
    seasonal_periods: int | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, str]:
    """Returns (point_forecast, lower_bound, upper_bound, model_type)."""
    series = np.asarray(history, dtype=float)
    n = len(series)

    # Auto-select a seasonal period if not given: prefer a daily-like cycle
    # if we have at least 2 full cycles of history, else fall back to no
    # seasonality.
    if seasonal_periods is None:
        candidate = min(24, n // 3) if n >= 24 else 0
        seasonal_periods = candidate if candidate >= 2 else None

    model_type = "naive_trend"
    forecast: np.ndarray
    resid_std: float

    if _STATSMODELS_AVAILABLE and n >= 10:
        try:
            if seasonal_periods and n >= 2 * seasonal_periods:
                model = ExponentialSmoothing(
                    series,
                    trend="add",
                    seasonal="add",
                    seasonal_periods=seasonal_periods,
                    initialization_method="estimated",
                )
                fit = model.fit(optimized=True)
                forecast = np.asarray(fit.forecast(horizon))
                resid = series - np.asarray(fit.fittedvalues)
                resid_std = float(np.nanstd(resid)) or 1.0
                model_type = "holt_winters_additive"
            else:
                model = ExponentialSmoothing(
                    series,
                    trend="add",
                    seasonal=None,
                    initialization_method="estimated",
                )
                fit = model.fit(optimized=True)
                forecast = np.asarray(fit.forecast(horizon))
                resid = series - np.asarray(fit.fittedvalues)
                resid_std = float(np.nanstd(resid)) or 1.0
                model_type = "holt_winters_simple"
        except Exception:  # noqa: BLE001 - fall back safely on any fitting issue
            logger.warning("Holt-Winters fit failed; falling back to naive trend model", exc_info=True)
            forecast, resid_std = _naive_trend_forecast(series, horizon)
            model_type = "naive_trend"
    else:
        forecast, resid_std = _naive_trend_forecast(series, horizon)
        model_type = "naive_trend"

    # Widening confidence interval with forecast horizon (sqrt(t) scaling,
    # a standard random-walk-style approximation).
    steps = np.arange(1, horizon + 1)
    band = 1.96 * resid_std * np.sqrt(steps)
    lower = forecast - band
    upper = forecast + band

    return forecast, lower, upper, model_type


def assess_risk(
    forecast: np.ndarray, critical_threshold: float, metric_name: str
) -> tuple[bool, str | None, int | None]:
    """Flags capacity-exhaustion / failure risk if the point forecast crosses
    the critical threshold at any point in the horizon."""
    breaches = np.where(forecast >= critical_threshold)[0]
    if len(breaches) == 0:
        return False, None, None

    first_breach_step = int(breaches[0]) + 1
    reason = (
        f"Forecast for '{metric_name}' is projected to reach or exceed the critical threshold "
        f"({critical_threshold}) at step {first_breach_step} of the forecast horizon."
    )
    return True, reason, first_breach_step
