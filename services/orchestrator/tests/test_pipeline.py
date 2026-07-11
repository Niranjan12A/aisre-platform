"""Tests for the orchestrator's pipeline calling logic, using respx to mock
the downstream HTTP calls to anomaly-detection, forecasting, and
incident-copilot -- no real network calls or live services required."""
from __future__ import annotations

import httpx
import pytest
import respx

from app.config import settings
from app.pipeline import run_scenario


@pytest.mark.asyncio
@respx.mock
async def test_run_scenario_happy_path_calls_all_three_services() -> None:
    anomaly_route = respx.post(f"{settings.anomaly_detection_url}/predict").mock(
        return_value=httpx.Response(
            200,
            json={
                "service_name": "checkout-api",
                "model_version": "test",
                "results": [
                    {
                        "index": 0,
                        "anomaly_score": 0.42,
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
    forecast_route = respx.post(f"{settings.forecasting_url}/forecast").mock(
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
    copilot_route = respx.post(f"{settings.incident_copilot_url}/analyze-incident").mock(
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

    async with httpx.AsyncClient() as client:
        result = await run_scenario(client, "cpu_spike", "checkout-api", mock_copilot=False)

    assert anomaly_route.called
    assert forecast_route.called
    assert copilot_route.called

    assert result.overall_ok is True
    assert len(result.stages) == 3
    assert result.stages[0].stage == "anomaly-detection"
    assert result.stages[1].stage == "forecasting"
    assert result.stages[2].stage == "incident-copilot"
    assert all(stage.ok for stage in result.stages)


@pytest.mark.asyncio
@respx.mock
async def test_run_scenario_handles_downstream_failure_gracefully() -> None:
    respx.post(f"{settings.anomaly_detection_url}/predict").mock(
        return_value=httpx.Response(500, text="internal error")
    )
    respx.post(f"{settings.forecasting_url}/forecast").mock(
        return_value=httpx.Response(
            200,
            json={
                "metric_name": "cpu_pct",
                "horizon": 5,
                "forecast": [],
                "risk_flag": False,
                "risk_reason": None,
                "projected_breach_step": None,
                "model_type": "naive_trend",
            },
        )
    )
    respx.post(f"{settings.incident_copilot_url}/analyze-incident").mock(
        return_value=httpx.Response(
            200,
            json={
                "service_name": "checkout-api",
                "severity": "critical",
                "probable_root_cause": "unknown",
                "correlation_summary": "no anomaly signal available",
                "remediation_steps": ["investigate manually"],
                "postmortem_draft": "# Postmortem",
                "mode": "mock",
                "model": None,
            },
        )
    )

    async with httpx.AsyncClient() as client:
        result = await run_scenario(client, "cpu_spike", "checkout-api")

    assert result.overall_ok is False
    anomaly_stage = next(s for s in result.stages if s.stage == "anomaly-detection")
    assert anomaly_stage.ok is False
    assert "500" in (anomaly_stage.error or "")

    # Downstream stages should still have been attempted despite the earlier failure
    copilot_stage = next(s for s in result.stages if s.stage == "incident-copilot")
    assert copilot_stage.ok is True


@pytest.mark.asyncio
@respx.mock
async def test_run_scenario_handles_connection_error() -> None:
    respx.post(f"{settings.anomaly_detection_url}/predict").mock(
        side_effect=httpx.ConnectError("connection refused")
    )
    respx.post(f"{settings.forecasting_url}/forecast").mock(
        side_effect=httpx.ConnectError("connection refused")
    )
    respx.post(f"{settings.incident_copilot_url}/analyze-incident").mock(
        side_effect=httpx.ConnectError("connection refused")
    )

    async with httpx.AsyncClient() as client:
        result = await run_scenario(client, "memory_leak", "inventory-service")

    assert result.overall_ok is False
    for stage in result.stages:
        assert stage.ok is False
        assert "ConnectError" in (stage.error or "")


@pytest.mark.asyncio
@respx.mock
async def test_run_scenario_appends_mock_query_param_when_requested() -> None:
    respx.post(f"{settings.anomaly_detection_url}/predict").mock(
        return_value=httpx.Response(
            200,
            json={"service_name": "x", "model_version": "t", "results": [], "anomaly_count": 0, "evaluated_count": 0},
        )
    )
    respx.post(f"{settings.forecasting_url}/forecast").mock(
        return_value=httpx.Response(
            200,
            json={
                "metric_name": "cpu_pct",
                "horizon": 5,
                "forecast": [],
                "risk_flag": False,
                "risk_reason": None,
                "projected_breach_step": None,
                "model_type": "naive_trend",
            },
        )
    )
    copilot_route = respx.post(
        f"{settings.incident_copilot_url}/analyze-incident", params={"mock": "true"}
    ).mock(
        return_value=httpx.Response(
            200,
            json={
                "service_name": "x",
                "severity": "critical",
                "probable_root_cause": "mocked",
                "correlation_summary": "mocked",
                "remediation_steps": [],
                "postmortem_draft": "",
                "mode": "mock",
                "model": None,
            },
        )
    )

    async with httpx.AsyncClient() as client:
        result = await run_scenario(client, "error_storm", "auth-service", mock_copilot=True)

    assert copilot_route.called
    assert result.stages[2].data["mode"] == "mock"
