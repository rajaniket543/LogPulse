"""Detectors, the spike-versus-anomaly rule and rising-trend early warnings.

A "signal" is an independent metric group (errors, volume, novelty, latency, restarts).
Robust z-score and EWMA decide whether a group is elevated; IsolationForest only
corroborates, so one noisy metric cannot count itself twice.
"""
from __future__ import annotations

import math
from typing import Any, Optional

import numpy as np
import pandas as pd

from .config import Config

try:
    from sklearn.ensemble import IsolationForest
except ImportError:  # pragma: no cover - depends on environment
    IsolationForest = None

# metric -> (group, kind, count column that must reach min_events)
METRICS = {
    "errors": ("errors", "count", "errors"),
    "warns": ("errors", "count", "warns"),
    "key_events": ("errors", "count", "key_events"),
    "error_rate": ("errors", "rate", "errors"),
    "warn_rate": ("errors", "rate", "warns"),
    "key_rate": ("errors", "rate", "key_events"),
    "volume": ("volume", "count", "volume"),
    "new_templates": ("novelty", "count", "new_templates"),
    "latency_ratio_p95": ("latency", "ratio", "latency_n"),
    "restarts": ("restarts", "count", "restarts"),
    "timeouts": ("errors", "count", "timeouts"),
    "retries": ("errors", "count", "retries"),
    "connection_failures": ("errors", "count", "connection_failures"),
    "slow_requests": ("latency", "count", "slow_requests"),
    "resource_pressure": ("resource", "count", "resource_pressure"),
}
TREND_METRICS = ["errors", "warns", "key_events", "latency_ratio_p95", "new_templates", "restarts",
                 "timeouts", "slow_requests", "resource_pressure"]


def categorize(flagged: set[str]) -> list[str]:
    """Anomaly categories from the elevated metrics, primary first."""
    out = []
    if "resource_pressure" in flagged:
        out.append("resource-pressure (proxy)")
    if flagged & {"latency_ratio_p95", "slow_requests"}:
        out.append("response-time increase")
    if any(METRICS[m][0] == "errors" for m in flagged):
        out.append("error spike")
    return out or ["volume/novelty change"]


def baseline(table: pd.DataFrame,
             fit_mask: Optional[np.ndarray] = None) -> dict[str, tuple[float, float]]:
    """(median, robust scale) per metric over non-empty fitting windows."""
    fit = table[fit_mask] if fit_mask is not None else table
    fit = fit[fit["volume"] > 0]
    out = {}
    for name, (_, kind, _support) in METRICS.items():
        values = fit[name].dropna().to_numpy(dtype=float)
        if not len(values):
            out[name] = (0.0, 1.0)
            continue
        median = float(np.median(values))
        mad = 1.4826 * float(np.median(np.abs(values - median)))
        if kind == "count":
            floor = max(1.0, math.sqrt(median))
        elif kind == "rate":
            floor = 0.02
        else:  # latency relative to the endpoint's own p95
            floor = max(0.1, 0.1 * median)
        out[name] = (median, max(mad, floor))
    return out


def _ewma_flags(values: np.ndarray, active: np.ndarray, supported: np.ndarray,
                start: tuple[float, float], cfg: Config) -> np.ndarray:
    """Causal EWMA control chart; flagged values are clipped before updating the state."""
    mean, scale = start
    floor, var = scale, scale * scale
    flags = np.zeros(len(values), dtype=bool)
    for i, value in enumerate(values):
        if not active[i] or not np.isfinite(value):
            continue
        std = max(math.sqrt(var), floor)
        limit = mean + cfg.ewma_k * std
        if value > limit and supported[i]:
            flags[i] = True
            value = limit
        delta = value - mean
        mean += cfg.ewma_alpha * delta
        var = (1 - cfg.ewma_alpha) * (var + cfg.ewma_alpha * delta * delta)
    return flags


def _iforest_flags(table: pd.DataFrame, fit: Optional[np.ndarray], cfg: Config) -> np.ndarray:
    flags = np.zeros(len(table), dtype=bool)
    if IsolationForest is None:
        return flags
    features = np.column_stack([
        np.log1p(table[c].to_numpy(dtype=float)) for c in
        ("volume", "errors", "warns", "key_events", "unique_templates", "new_templates",
         "restarts", "slow_requests", "resource_pressure")
    ] + [table["error_rate"], table["key_rate"],
         np.log1p(table["latency_ratio_p95"].fillna(0).to_numpy(dtype=float))])
    active = table["volume"].to_numpy() > 0
    fit_mask = active if fit is None else active & fit
    if fit_mask.sum() < 20:
        return flags
    model = IsolationForest(n_estimators=100, random_state=cfg.seed).fit(features[fit_mask])
    scores = -model.score_samples(features)
    threshold = np.quantile(scores[fit_mask], 1 - cfg.iforest_contamination)
    return (scores > threshold) & active


def detect(table: pd.DataFrame, cfg: Config,
           fit_mask: Optional[np.ndarray] = None) -> dict[str, Any]:
    """Return per-window flags and classified episodes.

    `fit_mask` limits baselines and model fitting to those windows.
    """
    n = len(table)
    base = baseline(table, fit_mask)
    active = table["volume"].to_numpy() > 0
    fitting = np.arange(n) if fit_mask is None else np.flatnonzero(fit_mask)
    # everything is new at the start of the fitting data
    warmup = fitting[:int(math.ceil(len(fitting) * cfg.warmup_fraction))]
    group_flags: dict[str, np.ndarray] = {}
    max_z = np.zeros(n)
    driver = np.array([""] * n, dtype=object)
    metric_flags: dict[str, np.ndarray] = {}
    for name, (group, kind, support) in METRICS.items():
        values = table[name].to_numpy(dtype=float)
        supported = table[support].to_numpy(dtype=float) >= cfg.min_events
        if name == "volume":
            supported = values - base[name][0] >= cfg.min_events
        if group == "novelty":
            supported[warmup] = False
        median, scale = base[name]
        z = np.where(np.isfinite(values), (values - median) / scale, 0.0)
        z_flag = (z > cfg.z_threshold) & supported & active
        flag = z_flag | _ewma_flags(values, active, supported, base[name], cfg)
        metric_flags[name] = flag
        group_flags[group] = group_flags.get(group, np.zeros(n, dtype=bool)) | flag
        better = flag & (z > max_z)
        max_z[better] = z[better]
        driver[better] = name
    signals = np.sum(list(group_flags.values()), axis=0).astype(int)
    iforest = _iforest_flags(table, fit_mask, cfg)
    flagged = signals > 0
    episodes = build_episodes(flagged, signals, cfg)
    for ep in episodes:
        span = slice(ep["start"], ep["end"] + 1)
        ep["groups"] = sorted(g for g, f in group_flags.items() if f[span].any())
        peak = ep["start"] + int(np.argmax(max_z[span]))
        ep["max_z"] = round(float(max_z[peak]), 2)
        ep["driver"] = driver[peak] or "volume"
        ep["iforest"] = bool(iforest[span].any())
        ep["categories"] = categorize({m for m, f in metric_flags.items() if f[span].any()})
        ep["category"] = ep["categories"][0]
        fatal = bool(table["fatals"].to_numpy()[span].sum() > 0)
        ep["severity"], ep["confidence"] = grade(ep, fatal, cfg)
    return {"signals": signals, "flagged": flagged, "iforest": iforest, "episodes": episodes,
            "baseline": base}


def build_episodes(flagged: np.ndarray, signals: np.ndarray, cfg: Config) -> list[dict[str, Any]]:
    """Group consecutive flagged windows and apply the spike-vs-anomaly rule."""
    episodes, i, n = [], 0, len(flagged)
    while i < n:
        if not flagged[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and flagged[j + 1]:
            j += 1
        length = j - i + 1
        peak = int(signals[i:j + 1].max())
        real = length >= cfg.consecutive_k or peak >= cfg.min_signals
        episodes.append({"start": i, "end": j, "length": length, "signals": peak,
                         "kind": "anomaly" if real else "transient_spike"})
        i = j + 1
    return episodes


def grade(ep: dict[str, Any], fatal: bool, cfg: Config) -> tuple[str, float]:
    """Heuristic severity and confidence score (not a calibrated probability)."""
    confidence = 0.35 + 0.15 * (ep["signals"] - 1) + (0.15 if ep.get("iforest") else 0.0)
    confidence += 0.2 * min(1.0, ep["length"] / cfg.consecutive_k)
    if ep["kind"] != "anomaly":
        return "low", round(min(confidence, 0.4), 2)
    z, length = ep.get("max_z", 0.0), ep["length"]
    if z >= 15 or (fatal and length >= cfg.consecutive_k):
        severity = "critical"
    elif z >= 8 or length >= 2 * cfg.consecutive_k:
        severity = "high"
    elif z >= 5 or length >= cfg.consecutive_k:
        severity = "medium"
    else:
        severity = "low"
    return severity, round(min(confidence, 0.95), 2)


def mann_kendall(values: np.ndarray) -> tuple[float, float]:
    """(S statistic, one-sided p-value for an increasing trend), tie corrected."""
    n = len(values)
    diff = np.sign(values[None, :] - values[:, None])
    s = float(np.triu(diff, 1).sum())
    _, ties = np.unique(values, return_counts=True)
    var = (n * (n - 1) * (2 * n + 5) - np.sum(ties * (ties - 1) * (2 * ties + 5))) / 18.0
    if var <= 0 or s <= 0:
        return s, 1.0
    return s, 0.5 * math.erfc((s - 1) / math.sqrt(var) / math.sqrt(2))


def early_warnings(table: pd.DataFrame, detection: dict[str, Any],
                   cfg: Config) -> list[dict[str, Any]]:
    """Significant, material rises seen using only past windows, outside ongoing anomalies."""
    n, length = len(table), cfg.trend_len
    in_anomaly = np.zeros(n, dtype=bool)
    anomalies = [e for e in detection["episodes"] if e["kind"] == "anomaly"]
    for ep in anomalies:
        in_anomaly[ep["start"]:ep["end"] + 1] = True
    third = max(2, length // 3)
    active = table["volume"].to_numpy() > 0
    triggers: dict[int, list[tuple[str, float, float]]] = {}
    for name in TREND_METRICS:
        median, scale = detection["baseline"][name]
        values = table[name].fillna(median).to_numpy(dtype=float)
        for i in range(length - 1, n):
            window = values[i - length + 1:i + 1]
            rise = window[-third:].mean() - window[:third].mean()
            if rise < cfg.trend_min_rise * scale or in_anomaly[i]:
                continue
            if active[i - length + 1:i + 1].sum() < length - 2:
                continue  # a gap between log files is not a rising trend
            if name != "latency_ratio_p95" and window[-third:].sum() < cfg.min_events:
                continue
            _, p_value = mann_kendall(window)
            if p_value < cfg.trend_p:
                slope = float(np.polyfit(np.arange(length), window, 1)[0])
                triggers.setdefault(i, []).append((name, slope, p_value))

    warnings: list[dict[str, Any]] = []
    last = -10 * length
    for i in sorted(triggers):
        if i - last > length:
            warnings.append({"raised": i, "last": i, "metrics": {}})
        last = i
        warning = warnings[-1]
        warning["last"] = i
        for name, slope, p_value in triggers[i]:
            warning["metrics"].setdefault(name, {"slope_per_window": round(slope, 3),
                                                 "p_value": float(f"{p_value:.2g}")})
    for warning in warnings:
        following = next((e for e in anomalies
                          if warning["raised"] < e["start"] <= warning["raised"] + cfg.warning_horizon),
                         None)
        warning["next_anomaly_start"] = following["start"] if following else None
        warning["lead_windows"] = (following["start"] - warning["raised"] - 1) if following else None
    return warnings
