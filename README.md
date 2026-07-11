# AISRE Platform

**AI-powered Site Reliability Engineering, end to end.**

[![CI](https://github.com/Niranjan12A/aisre-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/Niranjan12A/aisre-platform/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688.svg?logo=fastapi)](https://fastapi.tiangolo.com/)
[![Powered by Claude](https://img.shields.io/badge/LLM-Claude%20Sonnet%205-6b46c1.svg)](https://www.anthropic.com/)

AISRE Platform is a unified, self-hostable SRE toolkit that combines
**machine-learning anomaly detection**, **statistical capacity forecasting**,
and an **LLM-powered incident copilot** into one coherent pipeline — the kind
of system a modern SRE/platform team would actually build to cut down
time-to-diagnosis during an incident. It ships as four independent FastAPI
microservices, a lightweight dashboard, full observability (Prometheus +
Grafana), and production-shaped deployment tooling (Docker Compose,
Kubernetes manifests, and a Helm chart) — all backed by CI.

> **Note on data:** every metric, log line, alert, and incident referenced
> anywhere in this repository — in code, tests, and demos — is
> **synthetic / simulated**. No real infrastructure or customer data is used.

---

## Table of contents

- [Why this project](#why-this-project)
- [Architecture](#architecture)
- [Quick start](#quick-start)
- [Tech stack](#tech-stack)
- [Services](#services)
- [Screenshots](#screenshots)
- [Repository structure](#repository-structure)
- [Development](#development)
- [Deployment](#deployment)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [License](#license)

---

## Why this project

This project exists to demonstrate practical, end-to-end fluency across the
three disciplines that increasingly overlap in modern infrastructure teams:
**DevOps/SRE, machine learning, and applied LLM engineering.**

- **Anomaly detection** — a real scikit-learn `IsolationForest` model,
  trained on generated synthetic infrastructure metrics (CPU, memory,
  latency, error rate, request volume) with labeled injected anomalies, and
  served via a typed FastAPI endpoint.
- **Capacity forecasting** — `statsmodels` Holt-Winters exponential
  smoothing forecasts future resource usage and flags capacity-exhaustion /
  failure risk before it happens.
- **LLM-based incident analysis** — the Anthropic Claude API
  (`claude-sonnet-5`) correlates an alert, log snippet, and the outputs of
  the two ML services above, then drafts a root-cause hypothesis,
  prioritized remediation steps, and a postmortem — the kind of first-draft
  triage work that used to take an on-call engineer 20 minutes.
- **Observability** — every service exposes Prometheus metrics; a
  provisioned Grafana dashboard visualizes anomaly rates, forecast risk
  flags, and pipeline latency out of the box.
- **Production-shaped deployment** — Docker Compose for local/demo use,
  raw Kubernetes manifests, and a parameterized Helm chart, so the same
  services can go from a laptop to a cluster without rearchitecting.
- **CI that actually runs** — GitHub Actions lints, tests, and Docker-builds
  every service on every push/PR.
- **Graceful degradation** — the LLM-powered service runs in a fully
  functional `--mock` mode when no API key is configured, so anyone can
  clone this repo and see the entire pipeline work without paying for API
  access.

---

## Architecture

```mermaid
flowchart TB
    Browser["Browser (dashboard)"] --> Orchestrator
    subgraph Platform["AISRE Platform"]
        Orchestrator["Orchestrator / Gateway :8000"]
        Anomaly["Anomaly Detection :8001<br/>scikit-learn IsolationForest"]
        Forecast["Forecasting :8002<br/>statsmodels Holt-Winters"]
        Copilot["Incident Copilot :8003<br/>Claude (claude-sonnet-5)"]
    end
    Orchestrator -->|1. predict| Anomaly
    Orchestrator -->|2. forecast| Forecast
    Orchestrator -->|3. analyze-incident| Copilot
    Copilot -.->|live mode| ClaudeAPI["Anthropic Claude API"]
    Anomaly & Forecast & Copilot & Orchestrator -->|/metrics| Prometheus[("Prometheus")]
    Prometheus --> Grafana["Grafana"]
```

Full system design, sequence diagrams, and design-decision rationale live in
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

## Quick start

Get the full stack running locally in under 5 commands:

```bash
git clone https://github.com/Niranjan12A/aisre-platform.git
cd aisre-platform
cp .env.example .env      # optional: add ANTHROPIC_API_KEY for live LLM analysis
make up                   # docker compose up --build -d
open http://localhost:8000
```

That's it — the dashboard, all four services, Prometheus, and Grafana are
now running. See [`docs/DEMO.md`](docs/DEMO.md) for a full guided walkthrough
with screenshot suggestions.

To train real models on freshly generated synthetic data (otherwise the
anomaly-detection service uses a small heuristic fallback so it still works
out of the box):

```bash
make train
```

| URL | What |
|---|---|
| http://localhost:8000 | Dashboard — trigger demo incident scenarios |
| http://localhost:8001/docs | Anomaly Detection API docs |
| http://localhost:8002/docs | Forecasting API docs |
| http://localhost:8003/docs | Incident Copilot API docs |
| http://localhost:9090 | Prometheus |
| http://localhost:3000 | Grafana (`admin` / `admin`) |

---

## Tech stack

| Layer | Technology |
|---|---|
| API framework | [FastAPI](https://fastapi.tiangolo.com/) (all four services), [Pydantic v2](https://docs.pydantic.dev/) |
| Anomaly detection | [scikit-learn](https://scikit-learn.org/) `IsolationForest`, `pandas`, `numpy` |
| Forecasting | [statsmodels](https://www.statsmodels.org/) Holt-Winters exponential smoothing |
| LLM incident analysis | [Anthropic Claude API](https://www.anthropic.com/) (`anthropic` Python SDK), model `claude-sonnet-5` |
| Inter-service HTTP | [httpx](https://www.python-httpx.org/) (async) |
| Observability | [prometheus-client](https://github.com/prometheus/client_python), [Prometheus](https://prometheus.io/), [Grafana](https://grafana.com/) |
| Dashboard frontend | Plain HTML/CSS/vanilla JS — no build step, no external CDN dependency |
| Containerization | Docker, Docker Compose |
| Orchestration | Kubernetes (raw manifests), [Helm](https://helm.sh/) |
| CI/CD | GitHub Actions (lint, test, Docker build validation, Helm lint) |
| Linting | [ruff](https://docs.astral.sh/ruff/) |
| Testing | [pytest](https://docs.pytest.org/), FastAPI `TestClient`, [respx](https://lundberg.github.io/respx/) (HTTP mocking) |

---

## Services

### 1. Anomaly Detection (`services/anomaly-detection`, port 8001)

Trains and serves a scikit-learn `IsolationForest` model on synthetic
time-series infrastructure metrics (CPU, memory, latency, error rate,
request volume) with realistically injected anomalies (spikes, drift,
flatlines, correlated multi-metric incidents).

- `POST /predict` — score one or more metric windows, returns an anomaly
  score, verdict, and the contributing metrics for each window
- `GET /health`
- `GET /metrics` — Prometheus format

```bash
python scripts/generate_synthetic_data.py --out data/synthetic_metrics.csv
python scripts/train_model.py --data data/synthetic_metrics.csv --out models/isolation_forest.joblib
```

### 2. Forecasting (`services/forecasting`, port 8002)

Fits Holt-Winters exponential smoothing on a supplied history of synthetic
resource-usage data to forecast future values and flag capacity-exhaustion /
failure risk over a configurable horizon.

- `POST /forecast` — given a metric history, returns forecasted values with
  confidence bounds, a risk flag, and the projected threshold-breach step
- `GET /health`
- `GET /metrics` — Prometheus format

### 3. Incident Copilot (`services/incident-copilot`, port 8003)

Uses the Anthropic Claude API (model `claude-sonnet-5`) to ingest a
simulated alert, log snippet, and the outputs of the anomaly-detection and
forecasting services, then correlates them, summarizes a probable root
cause, suggests prioritized runbook remediation steps, and drafts a
postmortem.

- `POST /analyze-incident` — full incident correlation + Claude-powered analysis
- `GET /health` — reports whether the service is running in `live` or `mock` mode

**Requires `ANTHROPIC_API_KEY` to run live.** If the key is not set (or
`--mock` / `?mock=true` / `COPILOT_MOCK_MODE=true` is used), the service
falls back to a deterministic, clearly-labeled mock response so the rest of
the platform remains fully demoable without a paid API key:

```bash
python scripts/demo_analyze.py --mock
```

### 4. Orchestrator / Gateway (`services/orchestrator`, port 8000)

Ties the three services above into one pipeline and serves the dashboard.

- `GET /api/scenarios` — list built-in synthetic demo scenarios
- `POST /api/run-scenario` — runs the full anomaly → forecast → copilot
  pipeline for a chosen scenario and returns a unified JSON response
- `GET /health`, `GET /metrics`
- `GET /` — serves the static dashboard (HTML/CSS/vanilla JS, dark-mode
  aware, no external CDN dependencies)

---

## Screenshots

> Screenshots are not included in the initial commit — add your own from a
> local run before publishing. See [`docs/DEMO.md`](docs/DEMO.md) for exactly
> which screens to capture (dashboard empty state, a completed pipeline run,
> the Grafana dashboard, and the Swagger API docs).
>
> Suggested paths once captured: `docs/screenshots/dashboard-run.png`,
> `docs/screenshots/grafana-overview.png`.

---

## Repository structure

```
aisre-platform/
  docs/                       Architecture docs + demo script
  services/
    anomaly-detection/        FastAPI + scikit-learn IsolationForest
    forecasting/               FastAPI + statsmodels Holt-Winters
    incident-copilot/          FastAPI + Anthropic Claude (claude-sonnet-5)
    orchestrator/               FastAPI gateway + static dashboard
  infra/
    prometheus/                Prometheus scrape config
    grafana/                    Provisioned datasource + dashboard JSON
    k8s/                        Raw Kubernetes manifests
    helm/aisre-platform/        Helm chart
  .github/
    workflows/ci.yml            Lint + test + Docker build validation
    ISSUE_TEMPLATE/, PULL_REQUEST_TEMPLATE.md
  docker-compose.yml
  Makefile
  .env.example
```

Each service under `services/` follows the same internal layout:
`app/` (FastAPI application code), `scripts/` (synthetic data generation +
training), `tests/` (pytest suite), `Dockerfile`, `requirements.txt`.

---

## Development

```bash
make setup   # create a venv + install deps for every service
make train   # generate synthetic data and train the ML models
make test    # run pytest for every service
make lint    # run ruff for every service
make up      # docker compose up --build -d
make down    # docker compose down
make demo    # run the incident-copilot demo script in mock mode
```

Or work on a single service directly:

```bash
cd services/anomaly-detection
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest -v
uvicorn app.main:app --reload --port 8001
```

---

## Deployment

### Docker Compose (local / demo)

```bash
make up
```

### Kubernetes (raw manifests)

```bash
kubectl apply -f infra/k8s/
```

### Kubernetes (Helm)

```bash
helm install aisre-platform infra/helm/aisre-platform \
  --namespace aisre-platform --create-namespace

# To enable live incident analysis, create the secret first:
kubectl create secret generic aisre-anthropic-secret \
  --namespace aisre-platform \
  --from-literal=ANTHROPIC_API_KEY=sk-ant-...
```

See `infra/helm/aisre-platform/values.yaml` for all configurable parameters
(image registry, replica counts, resource limits, Ingress).

---

## Roadmap

- [ ] Add a `/predict/batch` streaming endpoint for high-volume metric ingestion
- [ ] Expand the anomaly-detection model to support per-service model registries
- [ ] Add SARIMA / Prophet as selectable forecasting backends alongside Holt-Winters
- [ ] Persist scenario run history and surface it in the dashboard
- [ ] Add OpenTelemetry tracing across the orchestrator pipeline
- [ ] Add a real alerting integration (PagerDuty/Opsgenie webhook simulation)
- [ ] Publish pre-built Docker images to GHCR from CI on tagged releases
- [ ] Add authentication/RBAC for a multi-tenant deployment mode

Contributions toward any of these are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).

---

## Contributing

Contributions, issues, and feature requests are welcome. Please see
[CONTRIBUTING.md](CONTRIBUTING.md) for setup instructions, code style, and
the synthetic-data policy (no real infrastructure/customer data, ever).

## License

Licensed under the [MIT License](LICENSE).
