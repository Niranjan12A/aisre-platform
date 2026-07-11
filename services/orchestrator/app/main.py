"""Orchestrator / Gateway FastAPI service.

Ties together the anomaly-detection, forecasting, and incident-copilot
services into a single unified pipeline: given a simulated incident
scenario, it calls each service in turn and returns a combined JSON
response. Also serves a minimal static single-page dashboard for
demoing the pipeline visually.
"""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest

from app.config import settings
from app.pipeline import run_scenario
from app.scenarios import SCENARIOS
from app.schemas import ScenarioRequest, ScenarioResponse

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("orchestrator")

_http_client: httpx.AsyncClient | None = None


@asynccontextmanager
async def _lifespan(_: FastAPI):
    global _http_client
    _http_client = httpx.AsyncClient(timeout=settings.request_timeout_seconds)
    try:
        yield
    finally:
        await _http_client.aclose()


app = FastAPI(
    title="AISRE Orchestrator / Gateway",
    description=(
        "Ties the anomaly-detection, forecasting, and incident-copilot services "
        "together into a single demo pipeline, and serves the platform dashboard."
    ),
    version="0.1.0",
    lifespan=_lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

SCENARIO_REQUESTS = Counter(
    "orchestrator_scenario_requests_total", "Total number of /api/run-scenario requests", ["scenario"]
)

_static_dir = os.path.join(os.path.dirname(__file__), "static")


def _get_client() -> httpx.AsyncClient:
    if _http_client is None:
        # Defensive fallback (e.g. if used outside the normal app lifecycle in tests)
        return httpx.AsyncClient(timeout=settings.request_timeout_seconds)
    return _http_client


@app.get("/api/scenarios")
def list_scenarios() -> dict:
    return {
        "scenarios": [
            {"id": name, "title": data["title"]} for name, data in SCENARIOS.items()
        ]
    }


@app.post("/api/run-scenario", response_model=ScenarioResponse)
async def run_scenario_endpoint(request: ScenarioRequest) -> ScenarioResponse:
    if request.scenario not in SCENARIOS:
        raise HTTPException(status_code=404, detail=f"Unknown scenario: {request.scenario}")

    SCENARIO_REQUESTS.labels(scenario=request.scenario).inc()

    client = _get_client()
    result = await run_scenario(
        client, request.scenario, request.service_name, mock_copilot=request.mock_copilot
    )
    return result


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "orchestrator"}


@app.get("/metrics")
def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


# Serve the dashboard static files at the root. Mounted last so the API
# routes above take precedence.
if os.path.isdir(_static_dir):
    app.mount("/", StaticFiles(directory=_static_dir, html=True), name="dashboard")
