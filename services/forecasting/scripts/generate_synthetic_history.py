#!/usr/bin/env python3
"""
Generates SYNTHETIC historical resource-usage time series for the forecasting
service's demo/training data (e.g. disk usage trending toward exhaustion,
memory usage with weekly seasonality). No real infrastructure data is used.

Usage:
    python scripts/generate_synthetic_history.py --out data/synthetic_history.csv --days 30
"""
from __future__ import annotations

import argparse
import os

import numpy as np
import pandas as pd


def generate_history(days: int, freq_minutes: int, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    steps_per_day = int(1440 / freq_minutes)
    n = days * steps_per_day

    t = np.arange(n)
    daily_cycle = 5 * np.sin(2 * np.pi * t / steps_per_day)
    weekly_cycle = 3 * np.sin(2 * np.pi * t / (steps_per_day * 7))
    # Slow upward drift simulating gradual disk/capacity consumption
    trend = 0.015 * t
    noise = rng.normal(0, 1.2, n)

    disk_usage_pct = 35 + trend + daily_cycle + weekly_cycle + noise
    disk_usage_pct = np.clip(disk_usage_pct, 0, 100)

    timestamps = pd.date_range(
        end=pd.Timestamp.utcnow().floor("min"),
        periods=n,
        freq=pd.Timedelta(minutes=freq_minutes),
    )

    return pd.DataFrame({"timestamp": timestamps, "disk_usage_pct": disk_usage_pct})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="data/synthetic_history.csv")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--freq-minutes", type=int, default=15)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()

    df = generate_history(args.days, args.freq_minutes, args.seed)
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    df.to_csv(args.out, index=False)
    print(f"Generated {len(df):,} rows -> {args.out}")
    print(df.describe())


if __name__ == "__main__":
    main()
