"""Anomaly Detection FastAPI service.

Serves a scikit-learn IsolationForest model trained on SYNTHETIC infrastructure
metrics (CPU, memory, latency, error rate, request volume) to score incoming
metric windows for anomalousness. Exposes Prometheus metrics for observability.
"""
from __future__ import annotations

import logging
import time

import numpy as np
from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

from app.model_loader import FEATURE_COLUMNS, LoadedModel, load_model
from app.schemas import HealthResponse, PredictRequest, PredictResponse, WindowVerdict

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("anomaly_detection")

app = FastAPI(
    title="AISRE Anomaly Detection Service",
    description=(
        "Detects anomalies in infrastructure metrics using a scikit-learn IsolationForest "
        "model trained on synthetic data. Part of the AISRE platform."
    ),
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Prometheus metrics -----------------------------------------------------
PREDICT_REQUESTS = Counter(
    "anomaly_predict_requests_total", "Total number of /predict requests", ["service_name"]
)
PREDICT_ANOMALIES = Counter(
    "anomaly_predict_anomalies_total", "Total number of anomalous windows detected", ["service_name"]
)
PREDICT_LATENCY = Histogram(
    "anomaly_predict_latency_seconds", "Latency of /predict requests in seconds"
)
MODEL_LOADED_GAUGE = Gauge(
    "anomaly_model_loaded", "1 if a trained model artifact is loaded, 0 if using fallback heuristic"
)

_model: LoadedModel = load_model()
MODEL_LOADED_GAUGE.set(0 if _model.is_fallback else 1)


def _score_windows(request: PredictRequest) -> PredictResponse:
    X = np.array(
        [[getattr(w, col) for col in FEATURE_COLUMNS] for w in request.windows], dtype=float
    )
    scores, is_anomaly = _model.score_batch(X)

    results: list[WindowVerdict] = []
    anomaly_count = 0
    for i, (score, anomaly) in enumerate(zip(scores, is_anomaly, strict=False)):
        anomaly = bool(anomaly)
        anomaly_count += int(anomaly)
        contributing = _top_contributing_metrics(X[i]) if anomaly else []
        results.append(
            WindowVerdict(
                index=i,
                anomaly_score=round(float(score), 6),
                is_anomaly=anomaly,
                verdict="anomaly" if anomaly else "normal",
                contributing_metrics=contributing,
            )
        )

    return PredictResponse(
        service_name=request.service_name,
        model_version=_model.version,
        results=results,
        anomaly_count=anomaly_count,
        evaluated_count=len(results),
    )


def _top_contributing_metrics(row: np.ndarray, top_n: int = 2) -> list[str]:
    """Heuristic explanation: which raw metrics are furthest from a 'typical' midpoint.

    This is a lightweight, model-agnostic explanation aid for the dashboard/copilot,
    not a substitute for real feature-attribution (e.g. SHAP).
    """
    typical_midpoints = np.array([40.0, 45.0, 120.0, 1.0, 400.0])  # rough centers per FEATURE_COLUMNS
    typical_scale = np.array([25.0, 20.0, 80.0, 2.0, 350.0])
    z = np.abs((row - typical_midpoints) / typical_scale)
    order = np.argsort(-z)[:top_n]
    return [FEATURE_COLUMNS[i] for i in order]


@app.post("/predict", response_model=PredictResponse)
def predict(request: PredictRequest) -> PredictResponse:
    start = time.perf_counter()
    response = _score_windows(request)
    PREDICT_LATENCY.observe(time.perf_counter() - start)

    label = request.service_name or "unknown"
    PREDICT_REQUESTS.labels(service_name=label).inc()
    if response.anomaly_count:
        PREDICT_ANOMALIES.labels(service_name=label).inc(response.anomaly_count)

    return response


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        model_loaded=not _model.is_fallback,
        model_version=_model.version,
    )


@app.get("/metrics")
def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/")
def root() -> dict:
    return {
        "service": "anomaly-detection",
        "status": "running",
        "docs": "/docs",
        "endpoints": ["/predict", "/health", "/metrics"],
    }
