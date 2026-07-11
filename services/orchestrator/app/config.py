"""Configuration for the orchestrator: downstream service URLs, read from
environment variables so docker-compose / Kubernetes / Helm can wire them up
per-environment without code changes."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    anomaly_detection_url: str = os.environ.get("ANOMALY_DETECTION_URL", "http://localhost:8001")
    forecasting_url: str = os.environ.get("FORECASTING_URL", "http://localhost:8002")
    incident_copilot_url: str = os.environ.get("INCIDENT_COPILOT_URL", "http://localhost:8003")
    request_timeout_seconds: float = float(os.environ.get("ORCHESTRATOR_TIMEOUT_SECONDS", "30"))


settings = Settings()
