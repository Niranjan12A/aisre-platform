"""Incident Copilot core logic: correlates a simulated alert + logs + signals
from the anomaly-detection / forecasting services, then asks Claude
(Anthropic API, model `claude-sonnet-5`) to summarize a probable root cause,
suggest runbook remediation steps, and draft a postmortem.

Reads the API key exclusively from the `ANTHROPIC_API_KEY` environment
variable — it is never hardcoded or logged. If no key is configured (or
`--mock` / `COPILOT_MOCK_MODE=true` is set), the module falls back to a
deterministic mock response so the rest of the platform can be demoed without
a paid Anthropic API key.

All alerts, logs, and metrics referenced anywhere in this service are
SYNTHETIC / SIMULATED for demonstration purposes only.
"""
from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass

from app.schemas import IncidentAnalysisRequest, IncidentAnalysisResponse

logger = logging.getLogger("incident_copilot.copilot")

CLAUDE_MODEL = "claude-sonnet-5"

SYSTEM_PROMPT = """You are an expert Site Reliability Engineering (SRE) incident copilot.
You are given a simulated/synthetic alert, an optional log snippet, and optional
signals from an anomaly-detection model and a capacity-forecasting model.

Respond with a single JSON object with EXACTLY these keys:
- "probable_root_cause": a concise (2-4 sentence) hypothesis of the likely root cause
- "correlation_summary": 1-3 sentences correlating the alert, logs, and any anomaly/forecast signals
- "remediation_steps": an array of 3-6 short, concrete, actionable runbook steps, ordered by priority
- "postmortem_draft": a short markdown postmortem draft with headings: Summary, Impact, Root Cause, Resolution, Action Items

Be specific and technical. Do not restate the prompt. Output ONLY the JSON object, no prose before or after."""


@dataclass
class CopilotResult:
    probable_root_cause: str
    correlation_summary: str
    remediation_steps: list[str]
    postmortem_draft: str
    mode: str
    model: str | None


def _is_live_mode_available() -> bool:
    if os.environ.get("COPILOT_MOCK_MODE", "").strip().lower() in ("1", "true", "yes"):
        return False
    return bool(os.environ.get("ANTHROPIC_API_KEY", "").strip())


def _build_user_prompt(request: IncidentAnalysisRequest) -> str:
    parts = [
        f"Alert title: {request.alert_title}",
        f"Service: {request.service_name}",
        f"Severity: {request.severity}",
    ]
    if request.alert_description:
        parts.append(f"Alert description: {request.alert_description}")
    if request.log_snippet:
        parts.append(f"Log snippet (synthetic):\n{request.log_snippet}")
    if request.anomaly_signal is not None:
        sig = request.anomaly_signal
        parts.append(
            "Anomaly detection signal: "
            f"is_anomaly={sig.is_anomaly}, score={sig.anomaly_score}, "
            f"contributing_metrics={sig.contributing_metrics}"
        )
    if request.forecast_signal is not None:
        sig = request.forecast_signal
        parts.append(
            "Forecast signal: "
            f"risk_flag={sig.risk_flag}, reason={sig.risk_reason!r}, "
            f"projected_breach_step={sig.projected_breach_step}"
        )
    if request.metadata:
        parts.append(f"Additional metadata: {json.dumps(request.metadata)}")

    parts.append(
        "\nNote: All data above is SYNTHETIC / SIMULATED demo data for an SRE "
        "platform showcase. Analyze it as if it were a real incident."
    )
    return "\n".join(parts)


def _mock_response(request: IncidentAnalysisRequest) -> CopilotResult:
    """Deterministic, template-based fallback used when no ANTHROPIC_API_KEY
    is configured (or --mock is explicitly requested). Lets the rest of the
    platform be demoed end-to-end without a paid Claude API key."""
    anomaly_note = ""
    if request.anomaly_signal and request.anomaly_signal.is_anomaly:
        metrics = ", ".join(request.anomaly_signal.contributing_metrics) or "multiple metrics"
        anomaly_note = f" The anomaly-detection service flagged deviations in {metrics}."

    forecast_note = ""
    if request.forecast_signal and request.forecast_signal.risk_flag:
        forecast_note = f" The forecasting service projects: {request.forecast_signal.risk_reason}"

    root_cause = (
        f"[MOCK MODE — no ANTHROPIC_API_KEY configured] Based on the '{request.alert_title}' alert "
        f"on {request.service_name}, the most likely cause is resource saturation or a recent deploy "
        f"regression correlating with the reported symptoms.{anomaly_note}"
    )
    correlation = (
        f"Alert severity is '{request.severity}'."
        f"{anomaly_note}{forecast_note} "
        "This mock summary is a placeholder — connect a real ANTHROPIC_API_KEY for live analysis."
    )
    remediation = [
        "Acknowledge the alert and page the on-call engineer for the affected service.",
        f"Check recent deploys and config changes to {request.service_name} in the last 30 minutes.",
        "Review dashboards for the contributing metrics flagged by the anomaly-detection service.",
        "Scale out or restart the affected service if resource exhaustion is confirmed.",
        "If the forecast service projects continued risk, schedule a capacity review.",
    ]
    postmortem = f"""# Postmortem Draft (MOCK — synthetic demo data)

## Summary
A {request.severity} alert (`{request.alert_title}`) was raised for `{request.service_name}`.
This is a MOCK response generated without a live Claude API call.

## Impact
Impact assessment requires live analysis. Set `ANTHROPIC_API_KEY` to generate a real assessment.

## Root Cause
{root_cause}

## Resolution
Resolution steps are placeholders in mock mode — see Remediation Steps below.

## Action Items
- [ ] Configure `ANTHROPIC_API_KEY` to enable live incident analysis
- [ ] Re-run this analysis once a live key is available
- [ ] Review the synthetic anomaly/forecast signals attached to this request
"""
    return CopilotResult(
        probable_root_cause=root_cause,
        correlation_summary=correlation,
        remediation_steps=remediation,
        postmortem_draft=postmortem,
        mode="mock",
        model=None,
    )


def _live_response(request: IncidentAnalysisRequest) -> CopilotResult:
    import anthropic  # imported lazily so the module still loads without the package installed misconfigured

    client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment
    user_prompt = _build_user_prompt(request)

    message = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=2000,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_prompt}],
    )

    text = "".join(block.text for block in message.content if getattr(block, "type", None) == "text")

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as decode_err:
        # Defensive: if Claude wraps the JSON in prose/fences despite instructions,
        # try to extract the first {...} block.
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1:
            raise ValueError(f"Could not parse JSON from Claude response: {text[:500]!r}") from decode_err
        parsed = json.loads(text[start : end + 1])

    return CopilotResult(
        probable_root_cause=parsed.get("probable_root_cause", ""),
        correlation_summary=parsed.get("correlation_summary", ""),
        remediation_steps=list(parsed.get("remediation_steps", [])),
        postmortem_draft=parsed.get("postmortem_draft", ""),
        mode="live",
        model=CLAUDE_MODEL,
    )


def analyze_incident(request: IncidentAnalysisRequest, force_mock: bool = False) -> IncidentAnalysisResponse:
    """Main entry point. Falls back to mock mode automatically if no API key
    is configured, or if `force_mock` is explicitly requested (e.g. via the
    `?mock=true` query param or `--mock` CLI flag on the demo script)."""
    use_live = _is_live_mode_available() and not force_mock

    if use_live:
        try:
            result = _live_response(request)
        except Exception:  # noqa: BLE001 - never let a live API failure crash the endpoint
            logger.exception("Live Claude API call failed; falling back to mock response")
            result = _mock_response(request)
    else:
        result = _mock_response(request)

    return IncidentAnalysisResponse(
        service_name=request.service_name,
        severity=request.severity,
        probable_root_cause=result.probable_root_cause,
        correlation_summary=result.correlation_summary,
        remediation_steps=result.remediation_steps,
        postmortem_draft=result.postmortem_draft,
        mode=result.mode,
        model=result.model,
    )
