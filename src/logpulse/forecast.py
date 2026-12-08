"""Forecast a leading indicator and estimate time until it crosses a risk threshold.

Indicator: log(1 + errors in the last 6 windows). Threshold: its 90th percentile on training
data. Methods are chosen on validation data and scored by rolling-origin backtest on test data.
"""
from __future__ import annotations

from typing import Any, Callable

import numpy as np
import pandas as pd

HORIZON = 12
TOLERANCE = 2  # windows


def indicator(errors: pd.Series, span: int = 6) -> np.ndarray:
    return np.log1p(errors.astype(float).rolling(span, min_periods=1).sum()).to_numpy()


def naive(history: np.ndarray, h: int) -> np.ndarray:
    return np.full(h, history[-1])


def linear(history: np.ndarray, h: int, span: int = 12) -> np.ndarray:
    y = history[-span:]
    if len(y) < 2:
        return naive(history, h)
    slope, intercept = np.polyfit(np.arange(len(y)), y, 1)
    return np.maximum(0.0, intercept + slope * (len(y) - 1 + np.arange(1, h + 1)))


def holt(history: np.ndarray, h: int, alpha: float = 0.5, beta: float = 0.2,
         damping: float = 0.9) -> np.ndarray:
    """Holt's damped linear trend on the recent history."""
    y = history[-72:]
    level, trend = y[0], 0.0
    for value in y[1:]:
        previous = level
        level = alpha * value + (1 - alpha) * (previous + damping * trend)
        trend = beta * (level - previous) + (1 - beta) * damping * trend
    steps = np.cumsum(damping ** np.arange(1, h + 1))
    return np.maximum(0.0, level + trend * steps)


METHODS: dict[str, Callable[[np.ndarray, int], np.ndarray]] = {
    "last value (baseline)": naive, "linear trend": linear, "damped Holt": holt}


def forecasts(series: np.ndarray, origins: np.ndarray, method: Callable, h: int) -> np.ndarray:
    return np.array([method(series[:o + 1], h) for o in origins]).reshape(len(origins), h)


def actuals(series: np.ndarray, origins: np.ndarray, h: int) -> np.ndarray:
    return np.array([series[o + 1:o + 1 + h] for o in origins]).reshape(len(origins), h)


def first_crossing(values: np.ndarray, threshold: float) -> int | None:
    over = np.flatnonzero(values >= threshold)
    return int(over[0]) + 1 if len(over) else None


def time_to_failure(series: np.ndarray, origins: np.ndarray, predicted: np.ndarray,
                    threshold: float, h: int) -> dict[str, Any]:
    """Only origins currently below the threshold: will it cross, and when?"""
    estimates = correct = events = found = 0
    for o, forecast in zip(origins, predicted):
        if series[o] >= threshold:
            continue
        real = first_crossing(series[o + 1:o + 1 + h], threshold)
        guess = first_crossing(forecast, threshold)
        events += real is not None
        if guess is not None:
            estimates += 1
            hit = real is not None and abs(real - guess) <= TOLERANCE
            correct += hit
            found += hit
    return {"origins_below_threshold": int((series[origins] < threshold).sum()),
            "real_crossings": int(events), "estimates": int(estimates),
            "correct_within_tolerance": int(correct), "tolerance_windows": TOLERANCE,
            "precision": correct / estimates if estimates else None,
            "recall": found / events if events else None}


def run(errors: pd.Series, horizon: int = HORIZON) -> dict[str, Any]:
    series = indicator(errors)
    n = len(series)
    a, b = int(n * 0.6), int(n * 0.8)
    threshold = float(np.percentile(series[:a], 90))
    validation = np.arange(a, b - horizon)
    test = np.arange(b, n - horizon)
    results, chosen, best = {}, "", np.inf
    cache = {}
    for name, method in METHODS.items():
        val = forecasts(series, validation, method, horizon)
        mae_val = float(np.mean(np.abs(val - actuals(series, validation, horizon))))
        predicted = forecasts(series, test, method, horizon)
        error = np.abs(predicted - actuals(series, test, horizon))
        results[name] = {"validation_mae": mae_val, "test_mae": float(error.mean()),
                         "test_mae_by_horizon": [round(float(v), 3) for v in error.mean(axis=0)],
                         "time_to_failure": time_to_failure(series, test, predicted, threshold,
                                                            horizon)}
        cache[name] = (val, predicted)
        if mae_val < best:
            chosen, best = name, mae_val
    # 80% interval from validation residuals, per step ahead
    residuals = actuals(series, validation, horizon) - cache[chosen][0]
    low, high = np.quantile(residuals, [0.1, 0.9], axis=0)
    by_method = {}
    for name, (val, pred) in cache.items():
        spread = np.quantile(actuals(series, validation, horizon) - val, [0.1, 0.9], axis=0)
        by_method[name] = {"forecast": np.round(pred, 3).tolist(),
                           "interval_low": np.round(spread[0], 3).tolist(),
                           "interval_high": np.round(spread[1], 3).tolist()}
    predicted = cache[chosen][1]
    inside = actuals(series, test, horizon)
    coverage = float(np.mean((inside >= predicted + low) & (inside <= predicted + high)))
    rows = []
    for o, forecast in zip(test, predicted):
        eta = first_crossing(forecast, threshold) if series[o] < threshold else 0
        rows.append({"window": int(o), "indicator": float(series[o]),
                     "forecast_peak": float(forecast.max()),
                     "eta": eta,
                     "eta_earliest": first_crossing(forecast + high, threshold)
                     if series[o] < threshold else 0,
                     "eta_latest": first_crossing(forecast + low, threshold)
                     if series[o] < threshold else 0,
                     "forecast": [round(float(v), 3) for v in forecast]})
    return {"indicator": "log(1 + errors in the last 6 windows)", "threshold": threshold,
            "horizon": horizon, "chosen": chosen, "methods": results,
            "interval_80_coverage": coverage,
            "interval_low": [round(float(v), 3) for v in low],
            "interval_high": [round(float(v), 3) for v in high],
            "test_origins": int(len(test)), "series": [round(float(v), 3) for v in series],
            "rows": rows, "by_method": by_method}
