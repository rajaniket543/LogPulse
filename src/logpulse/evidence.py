"""Attach templates, components and raw log lines to anomalies and early warnings."""
from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .anomaly import METRICS
from .config import Config
from .io import iter_events, iter_lines
from .metrics import Grid, _usable
from .templates import KEY_EVENT_PATTERN

MAX_ITEMS = 200
MAX_LINES = 3


def _priority(frame: pd.DataFrame) -> np.ndarray:
    score = frame["level"].map({"FATAL": 5, "ERROR": 4, "WARN": 2}).fillna(0).to_numpy(float)
    key = frame["message"].fillna("").str.contains(KEY_EVENT_PATTERN, regex=True)
    slow = frame["event_types"].fillna("").str.contains("slow_request", regex=False)
    latency = pd.to_numeric(frame["latency_ms"], errors="coerce").fillna(0).to_numpy(float)
    return (score + 2.5 * key.to_numpy(dtype=bool) + 3.0 * slow.to_numpy(dtype=bool)
            + np.minimum(latency, 1e7) / 1e8)  # tie-break: slowest first


def collect(path: Path, grid: Grid, ranges: list[tuple[int, int]],
            cfg: Config) -> list[dict[str, Any]]:
    """One pass over events gathering evidence for each (first_window, last_window)."""
    items = [{"templates": Counter(), "components": Counter(), "bad_components": Counter(),
              "candidates": []} for _ in ranges]
    overall: Counter = Counter()
    columns = ["ts", "ts_source", "level", "component", "message", "template_id",
               "source_file", "line_no", "event_types", "latency_ms"]
    for chunk in iter_events(path, columns, cfg.chunk_rows):
        chunk, seconds = _usable(chunk, grid.unit == "lines")
        if chunk.empty:
            continue
        chunk = chunk.assign(window=grid.index(seconds))
        overall.update(chunk["template_id"].value_counts().to_dict())
        low, high = chunk["window"].min(), chunk["window"].max()
        for item, (first, last) in zip(items, ranges):
            if last < low or first > high:
                continue
            part = chunk[(chunk["window"] >= first) & (chunk["window"] <= last)]
            if part.empty:
                continue
            priority = _priority(part)
            item["templates"].update(part["template_id"].value_counts().to_dict())
            item["components"].update(part["component"].dropna().value_counts().to_dict())
            item["bad_components"].update(
                part["component"][priority >= 1].dropna().value_counts().to_dict())
            best = part.assign(priority=priority).sort_values(
                "priority", ascending=False, kind="stable").drop_duplicates("template_id")
            item["candidates"] += best.head(MAX_LINES)[
                ["priority", "source_file", "line_no", "template_id"]].to_dict("records")
            item["candidates"] = sorted(item["candidates"],
                                        key=lambda c: -c["priority"])[:3 * MAX_LINES]

    total = max(1, sum(overall.values()))
    for item in items:
        size = sum(item["templates"].values())
        excess = {t: c - size * overall[t] / total for t, c in item["templates"].items()}
        item["top_templates"] = [(int(t), int(item["templates"][t])) for t in
                                 sorted(excess, key=lambda t: -excess[t])[:5]]
        chosen, seen = [], set()
        for cand in item["candidates"]:
            if cand["template_id"] not in seen and len(chosen) < MAX_LINES:
                chosen.append(cand)
                seen.add(cand["template_id"])
        item["chosen"] = chosen
        counts = item["bad_components"] or item["components"]
        item["top_components"] = [c for c, _ in counts.most_common(5)]
    return items


def fetch_raw_lines(root: Path, wanted: dict[str, set[int]]) -> dict[tuple[str, int], str]:
    """Re-read only the cited line numbers from the source files."""
    found: dict[tuple[str, int], str] = {}
    for rel, numbers in wanted.items():
        path = root / rel
        if not path.is_file():
            continue
        last = max(numbers)
        for number, line in enumerate(iter_lines(path), 1):
            if number in numbers:
                found[(rel, number)] = line[:500]
            if number >= last:
                break
    return found


def attach(events: Path, raw_root: Path, grid: Grid, table: pd.DataFrame,
           detection: dict[str, Any], warnings: list[dict[str, Any]],
           templates: pd.DataFrame, cfg: Config) -> None:
    """Add an `evidence` block (with citable ids E1, E2, ...) to anomalies and warnings."""
    anomalies = [e for e in detection["episodes"] if e["kind"] == "anomaly"]
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    anomalies.sort(key=lambda e: (order[e["severity"]], -e["max_z"]))
    # a few one-window spikes get evidence too: they are not anomalies, but worth reading
    spikes = sorted((e for e in detection["episodes"] if e["kind"] == "transient_spike"),
                    key=lambda e: -e["max_z"])
    targets = anomalies[:MAX_ITEMS] + spikes[:10] + warnings[:MAX_ITEMS]
    ranges = [(t["start"], t["end"]) if "start" in t
              else (max(0, t["raised"] - cfg.trend_len + 1), t["raised"]) for t in targets]
    if not targets:
        return
    items = collect(events, grid, ranges, cfg)
    wanted: dict[str, set[int]] = {}
    for item in items:
        for cand in item["chosen"]:
            wanted.setdefault(cand["source_file"], set()).add(int(cand["line_no"]))
    raw = fetch_raw_lines(raw_root, wanted)
    text = dict(zip(templates["template_id"], templates["template"]))
    counter = 0
    for target, item, (first, last) in zip(targets, items, ranges):
        lines = []
        for cand in sorted(item["chosen"], key=lambda c: (c["source_file"], c["line_no"])):
            counter += 1
            key = (cand["source_file"], int(cand["line_no"]))
            lines.append({"id": f"E{counter}", "source_file": key[0], "line_no": key[1],
                          "text": raw.get(key, "(line not available)")})
        span = table.iloc[first:last + 1]
        metrics = {}
        for name in METRICS:
            observed = span[name].max()
            if pd.notna(observed) and (name != "latency_ratio_p95" or observed > 0):
                metrics[name] = {"baseline": round(float(detection["baseline"][name][0]), 3),
                                 "observed_max": round(float(observed), 3)}
        target["evidence"] = {
            "window": {"first_index": int(first), "last_index": int(last),
                       "start": grid.start_label(first), "end": grid.start_label(last + 1)},
            "metrics": metrics,
            "top_templates": [{"template_id": t, "template": text.get(t, "")[:200], "count": c}
                              for t, c in item["top_templates"]],
            "components": item["top_components"],
            "lines": lines,
        }
