"""Clearly marked synthetic failure injection for datasets without labels."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

import numpy as np
import pandas as pd

from .anomaly import detect, early_warnings
from .evaluate_labeled import predictions
from .config import Config
from .events import classify
from .io import iter_events
from .metrics import COLUMNS, Grid, compute_windows
from .templates import KEY_EVENT_PATTERN

SYNTHETIC = "synthetic"


def donor_pool(events: Path, cfg: Config, limit: int = 200) -> pd.DataFrame:
    """Real error-like events to copy, so injected lines add no artificial new templates."""
    errors, keys, latency, any_rows = [], [], [], []
    for chunk in iter_events(events, COLUMNS, cfg.chunk_rows):
        message = chunk["message"].fillna("")
        errors.append(chunk[chunk["level"].isin(["ERROR", "FATAL"])].head(limit))
        keys.append(chunk[message.str.contains(KEY_EVENT_PATTERN, regex=True)].head(limit))
        latency.append(chunk[chunk["latency_ms"].notna()].head(limit))
        any_rows.append(chunk.head(20))
        if sum(map(len, errors)) >= limit:
            break
    pools = [pd.concat(p) if p else pd.DataFrame(columns=COLUMNS)
             for p in (errors, keys, latency, any_rows)]
    bad = pools[0] if len(pools[0]) else pools[1]
    if not len(bad):
        bad = pools[3].assign(level="ERROR", message="synthetic injected failure")
    return pd.concat([bad.head(limit).assign(role="bad"),
                      pools[2].head(limit).assign(role="latency")])


def _quiet_start(busy: np.ndarray, target: int, length: int, low: int) -> Optional[int]:
    """Closest start to `target` whose range (plus margin) has no existing detections."""
    n = len(busy)
    options = [s for s in range(low, n - length - 1)
               if not busy[max(0, s - 3):s + length + 3].any()]
    return min(options, key=lambda s: abs(s - target)) if options else None


def build_injection(pool: pd.DataFrame, grid: Grid, counts: dict[int, int],
                    latency_base: Optional[float], ramp: tuple[int, int],
                    slow_ms: Optional[float] = None) -> pd.DataFrame:
    """Rows to add: `counts` error events per window, plus a rising latency over the ramp."""
    bad = pool[pool["role"] == "bad"]
    slow = pool[pool["role"] == "latency"]
    frames = []
    for window, count in counts.items():
        if count <= 0:
            continue
        rows = bad.iloc[np.arange(count) % len(bad)].copy()
        rows["level"] = "ERROR"
        rows["latency_ms"] = np.nan
        seconds = grid.t0 + (window + (np.arange(count) + 0.5) / count) * grid.width
        rows["ts"] = pd.to_datetime((seconds * 1_000_000).astype(np.int64), unit="us")
        frames.append(rows)
        if latency_base and len(slow) and ramp[0] <= window < ramp[1]:
            factor = 1 + 4 * (window - ramp[0] + 1) / (ramp[1] - ramp[0])
            extra = slow.iloc[np.arange(max(3, count)) % len(slow)].copy()
            extra["latency_ms"] = latency_base * factor
            seconds = grid.t0 + (window + 0.5) * grid.width
            extra["ts"] = pd.Timestamp(int(seconds * 1_000_000), unit="us")
            frames.append(extra)
    if not frames:
        return pd.DataFrame(columns=COLUMNS)
    out = pd.concat(frames, ignore_index=True)
    out["label"] = pd.array([pd.NA] * len(out), dtype="Int8")
    out["ts_source"] = "line_order" if grid.unit == "lines" else "parsed"
    out["event_types"] = classify(out, slow_ms)
    return out[COLUMNS]


def evaluate_synthetic(events: Path, table: pd.DataFrame, grid: Grid, cfg: Config,
                       slow_ms: Optional[float] = None) -> dict[str, Any]:
    """Inject a known burst and ramp into a copy of the data and see what is detected."""
    n, k, ramp_len = len(table), cfg.consecutive_k, cfg.inject_ramp_windows
    result: dict[str, Any] = {"mode": SYNTHETIC}
    control = detect(table, cfg)
    busy = predictions(n, control["episodes"])
    low = max(cfg.trend_len, int(n * 0.1))
    burst_at = _quiet_start(busy, int(n * 0.5), k, low)
    blocked = busy.copy()
    if burst_at is not None:
        blocked[burst_at:burst_at + k + cfg.trend_len] = True
    ramp_at = _quiet_start(blocked, int(n * 0.75), ramp_len, low)
    if burst_at is None or ramp_at is None:
        result["skipped"] = f"only {n} windows, no quiet region large enough for injection"
        return result

    active = table.loc[table["volume"] > 0, "volume"]
    peak = int(max(cfg.inject_burst_min, cfg.inject_burst_factor * active.median()))
    counts = {burst_at + i: peak for i in range(k)}
    counts.update({ramp_at + i: round(peak * (i + 1) / ramp_len) for i in range(ramp_len)})
    latency = table["latency_p95"].median()
    slow_ms = float(latency) if pd.notna(latency) and slow_ms is None else slow_ms
    extra = build_injection(donor_pool(events, cfg), grid, counts,
                            float(latency) if pd.notna(latency) else None,
                            (ramp_at, ramp_at + ramp_len), slow_ms)
    injected = compute_windows(events, grid, cfg, extra)["windows"]
    # data copy: baselines come from the injected series, as they would in production
    detection = detect(injected, cfg)
    warnings = early_warnings(injected, detection, cfg)
    anomalies = [e for e in detection["episodes"] if e["kind"] == "anomaly"]

    def first_hit(first: int, last: int) -> Optional[int]:
        hits = [max(e["start"], first) for e in anomalies
                if e["start"] <= last and e["end"] >= first]
        return min(hits) if hits else None

    hit = first_hit(burst_at, burst_at + k - 1)
    result["burst"] = {
        "label": SYNTHETIC, "start": grid.start_label(burst_at), "windows": k,
        "errors_added_per_window": peak, "detected": hit is not None,
        "delay_windows": None if hit is None else hit - burst_at,
    }
    peak_window = ramp_at + ramp_len - 1
    ramp_hit = first_hit(ramp_at, peak_window)
    early = [w["raised"] for w in warnings if ramp_at <= w["raised"] < peak_window]
    result["ramp"] = {
        "label": SYNTHETIC, "start": grid.start_label(ramp_at), "windows": ramp_len,
        "peak_errors_added": peak, "detected_as_anomaly": ramp_hit is not None,
        "windows_before_peak_detected": None if ramp_hit is None else peak_window - ramp_hit,
        "early_warning": bool(early),
        "early_warning_lead_windows": peak_window - min(early) if early else None,
        "early_warning_lead": grid.duration(peak_window - min(early)) if early else None,
    }
    result["control_anomalies"] = int(sum(e["kind"] == "anomaly" for e in control["episodes"]))
    result["injected_events"] = len(extra)
    return result
