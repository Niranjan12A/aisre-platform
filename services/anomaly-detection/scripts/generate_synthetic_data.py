#!/usr/bin/env python3
"""
Synthetic infrastructure metrics generator.

Generates a realistic, fully SYNTHETIC time-series dataset of infrastructure
metrics (CPU, memory, latency, error rate, request volume) with injected
anomalies (spikes, drift, flatlines, correlated multi-metric incidents).

No real infrastructure, customer, or production data is used anywhere in
this project. Everything produced by this script is simulated for demo
and training purposes only.

Usage:
    python scripts/generate_synthetic_data.py --out data/synthetic_metrics.csv \
        --days 14 --freq-seconds 60 --anomaly-rate 0.03 --seed 42
"""
from __future__ import annotations

import argparse
import os
from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class GeneratorConfig:
    days: int = 14
    freq_seconds: int = 60
    anomaly_rate: float = 0.03
    seed: int = 42


def _daily_seasonality(n: int, freq_seconds: int, amplitude: float, phase: float = 0.0) -> np.ndarray:
    """Simple sinusoidal daily seasonality (business-hours-like load curve)."""
    steps_per_day = max(1, int(86400 / freq_seconds))
    t = np.arange(n)
    return amplitude * (
        0.5 + 0.5 * np.sin(2 * np.pi * (t / steps_per_day) - phase)
    )


def generate_base_metrics(n: int, freq_seconds: int, rng: np.random.Generator) -> pd.DataFrame:
    """Generate correlated, realistic-looking baseline metrics."""
    # Request volume: daily seasonality + weekly damping + noise
    steps_per_day = max(1, int(86400 / freq_seconds))
    day_index = np.arange(n) // steps_per_day
    weekday = (day_index % 7)
    weekend_damping = np.where((weekday == 5) | (weekday == 6), 0.6, 1.0)

    request_volume = (
        200
        + _daily_seasonality(n, freq_seconds, amplitude=800, phase=0.15) * weekend_damping
        + rng.normal(0, 15, n)
    )
    request_volume = np.clip(request_volume, 5, None)

    # CPU utilization (%) correlates with request volume + own noise
    cpu_pct = (
        20
        + 45 * (request_volume / request_volume.max())
        + rng.normal(0, 3, n)
    )
    cpu_pct = np.clip(cpu_pct, 1, 100)

    # Memory utilization (%) trends slowly upward (simulated mild leak) then resets on "deploys"
    mem_base = 40 + _daily_seasonality(n, freq_seconds, amplitude=10, phase=0.3)
    mem_trend = np.cumsum(rng.normal(0.01, 0.02, n))
    mem_trend = mem_trend % 15  # sawtooth reset to emulate periodic restarts/deploys
    mem_pct = np.clip(mem_base + mem_trend + rng.normal(0, 2, n), 5, 100)

    # p99 latency (ms) correlates inversely-ish with headroom, rises with load
    latency_ms = (
        80
        + 120 * (cpu_pct / 100) ** 2
        + rng.normal(0, 8, n)
    )
    latency_ms = np.clip(latency_ms, 10, None)

    # error rate (%) baseline low, occasionally jitters with load
    error_rate_pct = np.clip(
        0.2 + 0.5 * (cpu_pct / 100) ** 3 + rng.normal(0, 0.08, n), 0, 100
    )

    return pd.DataFrame(
        {
            "cpu_pct": cpu_pct,
            "memory_pct": mem_pct,
            "latency_ms": latency_ms,
            "error_rate_pct": error_rate_pct,
            "request_volume": request_volume,
        }
    )


def inject_anomalies(
    df: pd.DataFrame, anomaly_rate: float, rng: np.random.Generator
) -> pd.DataFrame:
    """Inject labeled synthetic anomalies: spikes, drift, flatlines, correlated incidents."""
    df = df.copy()
    n = len(df)
    df["is_anomaly"] = 0
    df["anomaly_type"] = "none"

    # Target roughly `anomaly_rate` fraction of ROWS flagged anomalous (not
    # event count) — stop placing windows once that row budget is spent.
    target_anomalous_rows = max(1, int(n * anomaly_rate))
    anomaly_kinds = ["cpu_spike", "memory_leak_burst", "latency_spike", "error_storm", "flatline", "correlated_incident"]

    # Choose non-overlapping windows for anomalies
    used = np.zeros(n, dtype=bool)
    rows_used = 0
    attempts = 0
    max_attempts = max(200, target_anomalous_rows * 10)
    while rows_used < target_anomalous_rows and attempts < max_attempts:
        attempts += 1
        kind = anomaly_kinds[rng.integers(0, len(anomaly_kinds))]
        width = int(rng.integers(3, 15))
        width = min(width, target_anomalous_rows - rows_used) or width
        start = int(rng.integers(0, max(1, n - width)))
        window = slice(start, start + width)
        if used[window].any():
            continue
        used[window] = True
        rows_used += width

        if kind == "cpu_spike":
            df.loc[df.index[window], "cpu_pct"] = np.clip(
                df.loc[df.index[window], "cpu_pct"] + rng.uniform(35, 60), 0, 100
            )
        elif kind == "memory_leak_burst":
            ramp = np.linspace(0, rng.uniform(25, 45), width)
            df.loc[df.index[window], "memory_pct"] = np.clip(
                df.loc[df.index[window], "memory_pct"].to_numpy() + ramp, 0, 100
            )
        elif kind == "latency_spike":
            df.loc[df.index[window], "latency_ms"] = df.loc[df.index[window], "latency_ms"] * rng.uniform(4, 9)
        elif kind == "error_storm":
            df.loc[df.index[window], "error_rate_pct"] = np.clip(
                df.loc[df.index[window], "error_rate_pct"] + rng.uniform(15, 40), 0, 100
            )
        elif kind == "flatline":
            # request volume collapses -> classic "service down" signature
            df.loc[df.index[window], "request_volume"] = rng.uniform(0, 3)
            df.loc[df.index[window], "error_rate_pct"] = np.clip(
                df.loc[df.index[window], "error_rate_pct"] + rng.uniform(30, 60), 0, 100
            )
        elif kind == "correlated_incident":
            df.loc[df.index[window], "cpu_pct"] = np.clip(
                df.loc[df.index[window], "cpu_pct"] + rng.uniform(30, 50), 0, 100
            )
            df.loc[df.index[window], "latency_ms"] = df.loc[df.index[window], "latency_ms"] * rng.uniform(3, 6)
            df.loc[df.index[window], "error_rate_pct"] = np.clip(
                df.loc[df.index[window], "error_rate_pct"] + rng.uniform(10, 25), 0, 100
            )

        df.loc[df.index[window], "is_anomaly"] = 1
        df.loc[df.index[window], "anomaly_type"] = kind

    return df


def generate_dataset(cfg: GeneratorConfig) -> pd.DataFrame:
    rng = np.random.default_rng(cfg.seed)
    n = int((cfg.days * 86400) / cfg.freq_seconds)

    timestamps = pd.date_range(
        end=pd.Timestamp.utcnow().floor("min"),
        periods=n,
        freq=pd.Timedelta(seconds=cfg.freq_seconds),
    )

    base = generate_base_metrics(n, cfg.freq_seconds, rng)
    full = inject_anomalies(base, cfg.anomaly_rate, rng)
    full.insert(0, "timestamp", timestamps)
    return full


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="data/synthetic_metrics.csv", help="Output CSV path")
    parser.add_argument("--days", type=int, default=14, help="Number of days of synthetic history")
    parser.add_argument("--freq-seconds", type=int, default=60, help="Sampling interval in seconds")
    parser.add_argument("--anomaly-rate", type=float, default=0.03, help="Approx fraction of rows flagged anomalous")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducibility")
    args = parser.parse_args()

    cfg = GeneratorConfig(
        days=args.days,
        freq_seconds=args.freq_seconds,
        anomaly_rate=args.anomaly_rate,
        seed=args.seed,
    )
    df = generate_dataset(cfg)

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    df.to_csv(args.out, index=False)

    n_anom = int(df["is_anomaly"].sum())
    print(f"Generated {len(df):,} rows -> {args.out}")
    print(f"Injected anomalies: {n_anom:,} ({n_anom / len(df):.2%})")
    print(df["anomaly_type"].value_counts())


if __name__ == "__main__":
    main()
