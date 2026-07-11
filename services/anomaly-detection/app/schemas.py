"""Pydantic request/response schemas for the Anomaly Detection service."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class MetricsWindow(BaseModel):
    """A single point-in-time window of infrastructure metrics.

    All values are expected to be SYNTHETIC/SIMULATED for demo purposes.
    """

    cpu_pct: float = Field(..., ge=0, le=100, description="CPU utilization percentage")
    memory_pct: float = Field(..., ge=0, le=100, description="Memory utilization percentage")
    latency_ms: float = Field(..., ge=0, description="p99 request latency in milliseconds")
    error_rate_pct: float = Field(..., ge=0, le=100, description="Error rate percentage")
    request_volume: float = Field(..., ge=0, description="Requests per sampling interval")

    @field_validator("cpu_pct", "memory_pct", "latency_ms", "error_rate_pct", "request_volume")
    @classmethod
    def _finite(cls, v: float) -> float:
        if v != v or v in (float("inf"), float("-inf")):  # NaN / inf check
            raise ValueError("value must be a finite number")
        return v


class PredictRequest(BaseModel):
    """One or more metric windows to score. A batch of size 1 is a single-point check."""

    windows: list[MetricsWindow] = Field(..., min_length=1, max_length=500)
    service_name: str | None = Field(default=None, description="Optional service identifier for logging/labels")


class WindowVerdict(BaseModel):
    index: int
    anomaly_score: float = Field(..., description="Higher = more anomalous. Roughly in [-0.5, 0.5].")
    is_anomaly: bool
    verdict: Literal["normal", "anomaly"]
    contributing_metrics: list[str] = Field(
        default_factory=list, description="Metrics that deviate most from training distribution"
    )


class PredictResponse(BaseModel):
    service_name: str | None
    model_version: str
    results: list[WindowVerdict]
    anomaly_count: int
    evaluated_count: int


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    model_loaded: bool
    model_version: str | None = None
