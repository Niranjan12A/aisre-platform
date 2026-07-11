"""Built-in SYNTHETIC demo incident scenarios.

Each scenario provides a fabricated (clearly labeled as simulated) metrics
window, a short synthetic history for forecasting, and an alert + log
snippet for the incident copilot. None of this represents real
infrastructure or incident data.
"""
from __future__ import annotations

from typing import Any

SCENARIOS: dict[str, dict[str, Any]] = {
    "cpu_spike": {
        "title": "CPU saturation on checkout-api",
        "metrics_window": {
            "cpu_pct": 97.5,
            "memory_pct": 68.0,
            "latency_ms": 1800.0,
            "error_rate_pct": 12.0,
            "request_volume": 620.0,
        },
        "history_metric": "cpu_pct",
        "history": [40 + i * 1.1 for i in range(50)],
        "horizon": 12,
        "critical_threshold": 95.0,
        "alert_title": "CPU utilization critical on checkout-api",
        "alert_description": "CPU utilization exceeded 95% for 5 consecutive minutes (synthetic demo alert).",
        "log_snippet": (
            "2026-07-11T09:58:02Z WARN  checkout-api: request queue depth = 480\n"
            "2026-07-11T09:58:10Z ERROR checkout-api: worker pool exhausted, rejecting new requests\n"
            "2026-07-11T09:58:22Z WARN  checkout-api: GC pause 1200ms\n"
        ),
    },
    "memory_leak": {
        "title": "Memory leak on inventory-service",
        "metrics_window": {
            "cpu_pct": 55.0,
            "memory_pct": 94.0,
            "latency_ms": 340.0,
            "error_rate_pct": 3.0,
            "request_volume": 210.0,
        },
        "history_metric": "memory_pct",
        "history": [45 + i * 0.9 for i in range(50)],
        "horizon": 12,
        "critical_threshold": 90.0,
        "alert_title": "Memory usage trending toward OOM on inventory-service",
        "alert_description": "Memory usage has climbed steadily over 6 hours with no corresponding traffic increase (synthetic demo alert).",
        "log_snippet": (
            "2026-07-11T08:00:00Z INFO  inventory-service: heap usage 4.2GB / 4.5GB limit\n"
            "2026-07-11T08:45:00Z WARN  inventory-service: heap usage 4.4GB / 4.5GB limit\n"
            "2026-07-11T09:10:00Z ERROR inventory-service: OutOfMemoryError approaching, GC thrashing\n"
        ),
    },
    "latency_degradation": {
        "title": "Latency degradation on payments-service",
        "metrics_window": {
            "cpu_pct": 61.0,
            "memory_pct": 58.0,
            "latency_ms": 4200.0,
            "error_rate_pct": 6.5,
            "request_volume": 380.0,
        },
        "history_metric": "latency_ms",
        "history": [150 + i * 25 for i in range(50)],
        "horizon": 12,
        "critical_threshold": 3000.0,
        "alert_title": "p99 latency SLO breach on payments-service",
        "alert_description": "p99 latency exceeded 4000ms, breaching the 500ms SLO (synthetic demo alert).",
        "log_snippet": (
            "2026-07-11T11:15:00Z WARN  payments-service: downstream call to fraud-check-api took 3800ms\n"
            "2026-07-11T11:15:05Z ERROR payments-service: circuit breaker OPEN for fraud-check-api\n"
            "2026-07-11T11:15:12Z WARN  payments-service: falling back to degraded mode\n"
        ),
    },
    "error_storm": {
        "title": "Error storm on auth-service",
        "metrics_window": {
            "cpu_pct": 45.0,
            "memory_pct": 50.0,
            "latency_ms": 900.0,
            "error_rate_pct": 62.0,
            "request_volume": 15.0,
        },
        "history_metric": "error_rate_pct",
        "history": [1.0 + (0.5 if i > 40 else 0) for i in range(50)],
        "horizon": 12,
        "critical_threshold": 50.0,
        "alert_title": "Error rate spike on auth-service",
        "alert_description": "Error rate jumped from 1% to 62% within 2 minutes, request volume collapsing (synthetic demo alert).",
        "log_snippet": (
            "2026-07-11T14:02:00Z ERROR auth-service: upstream identity-provider returned 500\n"
            "2026-07-11T14:02:03Z ERROR auth-service: upstream identity-provider returned 500\n"
            "2026-07-11T14:02:05Z ERROR auth-service: circuit breaker OPEN for identity-provider\n"
        ),
    },
}


def get_scenario(name: str) -> dict[str, Any]:
    if name not in SCENARIOS:
        raise KeyError(f"Unknown scenario: {name}")
    return SCENARIOS[name]
