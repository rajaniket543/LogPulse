"""Latency baselines per endpoint (HTTP method + normalised URL), learned on fit data."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

import numpy as np
import pandas as pd

ENDPOINT_PATTERN = r'"(GET|POST|PUT|DELETE|PATCH|HEAD) ([^ "?]+)'
ID_PATTERN = (r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|[0-9a-f]{32}|"
              r"(?<=/)\d+(?=/|$)")
MIN_SAMPLES = 20


def endpoints(messages: pd.Series) -> np.ndarray:
    """e.g. "POST /v2/<id>/servers"; "" for lines that are not HTTP requests."""
    parts = messages.fillna("").astype(object).str.extract(ENDPOINT_PATTERN)
    path = parts[1].str.replace(ID_PATTERN, "<id>", regex=True)
    return (parts[0] + " " + path).fillna("").to_numpy(dtype=object)


@dataclass
class LatencyBaseline:
    overall: Optional[tuple[float, float]] = None  # (median, p95)
    by_endpoint: dict[str, tuple[float, float, int]] = field(default_factory=dict)
    threshold_ms: Optional[float] = None  # explicit override for slow requests

    @classmethod
    def learn(cls, names: np.ndarray, values: np.ndarray,
              threshold_ms: Optional[float] = None) -> "LatencyBaseline":
        if not len(values):
            return cls(threshold_ms=threshold_ms)
        frame = pd.DataFrame({"name": names, "value": values})
        table = {}
        for name, group in frame.groupby("name")["value"]:
            if len(group) >= MIN_SAMPLES:
                table[name] = (float(group.median()), float(group.quantile(0.95)), len(group))
        overall = (float(np.median(values)), float(np.percentile(values, 95)))
        return cls(overall, table, threshold_ms)

    def _lookup(self, names: np.ndarray, position: int) -> np.ndarray:
        default = self.overall[position]
        mapping = {k: v[position] for k, v in self.by_endpoint.items()}
        return pd.Series(names).map(mapping).fillna(default).to_numpy(dtype=float)

    def ratio(self, names: np.ndarray, values: np.ndarray) -> np.ndarray:
        """Latency divided by the p95 of the same endpoint.

        Not the median: cached and uncached replies make some endpoints bimodal (about
        1 ms vs 245 ms in OpenStack), where a median ratio explodes on normal requests.
        """
        if self.overall is None:
            return np.full(len(values), np.nan)
        return values / np.maximum(self._lookup(names, 1), 1e-9)

    def slow(self, names: np.ndarray, values: np.ndarray) -> np.ndarray:
        """Above the endpoint's own p95 (or the configured threshold)."""
        if self.threshold_ms is not None:
            return values > self.threshold_ms
        if self.overall is None:
            return np.zeros(len(values), dtype=bool)
        return values > self._lookup(names, 1)

    def to_dict(self) -> dict[str, Any]:
        return {"overall": self.overall, "by_endpoint": self.by_endpoint,
                "threshold_ms": self.threshold_ms}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "LatencyBaseline":
        return cls(tuple(data["overall"]) if data.get("overall") else None,
                   {k: tuple(v) for k, v in data.get("by_endpoint", {}).items()},
                   data.get("threshold_ms"))
