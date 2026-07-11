// AISRE Platform dashboard — vanilla JS, no external dependencies/CDNs.

const SCENARIO_LABELS = {
  cpu_spike: "CPU Spike",
  memory_leak: "Memory Leak",
  latency_degradation: "Latency Degradation",
  error_storm: "Error Storm",
};

const scenarioButtonsEl = document.getElementById("scenario-buttons");
const runStatusEl = document.getElementById("run-status");
const pipelineTrackEl = document.getElementById("pipeline-track");
const resultsGridEl = document.getElementById("results-grid");
const rawPanelEl = document.getElementById("raw-panel");
const rawJsonEl = document.getElementById("raw-json");
const mockCopilotEl = document.getElementById("mock-copilot");

let isRunning = false;

async function loadScenarios() {
  try {
    const res = await fetch("/api/scenarios");
    const data = await res.json();
    renderScenarioButtons(data.scenarios);
  } catch (err) {
    scenarioButtonsEl.innerHTML =
      '<p class="error-box">Could not load scenarios from the orchestrator API.</p>';
  }
}

function renderScenarioButtons(scenarios) {
  scenarioButtonsEl.innerHTML = "";
  scenarios.forEach((s) => {
    const btn = document.createElement("button");
    btn.className = "scenario-btn";
    btn.textContent = SCENARIO_LABELS[s.id] || s.id;
    btn.dataset.scenario = s.id;
    btn.addEventListener("click", () => runScenario(s.id, btn));
    scenarioButtonsEl.appendChild(btn);
  });
}

function setStageState(stageName, state, latencyMs) {
  const chip = pipelineTrackEl.querySelector(`[data-stage="${stageName}"]`);
  if (!chip) return;
  chip.classList.remove("pending", "ok", "error");
  chip.classList.add(state);
  const latencyEl = chip.querySelector(".stage-latency");
  latencyEl.textContent = latencyMs != null ? `${Math.round(latencyMs)}ms` : "";
}

function resetPipelineTrack() {
  ["anomaly-detection", "forecasting", "incident-copilot"].forEach((stage) => {
    const chip = pipelineTrackEl.querySelector(`[data-stage="${stage}"]`);
    chip.classList.remove("ok", "error");
    chip.classList.add("pending");
    chip.querySelector(".stage-latency").textContent = "";
  });
}

async function runScenario(scenarioId, btnEl) {
  if (isRunning) return;
  isRunning = true;

  document
    .querySelectorAll(".scenario-btn")
    .forEach((b) => b.classList.toggle("active", b === btnEl));
  document.querySelectorAll(".scenario-btn").forEach((b) => (b.disabled = true));

  pipelineTrackEl.hidden = false;
  resultsGridEl.hidden = true;
  rawPanelEl.hidden = true;
  resetPipelineTrack();
  runStatusEl.textContent = "Running pipeline...";

  try {
    const res = await fetch("/api/run-scenario", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        scenario: scenarioId,
        service_name: "checkout-api",
        mock_copilot: mockCopilotEl.checked,
      }),
    });

    if (!res.ok) {
      throw new Error(`Orchestrator returned HTTP ${res.status}`);
    }

    const data = await res.json();
    renderPipelineResult(data);
  } catch (err) {
    runStatusEl.textContent = `Error: ${err.message}`;
  } finally {
    document.querySelectorAll(".scenario-btn").forEach((b) => (b.disabled = false));
    isRunning = false;
  }
}

function renderPipelineResult(data) {
  runStatusEl.textContent = data.overall_ok
    ? `Pipeline completed in ${Math.round(data.total_latency_ms)}ms`
    : `Pipeline completed with errors (${Math.round(data.total_latency_ms)}ms)`;

  const stageByName = {};
  data.stages.forEach((s) => {
    stageByName[s.stage] = s;
    setStageState(s.stage, s.ok ? "ok" : "error", s.latency_ms);
  });

  renderAnomalyCard(stageByName["anomaly-detection"]);
  renderForecastCard(stageByName["forecasting"]);
  renderCopilotCard(stageByName["incident-copilot"]);

  resultsGridEl.hidden = false;
  rawPanelEl.hidden = false;
  rawJsonEl.textContent = JSON.stringify(data, null, 2);
}

function renderAnomalyCard(stage) {
  const badge = document.getElementById("anomaly-badge");
  const body = document.getElementById("anomaly-body");

  if (!stage || !stage.ok) {
    badge.textContent = "ERROR";
    badge.className = "badge status-critical";
    body.innerHTML = `<div class="error-box">${escapeHtml(stage?.error || "No response")}</div>`;
    return;
  }

  const result = stage.data.results && stage.data.results[0];
  if (!result) {
    badge.textContent = "N/A";
    body.innerHTML = "<p>No prediction returned.</p>";
    return;
  }

  const isAnomaly = result.is_anomaly;
  badge.textContent = isAnomaly ? "ANOMALY" : "NORMAL";
  badge.className = `badge ${isAnomaly ? "status-critical" : "status-good"}`;

  const contributing = (result.contributing_metrics || [])
    .map((m) => `<span class="chip">${escapeHtml(m)}</span>`)
    .join("");

  body.innerHTML = `
    <div class="stat-row">
      <div class="stat-tile">
        <div class="stat-value">${result.anomaly_score.toFixed(3)}</div>
        <div class="stat-label">Anomaly Score</div>
      </div>
      <div class="stat-tile">
        <div class="stat-value">${escapeHtml(stage.data.model_version ? "trained" : "n/a")}</div>
        <div class="stat-label">Model</div>
      </div>
    </div>
    ${contributing ? `<div class="chip-list">${contributing}</div>` : ""}
  `;
}

function renderForecastCard(stage) {
  const badge = document.getElementById("forecast-badge");
  const body = document.getElementById("forecast-body");

  if (!stage || !stage.ok) {
    badge.textContent = "ERROR";
    badge.className = "badge status-critical";
    body.innerHTML = `<div class="error-box">${escapeHtml(stage?.error || "No response")}</div>`;
    return;
  }

  const data = stage.data;
  const risk = data.risk_flag;
  badge.textContent = risk ? "RISK" : "STABLE";
  badge.className = `badge ${risk ? "status-warning" : "status-good"}`;

  const svg = buildForecastSvg(data.forecast, findCriticalThresholdHint(data));

  body.innerHTML = `
    <div class="stat-row">
      <div class="stat-tile">
        <div class="stat-value">${data.horizon}</div>
        <div class="stat-label">Horizon Steps</div>
      </div>
      <div class="stat-tile">
        <div class="stat-value">${escapeHtml(data.model_type)}</div>
        <div class="stat-label">Model</div>
      </div>
    </div>
    ${svg}
    ${risk ? `<p style="margin-top:10px; font-size:13px;">${escapeHtml(data.risk_reason || "")}</p>` : ""}
  `;
}

function findCriticalThresholdHint(forecastData) {
  // The API doesn't echo back critical_threshold, so infer a reasonable
  // max for the chart's y-scale from the forecast values themselves.
  const values = forecastData.forecast.map((p) => p.upper_bound);
  return Math.max(...values, ...forecastData.forecast.map((p) => p.forecast));
}

function buildForecastSvg(points, maxHint) {
  if (!points || points.length === 0) return "";

  const width = 480;
  const height = 140;
  const padding = 8;

  const values = points.map((p) => p.forecast);
  const lowers = points.map((p) => p.lower_bound);
  const uppers = points.map((p) => p.upper_bound);
  const minVal = Math.min(...lowers);
  const maxVal = Math.max(...uppers);
  const span = maxVal - minVal || 1;

  const xFor = (i) => padding + (i / (points.length - 1 || 1)) * (width - 2 * padding);
  const yFor = (v) => height - padding - ((v - minVal) / span) * (height - 2 * padding);

  const linePath = points
    .map((p, i) => `${i === 0 ? "M" : "L"}${xFor(i).toFixed(1)},${yFor(p.forecast).toFixed(1)}`)
    .join(" ");

  const bandTop = points.map((p, i) => `${xFor(i).toFixed(1)},${yFor(p.upper_bound).toFixed(1)}`);
  const bandBottom = points
    .slice()
    .reverse()
    .map((p, i) => {
      const origIndex = points.length - 1 - i;
      return `${xFor(origIndex).toFixed(1)},${yFor(p.lower_bound).toFixed(1)}`;
    });
  const bandPath = `M${bandTop.join(" L")} L${bandBottom.join(" L")} Z`;

  return `
    <svg class="forecast-chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="Forecast chart">
      <line class="fc-axis" x1="${padding}" y1="${height - padding}" x2="${width - padding}" y2="${height - padding}" />
      <path class="fc-band" d="${bandPath}" />
      <path class="fc-line" d="${linePath}" />
    </svg>
  `;
}

function renderCopilotCard(stage) {
  const badge = document.getElementById("copilot-badge");
  const body = document.getElementById("copilot-body");

  if (!stage || !stage.ok) {
    badge.textContent = "ERROR";
    badge.className = "badge status-critical";
    body.innerHTML = `<div class="error-box">${escapeHtml(stage?.error || "No response")}</div>`;
    return;
  }

  const data = stage.data;
  badge.innerHTML = `<span class="mode-pill ${data.mode}">${data.mode}</span>`;
  badge.className = "badge";

  const stepsHtml = (data.remediation_steps || [])
    .map((step) => `<li>${escapeHtml(step)}</li>`)
    .join("");

  body.innerHTML = `
    <div class="copilot-section">
      <h3>Probable Root Cause</h3>
      <p>${escapeHtml(data.probable_root_cause)}</p>
    </div>
    <div class="copilot-section">
      <h3>Correlation Summary</h3>
      <p>${escapeHtml(data.correlation_summary)}</p>
    </div>
    <div class="copilot-section">
      <h3>Remediation Steps</h3>
      <ol>${stepsHtml}</ol>
    </div>
    <div class="copilot-section">
      <h3>Postmortem Draft</h3>
      <div class="postmortem-box">${escapeHtml(data.postmortem_draft)}</div>
    </div>
  `;
}

function escapeHtml(str) {
  if (str == null) return "";
  const div = document.createElement("div");
  div.textContent = String(str);
  return div.innerHTML;
}

loadScenarios();
