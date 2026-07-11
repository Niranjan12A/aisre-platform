"""Pydantic request/response schemas for the Incident Copilot service."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class AnomalySignal(BaseModel):
    """Optional output from the anomaly-detection service to correlate against."""

    is_anomaly: bool
    anomaly_score: float | None = None
    contributing_metrics: list[str] = Field(default_factory=list)


class ForecastSignal(BaseModel):
    """Optional output from the forecasting service to correlate against."""

    risk_flag: bool
    risk_reason: str | None = None
    projected_breach_step: int | None = None


class IncidentAnalysisRequest(BaseModel):
    """A simulated alert + log snippet, optionally enriched with signals from
    the anomaly-detection and forecasting services. Everything here is
    SYNTHETIC / SIMULATED demo data — no real incident data.
    """

    alert_title: str = Field(..., min_length=1, max_length=300)
    alert_description: str = Field(default="", max_length=4000)
    service_name: str = Field(default="unknown-service", max_length=200)
    severity: str = Field(default="warning", pattern="^(info|warning|critical)$")
    log_snippet: str = Field(default="", max_length=8000, description="Simulated recent log lines")
    anomaly_signal: AnomalySignal | None = None
    forecast_signal: ForecastSignal | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class IncidentAnalysisResponse(BaseModel):
    service_name: str
    severity: str
    probable_root_cause: str
    correlation_summary: str
    remediation_steps: list[str]
    postmortem_draft: str
    mode: str = Field(description="'live' if answered by Claude, 'mock' if generated without an API key")
    model: str | None = None


class HealthResponse(BaseModel):
    status: str
    anthropic_configured: bool
    mode: str
