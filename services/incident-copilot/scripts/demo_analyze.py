#!/usr/bin/env python3
"""
Standalone demo script for the Incident Copilot.

Runs incident analysis against a built-in SYNTHETIC sample incident, either
live (requires ANTHROPIC_API_KEY) or in --mock mode (no API key required).

Usage:
    python scripts/demo_analyze.py                 # live if ANTHROPIC_API_KEY is set, else auto mock
    python scripts/demo_analyze.py --mock           # force mock mode
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.copilot import analyze_incident  # noqa: E402
from app.schemas import AnomalySignal, ForecastSignal, IncidentAnalysisRequest  # noqa: E402

SAMPLE_INCIDENT = IncidentAnalysisRequest(
    alert_title="High error rate on checkout-api",
    alert_description="Error rate exceeded 15% for 5 consecutive minutes on checkout-api (synthetic demo alert).",
    service_name="checkout-api",
    severity="critical",
    log_snippet=(
        "2026-07-11T10:02:11Z ERROR checkout-api: connection pool exhausted (db_pool_max=50)\n"
        "2026-07-11T10:02:14Z ERROR checkout-api: timeout waiting for db connection after 5000ms\n"
        "2026-07-11T10:02:17Z WARN  checkout-api: retrying failed request (attempt 2/3)\n"
        "2026-07-11T10:02:20Z ERROR checkout-api: 503 Service Unavailable returned to client\n"
    ),
    anomaly_signal=AnomalySignal(
        is_anomaly=True,
        anomaly_score=0.42,
        contributing_metrics=["latency_ms", "error_rate_pct"],
    ),
    forecast_signal=ForecastSignal(
        risk_flag=True,
        risk_reason="Database connection pool utilization projected to reach 100% within 15 minutes.",
        projected_breach_step=6,
    ),
    metadata={"region": "us-east-1", "deploy_id": "synthetic-deploy-8231"},
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mock", action="store_true", help="Force mock mode (no API key required)")
    args = parser.parse_args()

    result = analyze_incident(SAMPLE_INCIDENT, force_mock=args.mock)
    print(json.dumps(result.model_dump(), indent=2))

    if result.mode == "mock":
        print("\n[note] Ran in MOCK mode. Set ANTHROPIC_API_KEY for live Claude-powered analysis.", file=sys.stderr)


if __name__ == "__main__":
    main()
