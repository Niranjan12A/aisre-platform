"""Pydantic request/response schemas for the Forecasting service."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class HistoryPoint(BaseModel):
    value: float = Field(..., description="Metric value, e.g. disk_usage_pct")

    @field_validator("value")
    @classmethod
    def _finite(cls, v: float) -> float:
        if v != v or v in (float("inf"), float("-inf")):
            raise ValueError("value must be a finite number")
        return v


class ForecastRequest(BaseModel):
    metric_name: str = Field(default="disk_usage_pct", description="Name of the metric being forecast")
    history: list[float] = Field(
        ..., min_length=10, max_length=5000, description="Chronologically ordered historical values"
    )
    horizon: int = Field(default=24, ge=1, le=500, description="Number of future steps to forecast")
    seasonal_periods: int | None = Field(
        default=None, ge=2, description="Override seasonal period; auto-selected if omitted"
    )
    critical_threshold: float = Field(
        default=90.0, description="Value above which capacity/failure risk is flagged"
    )

    @field_validator("history")
    @classmethod
    def _history_finite(cls, v: list[float]) -> list[float]:
        for x in v:
            if x != x or x in (float("inf"), float("-inf")):
                raise ValueError("history values must be finite numbers")
        return v


class ForecastPoint(BaseModel):
    step: int
    forecast: float
    lower_bound: float
    upper_bound: float


class ForecastResponse(BaseModel):
    metric_name: str
    horizon: int
    forecast: list[ForecastPoint]
    risk_flag: bool
    risk_reason: str | None = None
    projected_breach_step: int | None = Field(
        default=None, description="First forecast step where the metric crosses critical_threshold, if any"
    )
    model_type: Literal["holt_winters_additive", "holt_winters_simple", "naive_trend"]


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
