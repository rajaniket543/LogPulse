"""Per-component health and risk over time (what the dashboard tiles and heatmap show).

Over the last L windows ending at t, for component c:
  error_share = errors / events
  pressure    = min(1, errors per window / (training p99 errors per window + 1))
  health      = round(100 * (1 - (error_share + pressure) / 2))        100 = no errors
  risk        = calibrated probability from the component model when one exists (BGL);
                otherwise a heuristic, not a probability (see `heuristic_risk`).
"""
from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd

LOOKBACK = 6


def health_table(components: pd.DataFrame, n: int, train_end: int,
                 names: list[str]) -> pd.DataFrame:
    order = np.arange(n)
    frames = []
    for name in names:
        mine = components[components["component"] == name].set_index("window")
        errors = mine["errors"].reindex(order, fill_value=0).astype(float)
        events = mine["events"].reindex(order, fill_value=0).astype(float)
        rolled_errors = errors.rolling(LOOKBACK, min_periods=1).sum()
        rolled_events = events.rolling(LOOKBACK, min_periods=1).sum()
        p99 = float(np.percentile(errors.iloc[:max(1, train_end)], 99))
        share = (rolled_errors / rolled_events.where(rolled_events > 0, 1)).clip(0, 1)
        pressure = (errors.rolling(LOOKBACK, min_periods=1).mean() / (p99 + 1)).clip(0, 1)
        frames.append(pd.DataFrame({
            "window": order, "component": name, "events": rolled_events.to_numpy(),
            "errors": rolled_errors.to_numpy(),
            "health": np.round(100 * (1 - (share + pressure) / 2)).to_numpy().astype(int)}))
    return pd.concat(frames, ignore_index=True)


def heuristic_risk(table: pd.DataFrame, slow_vm_share: Optional[np.ndarray] = None) -> np.ndarray:
    """1 - health/100; for nova-compute, at least the share of recent VMs flagged at risk."""
    risk = 1 - table["health"].to_numpy() / 100
    if slow_vm_share is not None:
        compute = (table["component"] == "nova-compute").to_numpy()
        risk[compute] = np.maximum(risk[compute], slow_vm_share[table["window"].to_numpy()[compute]])
    return np.round(risk, 3)
