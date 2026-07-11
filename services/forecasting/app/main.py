"""Forecasting FastAPI service.

Uses statsmodels Holt-Winters exponential smoothing (with a naive-trend
fallback) fit on synthetic/simulated historical resource-usage data to
forecast future values and flag capacity-exhaustion / failure risk.
"""
from __future__ import annotations

import logging
import math
import time

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

from app.forecaster import assess_risk, fit_and_forecast
from app.schemas import ForecastPoint, ForecastRequest, ForecastResponse, HealthResponse

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("forecasting")


def _sanitize_non_finite(value):
    """Recursively replace NaN/Infinity with a JSON-safe string so validation
    error bodies (which may echo back invalid client input) never fail to
    serialize. Standard JSON has no NaN/Infinity literal, and rejecting the
    request already communicates the problem to the caller."""
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return "non-finite"
        return value
    if isinstance(value, dict):
        return {k: _sanitize_non_finite(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_sanitize_non_finite(v) for v in value]
    return value

app = FastAPI(
    title="AISRE Forecasting Service",
    description=(
        "Forecasts future infrastructure resource usage and flags capacity-exhaustion / "
        "failure risk using Holt-Winters exponential smoothing on synthetic data."
    ),
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    # exc.errors() may contain non-JSON-safe values (NaN/Infinity echoed from
    # the client's own payload, or raw exception objects in `ctx`).
    # jsonable_encoder() with a fallback default handles the exception
    # objects; _sanitize_non_finite then strips any NaN/Infinity floats.
    safe_errors = jsonable_encoder(exc.errors(), custom_encoder={Exception: str})
    return JSONResponse(
        status_code=422,
        content={"detail": _sanitize_non_finite(safe_errors)},
    )

FORECAST_REQUESTS = Counter(
    "forecast_requests_total", "Total number of /forecast requests", ["metric_name"]
)
FORECAST_RISK_FLAGGED = Counter(
    "forecast_risk_flagged_total", "Total number of forecasts that flagged capacity/failure risk", ["metric_name"]
)
FORECAST_LATENCY = Histogram("forecast_latency_seconds", "Latency of /forecast requests in seconds")


@app.post("/forecast", response_model=ForecastResponse)
def forecast(request: ForecastRequest) -> ForecastResponse:
    start = time.perf_counter()

    if len(request.history) < 10:
        raise HTTPException(status_code=422, detail="history must contain at least 10 points")

    try:
        point_forecast, lower, upper, model_type = fit_and_forecast(
            history=request.history,
            horizon=request.horizon,
            seasonal_periods=request.seasonal_periods,
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("Forecasting failed")
        raise HTTPException(status_code=500, detail=f"Forecasting failed: {exc}") from exc

    risk_flag, risk_reason, breach_step = assess_risk(
        point_forecast, request.critical_threshold, request.metric_name
    )

    forecast_points = [
        ForecastPoint(
            step=i + 1,
            forecast=round(float(point_forecast[i]), 4),
            lower_bound=round(float(lower[i]), 4),
            upper_bound=round(float(upper[i]), 4),
        )
        for i in range(len(point_forecast))
    ]

    FORECAST_LATENCY.observe(time.perf_counter() - start)
    FORECAST_REQUESTS.labels(metric_name=request.metric_name).inc()
    if risk_flag:
        FORECAST_RISK_FLAGGED.labels(metric_name=request.metric_name).inc()

    return ForecastResponse(
        metric_name=request.metric_name,
        horizon=request.horizon,
        forecast=forecast_points,
        risk_flag=risk_flag,
        risk_reason=risk_reason,
        projected_breach_step=breach_step,
        model_type=model_type,
    )


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@app.get("/metrics")
def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/")
def root() -> dict:
    return {
        "service": "forecasting",
        "status": "running",
        "docs": "/docs",
        "endpoints": ["/forecast", "/health", "/metrics"],
    }
