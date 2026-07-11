"""Tests for the Incident Copilot FastAPI service (mock mode only — no
ANTHROPIC_API_KEY required)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def _clear_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("COPILOT_MOCK_MODE", raising=False)


def test_health_endpoint_reports_mock_mode_without_key() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["anthropic_configured"] is False
    assert body["mode"] == "mock"


def test_root_endpoint() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["service"] == "incident-copilot"


def test_metrics_endpoint_exposes_prometheus_format() -> None:
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "text/plain" in response.headers["content-type"]


def test_analyze_incident_returns_mock_response() -> None:
    payload = {
        "alert_title": "High error rate on checkout-api",
        "alert_description": "Error rate exceeded 15% (synthetic demo alert).",
        "service_name": "checkout-api",
        "severity": "critical",
        "log_snippet": "ERROR checkout-api: connection pool exhausted",
        "anomaly_signal": {
            "is_anomaly": True,
            "anomaly_score": 0.4,
            "contributing_metrics": ["latency_ms", "error_rate_pct"],
        },
        "forecast_signal": {
            "risk_flag": True,
            "risk_reason": "DB pool projected to exhaust within 15 minutes.",
            "projected_breach_step": 6,
        },
    }
    response = client.post("/analyze-incident", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "mock"
    assert body["service_name"] == "checkout-api"
    assert body["severity"] == "critical"
    assert body["probable_root_cause"]
    assert body["remediation_steps"]
    assert "Summary" in body["postmortem_draft"]


def test_analyze_incident_minimal_payload() -> None:
    response = client.post("/analyze-incident", json={"alert_title": "Simple alert"})
    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "mock"


def test_analyze_incident_query_param_forces_mock() -> None:
    response = client.post(
        "/analyze-incident?mock=true", json={"alert_title": "Force mock test"}
    )
    assert response.status_code == 200
    assert response.json()["mode"] == "mock"


def test_analyze_incident_rejects_missing_alert_title() -> None:
    response = client.post("/analyze-incident", json={"service_name": "svc"})
    assert response.status_code == 422


def test_analyze_incident_rejects_invalid_severity() -> None:
    response = client.post(
        "/analyze-incident", json={"alert_title": "test", "severity": "not-a-real-severity"}
    )
    assert response.status_code == 422
