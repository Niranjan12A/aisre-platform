"""Tests for the orchestrator's FastAPI endpoints, mocking downstream HTTP
calls with respx so no real backend services are required."""
from __future__ import annotations

import httpx
import respx
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app

client = TestClient(app)


def test_health_endpoint() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_list_scenarios_endpoint() -> None:
    response = client.get("/api/scenarios")
    assert response.status_code == 200
    body = response.json()
    assert len(body["scenarios"]) == 4
    ids = {s["id"] for s in body["scenarios"]}
    assert ids == {"cpu_spike", "memory_leak", "latency_degradation", "error_storm"}


def test_metrics_endpoint_exposes_prometheus_format() -> None:
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "text/plain" in response.headers["content-type"]


def test_run_scenario_rejects_unknown_scenario() -> None:
    response = client.post("/api/run-scenario", json={"scenario": "not_a_real_scenario"})
    assert response.status_code == 422  # pydantic Literal validation


@respx.mock
def test_run_scenario_end_to_end_with_mocked_backends() -> None:
    respx.post(f"{settings.anomaly_detection_url}/predict").mock(
        return_value=httpx.Response(
            200,
            json={
                "service_name": "checkout-api",
                "model_version": "test",
                "results": [
                    {
                        "index": 0,
                        "anomaly_score": 0.5,
                        "is_anomaly": True,
                        "verdict": "anomaly",
                        "contributing_metrics": ["cpu_pct"],
                    }
                ],
                "anomaly_count": 1,
                "evaluated_count": 1,
            },
        )
    )
    respx.post(f"{settings.forecasting_url}/forecast").mock(
        return_value=httpx.Response(
            200,
            json={
                "metric_name": "cpu_pct",
                "horizon": 12,
                "forecast": [{"step": 1, "forecast": 96.0, "lower_bound": 90.0, "upper_bound": 100.0}],
                "risk_flag": True,
                "risk_reason": "projected breach",
                "projected_breach_step": 1,
                "model_type": "holt_winters_additive",
            },
        )
    )
    respx.post(f"{settings.incident_copilot_url}/analyze-incident").mock(
        return_value=httpx.Response(
            200,
            json={
                "service_name": "checkout-api",
                "severity": "critical",
                "probable_root_cause": "CPU saturation",
                "correlation_summary": "correlated",
                "remediation_steps": ["scale out"],
                "postmortem_draft": "# Postmortem",
                "mode": "mock",
                "model": None,
            },
        )
    )

    response = client.post(
        "/api/run-scenario",
        json={"scenario": "cpu_spike", "service_name": "checkout-api", "mock_copilot": False},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["overall_ok"] is True
    assert len(body["stages"]) == 3


def test_dashboard_index_is_served() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "AISRE" in response.text
