"""Tune on fit windows only, score on test windows, always next to trivial baselines."""
from __future__ import annotations

from dataclasses import replace
from typing import Any, Optional

import numpy as np
import pandas as pd

from .anomaly import detect, early_warnings
from .config import Config
from .metrics import Grid

Z_GRID = (0.5, 1.5, 2.5, 3.5, 5.0, 8.0)
# k=1 would switch the spike-versus-anomaly rule off, so tuning may only pick 2 or 3
K_GRID = (2, 3)
COMPARE_K = (1, 2, 3)
MIN_EVENTS_GRID = (1, 3)


def window_truth(table: pd.DataFrame, cfg: Config) -> tuple[np.ndarray, np.ndarray]:
    """(positive, scorable) per window; empty or unlabelled windows are not scored."""
    labeled = table["labeled_events"].to_numpy()
    positives = table["label_events"].to_numpy()
    share = positives / np.maximum(labeled, 1)
    return (positives > 0) & (share > cfg.label_min_fraction), labeled > 0


def split_masks(table: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """(fit, test) windows from the per-window count of fit events; mixed windows are neither."""
    volume = table["volume"].to_numpy()
    fit_events = table["fit_events"].to_numpy()
    return (volume > 0) & (fit_events == volume), (volume > 0) & (fit_events == 0)


def test_period(table: pd.DataFrame) -> np.ndarray:
    """Whether each window lies in the test part, empty windows included."""
    volume = table["volume"].to_numpy()
    _, test = split_masks(table)
    last_active = np.maximum.accumulate(np.where(volume > 0, np.arange(len(table)), 0))
    return test[last_active]


def predictions(n: int, episodes: list[dict[str, Any]]) -> np.ndarray:
    out = np.zeros(n, dtype=bool)
    for ep in episodes:
        if ep["kind"] == "anomaly":
            out[ep["start"]:ep["end"] + 1] = True
    return out


def scores(truth: np.ndarray, pred: np.ndarray) -> dict[str, Any]:
    tp = int((truth & pred).sum())
    fp = int((~truth & pred).sum())
    fn = int((truth & ~pred).sum())
    tn = int((~truth & ~pred).sum())
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
            "false_alarm_rate": fp / (fp + tn) if fp + tn else None}


def baselines(truth: np.ndarray, pred: np.ndarray) -> dict[str, dict[str, Optional[float]]]:
    """Expected scores of flagging everything, and of flagging at random as often as we do."""
    base = float(truth.mean()) if len(truth) else 0.0
    rate = float(pred.mean()) if len(pred) else 0.0

    def row(flag_rate: float) -> dict[str, Optional[float]]:
        precision = base if flag_rate else None
        f1 = 2 * base * flag_rate / (base + flag_rate) if base + flag_rate else None
        return {"precision": precision, "recall": flag_rate, "f1": f1,
                "false_alarm_rate": flag_rate}

    return {"flag_everything": row(1.0), "random_same_rate": row(rate)}


def tune(table: pd.DataFrame, cfg: Config,
         k_grid: tuple[int, ...] = K_GRID) -> tuple[Config, Optional[float]]:
    """Grid search on the leading fit windows. Without positives there, keep the defaults."""
    truth, scorable = window_truth(table, cfg)
    fit, _ = split_masks(table)
    if not (truth & fit).any():
        return cfg, None
    cut = int(np.flatnonzero(fit)[-1]) + 1
    train = table.iloc[:cut]
    mask = (scorable & fit)[:cut]
    best, best_f1 = cfg, -1.0
    for min_events in MIN_EVENTS_GRID:
        for z in Z_GRID:
            base_cfg = replace(cfg, z_threshold=z, min_events=min_events)
            detection = detect(train, base_cfg, fit[:cut])
            for k in k_grid:
                candidate = replace(base_cfg, consecutive_k=k)
                pred = predictions(cut, _reclassify(detection["episodes"], candidate))
                f1 = scores(truth[:cut][mask], pred[mask])["f1"] or 0.0
                if f1 > best_f1:
                    best, best_f1 = candidate, f1
    return best, best_f1


def _reclassify(episodes: list[dict[str, Any]], cfg: Config) -> list[dict[str, Any]]:
    """`consecutive_k` only changes the episode rule, so detectors need not be rerun."""
    return [{**e, "kind": "anomaly" if e["length"] >= cfg.consecutive_k
             or e["signals"] >= cfg.min_signals else "transient_spike"} for e in episodes]


def early_stats(table: pd.DataFrame, warnings: list[dict[str, Any]], truth: np.ndarray,
                cfg: Config) -> dict[str, Any]:
    """Trend warnings raised in the test period against the labelled windows that follow."""
    _, scorable = window_truth(table, cfg)
    test = split_masks(table)[1] & scorable
    period = test_period(table)
    horizon = cfg.warning_horizon
    ahead = np.array([truth[i + 1:i + 1 + horizon].any() for i in range(len(table))])
    for w in warnings:
        after = np.flatnonzero(truth[w["raised"] + 1:w["raised"] + 1 + horizon])
        w["in_test"] = bool(period[w["raised"]])
        w["next_positive"] = int(w["raised"] + 1 + after[0]) if len(after) else None
    raised = [w["raised"] for w in warnings if w["in_test"]]
    runs = _onsets(truth, test)
    leads = []
    for first, _ in runs:
        before = [r for r in raised if first - horizon <= r < first]
        if before:
            leads.append(first - min(before) - 1)
    return {"trend_warnings_in_test": len(raised), "positive_runs": len(runs),
            "runs_with_prior_warning": len(leads),
            "median_lead_windows": float(np.median(leads)) if leads else None,
            "warnings_followed": int(sum(ahead[r] for r in raised)),
            "chance_followed": float(ahead[test].mean()) if test.any() else None,
            "horizon_windows": horizon}


def compare_k(table: pd.DataFrame, cfg: Config) -> list[dict[str, Any]]:
    """Held-out results with k fixed at 1, 2 and 3, other thresholds tuned on fit data each time."""
    truth, scorable = window_truth(table, cfg)
    fit, test = split_masks(table)
    test = test & scorable
    rows = []
    for k in COMPARE_K:
        chosen, train_f1 = tune(table, cfg, (k,))
        if train_f1 is None:
            return []
        detection = detect(table, chosen, fit)
        episodes = detection["episodes"]
        early = early_stats(table, early_warnings(table, detection, chosen), truth, chosen)
        pred = predictions(len(table), episodes)
        spikes = [e for e in episodes
                  if e["kind"] == "transient_spike" and test[e["start"]:e["end"] + 1].any()]
        suppressed = np.zeros(len(table), dtype=bool)
        for e in spikes:
            suppressed[e["start"]:e["end"] + 1] = True
        rows.append({"k": k, "z_threshold": chosen.z_threshold, "min_events": chosen.min_events,
                     "fit_f1": train_f1, **scores(truth[test], pred[test]),
                     "spikes_suppressed": len(spikes),
                     "suppressed_windows_that_were_positive": int((suppressed & test & truth).sum()),
                     "early_warning": early})
    return rows


def _onsets(truth: np.ndarray, test: np.ndarray) -> list[tuple[int, int]]:
    """Runs of consecutive positive test windows."""
    runs, i, n = [], 0, len(truth)
    positive = truth & test
    while i < n:
        if positive[i]:
            j = i
            while j + 1 < n and positive[j + 1]:
                j += 1
            runs.append((i, j))
            i = j + 1
        else:
            i += 1
    return runs


def evaluate(table: pd.DataFrame, grid: Grid, detection: dict[str, Any],
             warnings: list[dict[str, Any]], cfg: Config,
             train_f1: Optional[float]) -> dict[str, Any]:
    truth, scorable = window_truth(table, cfg)
    fit, test = split_masks(table)
    test = test & scorable
    pred = predictions(len(table), detection["episodes"])
    runs = _onsets(truth, test)
    result: dict[str, Any] = {
        "mode": "labeled",
        "tuned": train_f1 is not None,
        "params": {"z_threshold": cfg.z_threshold, "consecutive_k": cfg.consecutive_k,
                   "min_events": cfg.min_events},
        "train_f1": train_f1,
        "windows": {"fit": int(fit.sum()), "test": int(test.sum()),
                    "test_positive": int((truth & test).sum())},
        "test": scores(truth[test], pred[test]),
        "baselines": baselines(truth[test], pred[test]),
    }

    counts = table["label_events"].to_numpy()
    by_size = {}
    for name, mask in (("1-2 positive lines", counts <= 2), ("3 or more", counts >= 3)):
        chosen = truth & test & mask
        by_size[name] = {"windows": int(chosen.sum()),
                         "detected": int((chosen & pred).sum())}
    result["recall_by_size"] = by_size

    delays = []
    for first, last in runs:
        hits = np.flatnonzero(pred[first:last + 1])
        if len(hits):
            delays.append(int(hits[0]))
    result["incidents"] = {"positive_runs": len(runs), "detected": len(delays),
                           "median_delay_windows": float(np.median(delays)) if delays else None}

    early = early_stats(table, warnings, truth, cfg)
    median = early["median_lead_windows"]
    early["median_lead"] = None if median is None else grid.duration(int(median))
    early["horizon"] = grid.duration(early["horizon_windows"])
    result["early_warning"] = early
    return result
