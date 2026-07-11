"""Tests for the Anomaly Detection FastAPI service."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert "model_loaded" in body


def test_root_endpoint() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["service"] == "anomaly-detection"


def test_metrics_endpoint_exposes_prometheus_format() -> None:
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "text/plain" in response.headers["content-type"]
    assert "anomaly_predict_requests_total" in response.text


def test_predict_normal_window_returns_valid_shape() -> None:
    payload = {
        "service_name": "checkout-api",
        "windows": [
            {
                "cpu_pct": 35.0,
                "memory_pct": 42.0,
                "latency_ms": 110.0,
                "error_rate_pct": 0.5,
                "request_volume": 450.0,
            }
        ],
    }
    response = client.post("/predict", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["service_name"] == "checkout-api"
    assert body["evaluated_count"] == 1
    assert len(body["results"]) == 1

    result = body["results"][0]
    assert result["index"] == 0
    assert isinstance(result["anomaly_score"], float)
    assert result["verdict"] in ("normal", "anomaly")
    assert isinstance(result["is_anomaly"], bool)


def test_predict_extreme_window_is_flagged_anomalous() -> None:
    payload = {
        "windows": [
            {
                "cpu_pct": 99.9,
                "memory_pct": 98.0,
                "latency_ms": 5000.0,
                "error_rate_pct": 80.0,
                "request_volume": 3.0,
            }
        ]
    }
    response = client.post("/predict", json=payload)
    assert response.status_code == 200
    body = response.json()
    result = body["results"][0]
    assert result["is_anomaly"] is True
    assert result["verdict"] == "anomaly"
    assert body["anomaly_count"] == 1


def test_predict_batch_of_multiple_windows() -> None:
    payload = {
        "windows": [
            {
                "cpu_pct": 30.0,
                "memory_pct": 40.0,
                "latency_ms": 100.0,
                "error_rate_pct": 0.3,
                "request_volume": 300.0,
            },
            {
                "cpu_pct": 99.0,
                "memory_pct": 95.0,
                "latency_ms": 4000.0,
                "error_rate_pct": 90.0,
                "request_volume": 1.0,
            },
        ]
    }
    response = client.post("/predict", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["evaluated_count"] == 2
    assert len(body["results"]) == 2


def test_predict_rejects_empty_windows() -> None:
    response = client.post("/predict", json={"windows": []})
    assert response.status_code == 422


def test_predict_rejects_out_of_range_values() -> None:
    payload = {
        "windows": [
            {
                "cpu_pct": 150.0,  # invalid: > 100
                "memory_pct": 40.0,
                "latency_ms": 100.0,
                "error_rate_pct": 0.3,
                "request_volume": 300.0,
            }
        ]
    }
    response = client.post("/predict", json=payload)
    assert response.status_code == 422


def test_predict_rejects_missing_fields() -> None:
    response = client.post("/predict", json={"windows": [{"cpu_pct": 10.0}]})
    assert response.status_code == 422
