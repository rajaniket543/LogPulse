"""Re-flag windows from precomputed scores, so thresholds can be explored without re-detecting.

`window_scores` keeps, per signal group and window, the largest supported robust z and whether
the EWMA chart fired (EWMA does not depend on z). `flags` then reproduces `anomaly.detect`
exactly for any z and k, at the min_events used to build the scores.
"""
from __future__ import annotations

from typing import Any, Optional

import numpy as np
import pandas as pd

from .anomaly import METRICS, _ewma_flags, baseline, build_episodes
from .config import Config
from .evaluate_labeled import predictions, scores, split_masks, window_truth


def window_scores(table: pd.DataFrame, cfg: Config,
                  fit_mask: Optional[np.ndarray] = None) -> tuple[pd.DataFrame, dict]:
    """(scores per window, baseline per metric); mirrors the per-metric part of `detect`."""
    n = len(table)
    base = baseline(table, fit_mask)
    active = table["volume"].to_numpy() > 0
    fitting = np.arange(n) if fit_mask is None else np.flatnonzero(fit_mask)
    warmup = fitting[:int(np.ceil(len(fitting) * cfg.warmup_fraction))]
    z_max: dict[str, np.ndarray] = {}
    ewma: dict[str, np.ndarray] = {}
    for name, (group, _, support) in METRICS.items():
        values = table[name].to_numpy(dtype=float)
        supported = table[support].to_numpy(dtype=float) >= cfg.min_events
        if name == "volume":
            supported = values - base[name][0] >= cfg.min_events
        if group == "novelty":
            supported[warmup] = False
        median, scale = base[name]
        z = np.where(np.isfinite(values), (values - median) / scale, 0.0)
        z = np.where(supported & active, z, -np.inf)
        z_max[group] = np.maximum(z_max.get(group, np.full(n, -np.inf)), z)
        flag = _ewma_flags(values, active, supported, base[name], cfg)
        ewma[group] = ewma.get(group, np.zeros(n, dtype=bool)) | flag
    out = pd.DataFrame({"window": np.arange(n)})
    for group in z_max:
        out[f"z_{group}"] = z_max[group]
        out[f"ewma_{group}"] = ewma[group]
    return out, base


def episodes(frame: pd.DataFrame, z: float, k: int, min_signals: int) -> list[dict[str, Any]]:
    groups = [c[2:] for c in frame.columns if c.startswith("z_")]
    signals = np.sum([(frame[f"z_{g}"].to_numpy() > z) | frame[f"ewma_{g}"].to_numpy()
                      for g in groups], axis=0).astype(int)
    return build_episodes(signals > 0, signals, Config(consecutive_k=k, min_signals=min_signals))


def evaluate(frame: pd.DataFrame, windows: pd.DataFrame, z: float, k: int, min_signals: int,
             part: str = "test") -> dict[str, Any]:
    """Scores at (z, k) on the held-out windows, or on the fit windows as tuning saw them."""
    cfg = Config()
    truth, scorable = window_truth(windows, cfg)
    fit, test = split_masks(windows)
    if part == "fit":
        cut = int(np.flatnonzero(fit)[-1]) + 1 if fit.any() else 0
        pred = predictions(cut, episodes(frame.iloc[:cut], z, k, min_signals))
        mask = (scorable & fit)[:cut]
        return scores(truth[:cut][mask], pred[mask])
    pred = predictions(len(windows), episodes(frame, z, k, min_signals))
    mask = scorable & test
    return scores(truth[mask], pred[mask])
