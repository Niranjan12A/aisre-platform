"""Pipeline orchestration: given a scenario name, calls the anomaly-detection
service, then the forecasting service, then the incident-copilot service (in
that order, feeding results forward), and returns a unified response.

Uses a single shared httpx.AsyncClient (injected) so it is easy to swap out /
mock in tests via dependency injection, and so we don't create a new
connection pool per request.
"""
from __future__ import annotations

import time
from typing import Any

import httpx

from app.config import settings
from app.scenarios import get_scenario
from app.schemas import PipelineStageResult, ScenarioResponse


async def _call_stage(
    client: httpx.AsyncClient, stage_name: str, method: str, url: str, **kwargs: Any
) -> PipelineStageResult:
    start = time.perf_counter()
    try:
        response = await client.request(method, url, **kwargs)
        latency_ms = (time.perf_counter() - start) * 1000
        response.raise_for_status()
        return PipelineStageResult(
            stage=stage_name, ok=True, latency_ms=round(latency_ms, 2), data=response.json()
        )
    except httpx.HTTPStatusError as exc:
        latency_ms = (time.perf_counter() - start) * 1000
        return PipelineStageResult(
            stage=stage_name,
            ok=False,
            latency_ms=round(latency_ms, 2),
            error=f"HTTP {exc.response.status_code}: {exc.response.text[:300]}",
        )
    except httpx.HTTPError as exc:
        latency_ms = (time.perf_counter() - start) * 1000
        return PipelineStageResult(
            stage=stage_name, ok=False, latency_ms=round(latency_ms, 2), error=f"{type(exc).__name__}: {exc}"
        )


async def run_scenario(
    client: httpx.AsyncClient, scenario_name: str, service_name: str, mock_copilot: bool = False
) -> ScenarioResponse:
    """Runs the full pipeline: anomaly-detection -> forecasting -> incident-copilot."""
    pipeline_start = time.perf_counter()
    scenario = get_scenario(scenario_name)
    stages: list[PipelineStageResult] = []

    # 1. Anomaly detection
    anomaly_stage = await _call_stage(
        client,
        "anomaly-detection",
        "POST",
        f"{settings.anomaly_detection_url}/predict",
        json={"service_name": service_name, "windows": [scenario["metrics_window"]]},
    )
    stages.append(anomaly_stage)

    anomaly_signal = None
    if anomaly_stage.ok and anomaly_stage.data:
        results = anomaly_stage.data.get("results", [])
        if results:
            first = results[0]
            anomaly_signal = {
                "is_anomaly": first.get("is_anomaly", False),
                "anomaly_score": first.get("anomaly_score"),
                "contributing_metrics": first.get("contributing_metrics", []),
            }

    # 2. Forecasting
    forecast_stage = await _call_stage(
        client,
        "forecasting",
        "POST",
        f"{settings.forecasting_url}/forecast",
        json={
            "metric_name": scenario["history_metric"],
            "history": scenario["history"],
            "horizon": scenario["horizon"],
            "critical_threshold": scenario["critical_threshold"],
        },
    )
    stages.append(forecast_stage)

    forecast_signal = None
    if forecast_stage.ok and forecast_stage.data:
        forecast_signal = {
            "risk_flag": forecast_stage.data.get("risk_flag", False),
            "risk_reason": forecast_stage.data.get("risk_reason"),
            "projected_breach_step": forecast_stage.data.get("projected_breach_step"),
        }

    # 3. Incident copilot
    copilot_payload: dict[str, Any] = {
        "alert_title": scenario["alert_title"],
        "alert_description": scenario["alert_description"],
        "service_name": service_name,
        "severity": "critical",
        "log_snippet": scenario["log_snippet"],
        "metadata": {"scenario": scenario_name, "synthetic": True},
    }
    if anomaly_signal is not None:
        copilot_payload["anomaly_signal"] = anomaly_signal
    if forecast_signal is not None:
        copilot_payload["forecast_signal"] = forecast_signal

    copilot_url = f"{settings.incident_copilot_url}/analyze-incident"
    if mock_copilot:
        copilot_url += "?mock=true"

    copilot_stage = await _call_stage(client, "incident-copilot", "POST", copilot_url, json=copilot_payload)
    stages.append(copilot_stage)

    total_latency_ms = (time.perf_counter() - pipeline_start) * 1000
    overall_ok = all(stage.ok for stage in stages)

    return ScenarioResponse(
        scenario=scenario_name,  # type: ignore[arg-type]
        service_name=service_name,
        stages=stages,
        overall_ok=overall_ok,
        total_latency_ms=round(total_latency_ms, 2),
    )
