.PHONY: setup train up down logs test lint clean demo

SERVICES := anomaly-detection forecasting incident-copilot orchestrator
PYTHON := python3.12

## setup: create a virtualenv and install dependencies for every service
setup:
	@for svc in $(SERVICES); do \
		echo "==> Setting up services/$$svc"; \
		( cd services/$$svc && $(PYTHON) -m venv .venv && \
		  . .venv/bin/activate && \
		  pip install --upgrade pip -q && \
		  pip install -r requirements.txt -q ); \
	done
	@cp -n .env.example .env 2>/dev/null || true
	@echo "Setup complete. Edit .env to add ANTHROPIC_API_KEY for live incident-copilot analysis."

## train: generate synthetic data and train the anomaly-detection + forecasting models
train:
	@echo "==> Generating synthetic data and training anomaly-detection model"
	( cd services/anomaly-detection && . .venv/bin/activate && \
	  python scripts/generate_synthetic_data.py --out data/synthetic_metrics.csv --days 14 && \
	  python scripts/train_model.py --data data/synthetic_metrics.csv --out models/isolation_forest.joblib )
	@echo "==> Generating synthetic history and training forecasting model parameters"
	( cd services/forecasting && . .venv/bin/activate && \
	  python scripts/generate_synthetic_history.py --out data/synthetic_history.csv --days 30 && \
	  python scripts/train_model.py --data data/synthetic_history.csv --out models/holt_winters_params.json )

## up: build and start the full platform with docker-compose
up:
	docker compose up --build -d
	@echo "Dashboard: http://localhost:8000"
	@echo "Anomaly Detection: http://localhost:8001/docs"
	@echo "Forecasting: http://localhost:8002/docs"
	@echo "Incident Copilot: http://localhost:8003/docs"
	@echo "Prometheus: http://localhost:9090"
	@echo "Grafana: http://localhost:3000 (admin/admin)"

## down: stop and remove the docker-compose stack
down:
	docker compose down

## logs: tail logs from all services
logs:
	docker compose logs -f

## test: run pytest for every service
test:
	@status=0; \
	for svc in $(SERVICES); do \
		echo "==> Testing services/$$svc"; \
		( cd services/$$svc && . .venv/bin/activate && pytest -v ) || status=1; \
	done; \
	exit $$status

## lint: run ruff for every service
lint:
	@status=0; \
	for svc in $(SERVICES); do \
		echo "==> Linting services/$$svc"; \
		( cd services/$$svc && . .venv/bin/activate && ruff check . ) || status=1; \
	done; \
	exit $$status

## demo: run the incident-copilot demo script in mock mode
demo:
	( cd services/incident-copilot && . .venv/bin/activate && python scripts/demo_analyze.py --mock )

## clean: remove virtualenvs, caches, and generated data/models
clean:
	@for svc in $(SERVICES); do \
		rm -rf services/$$svc/.venv services/$$svc/.pytest_cache services/$$svc/**/__pycache__; \
	done
	rm -rf services/anomaly-detection/data services/anomaly-detection/models/*.joblib
	rm -rf services/forecasting/data services/forecasting/models/*.json
