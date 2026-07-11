# Contributing to AISRE Platform

Thanks for your interest in contributing! This is a portfolio/demo project,
but it's built and maintained to real open-source standards, and
contributions, bug reports, and suggestions are welcome.

## Getting started

1. Fork the repository and clone your fork.
2. Run `make setup` to create a virtualenv and install dependencies for every service.
3. Copy `.env.example` to `.env` and fill in any values you need (an
   `ANTHROPIC_API_KEY` is optional — the incident-copilot service runs in
   mock mode without one).
4. Run `make train` to generate synthetic data and train the anomaly-detection
   and forecasting models locally.
5. Run `make up` to start the full stack with docker-compose.

## Project structure

This is a monorepo with four independent FastAPI services under `services/`,
each with its own virtualenv, `requirements.txt`, tests, and Dockerfile. See
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for the system design.

## Making changes

1. Create a branch: `git checkout -b feature/my-change`.
2. Make your changes within the relevant `services/<name>/` directory.
3. Run tests: `make test` (or `pytest -v` inside a single service's venv).
4. Run lint: `make lint` (or `ruff check .` inside a single service).
5. Commit with a clear, descriptive message.
6. Open a pull request using the provided template.

## Code style

- Python 3.12, formatted and linted with [ruff](https://docs.astral.sh/ruff/).
- Type hints throughout; Pydantic models for all API request/response shapes.
- Every new endpoint should have at least one corresponding pytest test.
- Keep services independently runnable — no service should import from
  another service's source tree. Cross-service calls happen over HTTP via the
  orchestrator.

## Synthetic data policy

All metrics, logs, alerts, and incident data anywhere in this repository are
**synthetic / simulated**. Never add real infrastructure data, customer data,
or real incident details to this repository, including in test fixtures or
example payloads.

## Reporting bugs / requesting features

Please use the issue templates under `.github/ISSUE_TEMPLATE/`.

## Code of conduct

Be respectful and constructive. This project follows standard open-source
etiquette — assume good faith, keep discussions technical, and be welcoming
to newcomers.
