"""Windowed, log-derived proxy signals (Loghub rarely ships CPU or memory metrics)."""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator, Optional

import numpy as np
import pandas as pd

from .config import Config
from .io import epoch_seconds, iter_events
from .latency import LatencyBaseline, endpoints
from .split import Split
from .templates import KEY_EVENT_PATTERN

NICE_SECONDS = [1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 10800, 14400,
                21600, 43200, 86400, 172800, 604800]
COLUMNS = ["source_file", "ts", "ts_source", "level", "component", "message", "template_id", "label",
           "latency_ms", "error_code", "event_types"]
# window column -> event type
TYPE_COLUMNS = {"restarts": "restart", "timeouts": "timeout", "retries": "retry",
                "connection_failures": "connection_failure", "slow_requests": "slow_request",
                "resource_pressure": "resource_pressure"}


@dataclass
class Grid:
    t0: float
    width: float
    n: int
    unit: str  # "seconds" or "lines"

    def index(self, seconds: np.ndarray) -> np.ndarray:
        return np.clip(((seconds - self.t0) // self.width).astype(np.int64), 0, self.n - 1)

    def start_label(self, i: int) -> str:
        value = self.t0 + i * self.width
        if self.unit == "lines":
            return f"line {int(value):,}"
        return pd.Timestamp(int(value * 1_000_000), unit="us").isoformat(sep=" ")

    def duration(self, windows: int) -> str:
        total = windows * self.width
        if self.unit == "lines":
            return f"{int(total):,} lines"
        for size, name in ((86400, "d"), (3600, "h"), (60, "min")):
            if total >= size:
                return f"{total / size:.1f} {name}"
        return f"{total:.0f} s"


def choose_window(span: float, cfg: Config, n_events: Optional[int] = None) -> float:
    """A round window size giving between min_windows and max_windows windows."""
    target = cfg.target_windows
    if n_events is not None:
        target = min(target, max(cfg.min_windows, n_events // cfg.events_per_window))
    fitting = [w for w in NICE_SECONDS if cfg.min_windows <= span / w <= cfg.max_windows]
    if fitting:
        return float(min(fitting, key=lambda w: abs(math.log(span / w / target))))
    if span / NICE_SECONDS[-1] > cfg.max_windows:
        return float(math.ceil(span / cfg.max_windows))
    return float(max([w for w in NICE_SECONDS if span / w >= cfg.min_windows], default=1))


def choose_line_window(n_events: int, cfg: Config) -> int:
    return max(10, math.ceil(n_events / cfg.target_windows))


def _usable(chunk: pd.DataFrame, line_order: bool) -> tuple[pd.DataFrame, np.ndarray]:
    seconds = epoch_seconds(chunk["ts"])
    keep = np.isfinite(seconds)
    if not line_order:
        keep &= (chunk["ts_source"] != "line_order").to_numpy()
    return chunk[keep], seconds[keep]


def make_grid(path: Path, line_order: bool, cfg: Config) -> Grid:
    lo, hi, count = np.inf, -np.inf, 0
    for chunk in iter_events(path, ["ts", "ts_source"], cfg.chunk_rows):
        _, seconds = _usable(chunk, line_order)
        if len(seconds):
            lo, hi, count = min(lo, seconds.min()), max(hi, seconds.max()), count + len(seconds)
    if not count:
        raise ValueError("no events to window")
    if line_order:
        width = choose_line_window(int(hi - lo + 1), cfg)
        t0 = lo
    else:
        width = cfg.window_seconds or choose_window(max(hi - lo, 1.0), cfg, count)
        t0 = math.floor(lo / width) * width
    return Grid(float(t0), float(width), int((hi - t0) // width) + 1,
                "lines" if line_order else "seconds")


def event_chunks(path: Path, cfg: Config,
                 extra: Optional[pd.DataFrame] = None) -> Iterator[pd.DataFrame]:
    yield from iter_events(path, COLUMNS, cfg.chunk_rows)
    if extra is not None and len(extra):
        yield extra[COLUMNS]


def compute_windows(path: Path, grid: Grid, cfg: Config, extra: Optional[pd.DataFrame] = None,
                    split: Optional[Split] = None, latency: Optional[LatencyBaseline] = None,
                    known: Optional[list[int]] = None) -> dict[str, Any]:
    """One pass over events -> window table, per-component table and summary counters."""
    n = grid.n
    sums = {k: np.zeros(n, dtype=np.int64) for k in
            ("volume", "errors", "fatals", "warns", "key_events", *TYPE_COLUMNS,
             "label_events", "labeled_events", "fit_events")}
    split, latency_baseline = split or Split(), latency or LatencyBaseline()
    pairs, latencies, components = [], [], []
    levels: Counter = Counter()
    component_totals: Counter = Counter()
    line_order = grid.unit == "lines"
    for chunk in event_chunks(path, cfg, extra):
        chunk, seconds = _usable(chunk, line_order)
        if chunk.empty:
            continue
        idx = grid.index(seconds)
        message = chunk["message"].fillna("")
        flags = {
            "volume": np.ones(len(chunk), dtype=bool),
            "errors": chunk["level"].isin(["ERROR", "FATAL"]).to_numpy(),
            "fatals": (chunk["level"] == "FATAL").to_numpy(),
            "warns": (chunk["level"] == "WARN").to_numpy(),
            "key_events": message.str.contains(KEY_EVENT_PATTERN, regex=True).to_numpy(dtype=bool),
            **{column: chunk["event_types"].fillna("").str.contains(name, regex=False)
               .to_numpy(dtype=bool) for column, name in TYPE_COLUMNS.items()},
            "label_events": (chunk["label"] == 1).fillna(False).to_numpy(dtype=bool),
            "labeled_events": chunk["label"].notna().to_numpy(),
            "fit_events": split.is_fit(chunk["source_file"], seconds),
        }
        for key, flag in flags.items():
            sums[key] += np.bincount(idx[flag], minlength=n)
        levels.update(chunk["level"].value_counts().to_dict())
        pairs.append(pd.DataFrame({"window": idx, "template_id": chunk["template_id"]
                                   .to_numpy(dtype="int64", na_value=0)}).drop_duplicates())
        values = chunk["latency_ms"].to_numpy(dtype=float, na_value=np.nan)
        has = np.isfinite(values)
        if has.any():
            ratio = latency_baseline.ratio(endpoints(message[has]), values[has])
            latencies.append(pd.DataFrame({"window": idx[has], "latency": values[has],
                                           "ratio": ratio}))
        comp = chunk["component"].fillna("(none)")
        component_totals.update(comp.value_counts().to_dict())
        components.append(pd.DataFrame({
            "window": idx, "component": comp.to_numpy(), "volume": 1,
            "errors": flags["errors"].astype(int), "key_events": flags["key_events"].astype(int),
        }).groupby(["window", "component"], as_index=False).sum())

    table = pd.DataFrame({"window": np.arange(n), **sums})
    table.insert(1, "start", [grid.start_label(i) for i in range(n)])
    volume = np.maximum(sums["volume"], 1)
    table["error_rate"] = sums["errors"] / volume
    table["warn_rate"] = sums["warns"] / volume
    table["key_rate"] = sums["key_events"] / volume

    pair = pd.concat(pairs).drop_duplicates() if pairs else pd.DataFrame(
        columns=["window", "template_id"])
    unique = np.bincount(pair["window"].to_numpy(dtype=np.int64), minlength=n)
    first = pair.groupby("template_id")["window"].min()
    if known:  # novelty relative to the vocabulary of the fit files
        first = first[~first.index.isin(known)]
    new = np.bincount(first.to_numpy(dtype=np.int64), minlength=n)
    table["unique_templates"] = unique
    table["new_templates"] = new
    table["new_template_rate"] = new / np.maximum(unique, 1)

    table["latency_n"] = 0
    for col in ("latency_p50", "latency_p95", "latency_max", "latency_ratio_p95"):
        table[col] = np.nan
    if latencies:
        joined = pd.concat(latencies)
        grouped = joined.groupby("window")["latency"]
        ratios = joined.groupby("window")["ratio"].quantile(0.95)
        table.loc[ratios.index, "latency_ratio_p95"] = ratios.to_numpy()
        for col, values in (("latency_n", grouped.size()), ("latency_p50", grouped.quantile(0.5)),
                            ("latency_p95", grouped.quantile(0.95)), ("latency_max", grouped.max())):
            table.loc[values.index, col] = values.to_numpy()

    by_component = pd.DataFrame(columns=["window", "component", "volume", "errors", "key_events"])
    table["top_error_component"] = None
    if components:
        by_component = (pd.concat(components)
                        .groupby(["window", "component"], as_index=False).sum())
        bad = by_component[by_component["errors"] > 0]
        if len(bad):
            top = bad.sort_values("errors").groupby("window").tail(1)
            table.loc[top["window"].to_numpy(), "top_error_component"] = top["component"].to_numpy()
        ranked = by_component.groupby("component")[["errors", "key_events", "volume"]].sum()
        keep = ranked.sort_values(["errors", "key_events", "volume"], ascending=False).head(25)
        by_component = by_component[by_component["component"].isin(keep.index)]
    return {"windows": table, "components": by_component, "levels": dict(levels),
            "component_totals": dict(component_totals.most_common(25)),
            "n_components": len(component_totals)}
