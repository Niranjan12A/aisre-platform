"""Tests for the Incident Copilot mock-mode logic.

These tests do NOT require ANTHROPIC_API_KEY and must pass in any
environment, including CI, without a live Claude API key.
"""
from __future__ import annotations

import pytest

from app.copilot import _is_live_mode_available, analyze_incident
from app.schemas import AnomalySignal, ForecastSignal, IncidentAnalysisRequest


@pytest.fixture(autouse=True)
def _clear_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure these tests never accidentally hit the live API even if the
    environment happens to have a key configured."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("COPILOT_MOCK_MODE", raising=False)


def _sample_request(**overrides) -> IncidentAnalysisRequest:
    defaults = dict(
        alert_title="High latency on payments-service",
        alert_description="p99 latency exceeded 2000ms for 10 minutes (synthetic).",
        service_name="payments-service",
        severity="critical",
        log_snippet="ERROR payments-service: db connection timeout",
        anomaly_signal=AnomalySignal(is_anomaly=True, anomaly_score=0.55, contributing_metrics=["latency_ms"]),
        forecast_signal=ForecastSignal(risk_flag=True, risk_reason="disk usage trending to 95%", projected_breach_step=4),
    )
    defaults.update(overrides)
    return IncidentAnalysisRequest(**defaults)


def test_live_mode_unavailable_without_api_key() -> None:
    assert _is_live_mode_available() is False


def test_analyze_incident_falls_back_to_mock_without_api_key() -> None:
    result = analyze_incident(_sample_request())
    assert result.mode == "mock"
    assert result.model is None


def test_mock_response_has_all_required_fields() -> None:
    result = analyze_incident(_sample_request())
    assert result.probable_root_cause
    assert result.correlation_summary
    assert isinstance(result.remediation_steps, list)
    assert len(result.remediation_steps) > 0
    assert result.postmortem_draft
    assert "Summary" in result.postmortem_draft
    assert "Root Cause" in result.postmortem_draft


def test_mock_response_reflects_service_name_and_severity() -> None:
    result = analyze_incident(_sample_request(service_name="my-critical-svc", severity="critical"))
    assert result.service_name == "my-critical-svc"
    assert result.severity == "critical"


def test_mock_response_mentions_anomaly_signal_when_present() -> None:
    result = analyze_incident(_sample_request())
    combined = result.probable_root_cause + result.correlation_summary
    assert "latency_ms" in combined or "anomaly" in combined.lower()


def test_analyze_incident_without_optional_signals() -> None:
    request = IncidentAnalysisRequest(
        alert_title="Disk usage high on log-aggregator",
        service_name="log-aggregator",
        severity="warning",
    )
    result = analyze_incident(request)
    assert result.mode == "mock"
    assert result.remediation_steps


def test_force_mock_true_even_when_api_key_present(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-fake-key-for-testing-only")
    result = analyze_incident(_sample_request(), force_mock=True)
    assert result.mode == "mock"


def test_copilot_mock_mode_env_var_forces_mock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-fake-key-for-testing-only")
    monkeypatch.setenv("COPILOT_MOCK_MODE", "true")
    assert _is_live_mode_available() is False
    result = analyze_incident(_sample_request())
    assert result.mode == "mock"
