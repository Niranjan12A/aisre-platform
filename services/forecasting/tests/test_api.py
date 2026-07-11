"""Tests for the Forecasting FastAPI service."""
from __future__ import annotations

import math

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _synthetic_history(n: int = 60, base: float = 50.0, slope: float = 0.0) -> list[float]:
    return [base + slope * i + 2.0 * math.sin(i / 4.0) for i in range(n)]


def test_health_endpoint() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_root_endpoint() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["service"] == "forecasting"


def test_metrics_endpoint_exposes_prometheus_format() -> None:
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "text/plain" in response.headers["content-type"]
    assert "forecast_requests_total" in response.text


def test_forecast_returns_correct_horizon_length() -> None:
    payload = {
        "metric_name": "disk_usage_pct",
        "history": _synthetic_history(80),
        "horizon": 12,
        "critical_threshold": 90.0,
    }
    response = client.post("/forecast", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["horizon"] == 12
    assert len(body["forecast"]) == 12
    for i, point in enumerate(body["forecast"]):
        assert point["step"] == i + 1
        assert point["lower_bound"] <= point["forecast"] <= point["upper_bound"]


def test_forecast_flags_risk_when_trending_toward_threshold() -> None:
    # Strong upward trend should cross the low critical threshold within horizon
    payload = {
        "metric_name": "disk_usage_pct",
        "history": _synthetic_history(60, base=50.0, slope=1.5),
        "horizon": 20,
        "critical_threshold": 70.0,
    }
    response = client.post("/forecast", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["risk_flag"] is True
    assert body["risk_reason"] is not None
    assert body["projected_breach_step"] is not None


def test_forecast_no_risk_for_flat_stable_series() -> None:
    payload = {
        "metric_name": "disk_usage_pct",
        "history": _synthetic_history(60, base=30.0, slope=0.0),
        "horizon": 10,
        "critical_threshold": 95.0,
    }
    response = client.post("/forecast", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["risk_flag"] is False
    assert body["projected_breach_step"] is None


def test_forecast_validates_minimum_history_length() -> None:
    payload = {"metric_name": "disk_usage_pct", "history": [1.0, 2.0, 3.0], "horizon": 5}
    response = client.post("/forecast", json=payload)
    # Pydantic min_length=10 rejects before it even reaches the handler's own check
    assert response.status_code == 422


def test_forecast_validates_horizon_bounds() -> None:
    payload = {"metric_name": "disk_usage_pct", "history": _synthetic_history(20), "horizon": 0}
    response = client.post("/forecast", json=payload)
    assert response.status_code == 422


def test_forecast_rejects_non_finite_history_values() -> None:
    # Python's json module can serialize NaN (non-standard JSON extension),
    # but httpx's json= kwarg cannot round-trip it via requests' encoder, so
    # we build the raw request body ourselves to exercise server-side
    # validation of non-finite floats end-to-end.
    history = _synthetic_history(20)
    history[5] = float("nan")
    body = (
        '{"metric_name": "disk_usage_pct", "history": ['
        + ",".join("NaN" if x != x else repr(x) for x in history)
        + '], "horizon": 5}'
    )
    response = client.post(
        "/forecast", content=body, headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 422


def test_forecast_model_type_is_reported() -> None:
    payload = {"metric_name": "disk_usage_pct", "history": _synthetic_history(60), "horizon": 5}
    response = client.post("/forecast", json=payload)
    assert response.status_code == 200
    assert response.json()["model_type"] in ("holt_winters_additive", "holt_winters_simple", "naive_trend")
