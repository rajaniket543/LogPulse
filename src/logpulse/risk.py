"""Risk patterns and High / Medium / Low levels. Everything at window t uses windows <= t.

Pattern limits are percentiles of TRAINING windows. Level thresholds come from VALIDATION only.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

PATTERNS = {
    "error_spike": "error spike",
    "resource_saturation": "resource saturation (keyword proxy)",
    "latency_rising": "latency increasing",
    "retries_timeouts": "repeated retries or timeouts",
    "new_templates": "new, unseen message types",
    "stalled_lifecycle": "stalled lifecycle step",
}
SPAN = 6
HIGH_BUDGET, MEDIUM_BUDGET = 0.10, 0.30  # share of validation windows at High, at High or Medium
LEVELS = ["High", "Medium", "Low"]


def signals(windows: pd.DataFrame) -> pd.DataFrame:
    """The value each pattern watches, per window, from that window and the ones before it."""
    out = pd.DataFrame(index=windows.index)
    out["error_spike"] = windows["errors"].astype(float)
    out["resource_saturation"] = windows["resource_pressure"].rolling(SPAN, min_periods=1).sum()
    latency = windows["latency_ratio_p95"].astype(float)
    recent = latency.rolling(SPAN, min_periods=2).mean()
    rising = recent > recent.shift(SPAN)
    out["latency_rising"] = recent.where(rising, 0.0).fillna(0.0)
    out["retries_timeouts"] = (windows["retries"] + windows["timeouts"]).rolling(
        SPAN, min_periods=1).sum()
    out["new_templates"] = windows["new_templates"].rolling(3, min_periods=1).sum()
    return out


def limits(values: pd.DataFrame, fit: np.ndarray) -> dict[str, float]:
    """99th percentile of the training windows, with a floor so one stray line is not a pattern."""
    floors = {"error_spike": 3.0, "resource_saturation": 1.0, "latency_rising": 1.0,
              "retries_timeouts": 3.0, "new_templates": 1.0}
    train = values[fit] if fit.any() else values
    return {name: max(floors[name], float(np.percentile(train[name], 99))) for name in values}


def active(values: pd.DataFrame, bounds: dict[str, float], window: int) -> list[dict[str, Any]]:
    row = values.iloc[window]
    return [{"pattern": name, "label": PATTERNS[name], "value": round(float(row[name]), 3),
             "limit": round(bounds[name], 3)}
            for name in values if row[name] > bounds[name]]


def level_thresholds(validation_risk: np.ndarray) -> dict[str, float]:
    return {"High": float(np.quantile(validation_risk, 1 - HIGH_BUDGET)),
            "Medium": float(np.quantile(validation_risk, 1 - MEDIUM_BUDGET))}


def level_of(risk: float, thresholds: dict[str, float]) -> str:
    return ("High" if risk >= thresholds["High"] else
            "Medium" if risk >= thresholds["Medium"] else "Low")


def scores(truth: np.ndarray, flagged: np.ndarray) -> dict[str, Any]:
    tp, fp = int((truth & flagged).sum()), int((~truth & flagged).sum())
    fn = int((truth & ~flagged).sum())
    return {"flagged": tp + fp, "correct": tp, "missed": fn,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "share_of_time": float(flagged.mean()) if len(flagged) else None}


def level_report(truth: np.ndarray, risk: np.ndarray, validation: np.ndarray, test: np.ndarray,
                 positive: np.ndarray, errors: np.ndarray) -> dict[str, Any]:
    """Held-out precision and recall at each level, next to simple baselines."""
    thresholds = level_thresholds(risk[validation])
    out: dict[str, Any] = {"thresholds": thresholds, "budgets": {"High": HIGH_BUDGET,
                           "High or Medium": MEDIUM_BUDGET}, "base_rate": float(truth[test].mean())}
    burst = errors > np.percentile(errors[validation], 90)
    order = np.arange(len(errors))
    since = order - np.maximum.accumulate(np.where(burst, order, -10_000))
    recency = -since.astype(float)
    methods = {"LogPulse model": risk, "recency of errors": recency}
    rows = []
    for name, score in methods.items():
        bounds = level_thresholds(score[validation])
        for label, cut in (("High", bounds["High"]), ("High or Medium", bounds["Medium"])):
            rows.append({"method": name, "level": label,
                         **scores(truth[test], score[test] >= cut)})
    rows.append({"method": "last window had an alert", "level": "on or off",
                 **scores(truth[test], positive[test])})
    rows.append({"method": "base rate (flag everything)", "level": "always",
                 **scores(truth[test], np.ones(int(test.sum()), dtype=bool))})
    out["rows"] = rows
    return out


def vm_state_probabilities(model: dict[str, Any], fit_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """P(build exceeds its limit | the rule that raised the alarm), counted on training VMs."""
    exceeded = [r["build_s"] is not None and r["build_s"] > model["limit_build"] for r in fit_rows]
    base = (sum(exceeded) + 1) / (len(fit_rows) + 2)
    out: dict[str, Any] = {"base_rate": base, "states": {}}
    states = {"no 'VM Started' event yet": lambda r: r["started_s"] is None
              or r["started_s"] > model["limit_start"],
              "build still running": lambda r: r["build_s"] is None
              or r["build_s"] > model["crossing"]}
    for name, reached in states.items():
        hits = [flag for r, flag in zip(fit_rows, exceeded) if reached(r)]
        out["states"][name] = {"vms": len(hits), "exceeded": int(sum(hits)),
                               "probability": (sum(hits) + 1) / (len(hits) + 2)}
    return out


def vm_level(probability: float, base: float) -> str:
    return "High" if probability >= 0.5 else "Medium" if probability >= 3 * base else "Low"


__all__ = ["PATTERNS", "LEVELS", "signals", "limits", "active", "level_of", "level_report",
           "level_thresholds", "vm_state_probabilities", "vm_level", "scores"]
