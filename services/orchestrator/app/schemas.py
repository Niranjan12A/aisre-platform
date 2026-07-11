"""Pydantic schemas for the orchestrator's demo-scenario pipeline."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

ScenarioName = Literal["cpu_spike", "memory_leak", "latency_degradation", "error_storm"]


class ScenarioRequest(BaseModel):
    scenario: ScenarioName = Field(default="cpu_spike", description="Which built-in synthetic scenario to run")
    service_name: str = Field(default="checkout-api")
    mock_copilot: bool = Field(
        default=False, description="Force the incident-copilot into mock mode for this run"
    )


class PipelineStageResult(BaseModel):
    stage: str
    ok: bool
    latency_ms: float
    data: dict[str, Any] | None = None
    error: str | None = None


class ScenarioResponse(BaseModel):
    scenario: ScenarioName
    service_name: str
    stages: list[PipelineStageResult]
    overall_ok: bool
    total_latency_ms: float
