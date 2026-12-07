"""OpenStack VM lifecycle timing.

Phases per instance, from its `[instance: <uuid>]` lines:
  build    "Attempting claim"      -> "... seconds to build instance"
  running  built                   -> "Terminating instance" (partly set by the client's timing)
  delete   "Terminating instance"  -> "... to deallocate network for instance"
  total    "Attempting claim"      -> network deallocated

The limit of each phase is a high percentile of the durations of NORMAL fit VMs only. A VM
is flagged when any phase exceeds its limit. Labels are never used to set limits.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Optional

import numpy as np
import pandas as pd

from .config import Config
from .io import epoch_seconds, iter_events
from .split import Split

INSTANCE_RE = re.compile(r"\[instance: ([0-9a-f]{8}-[0-9a-f\-]{27})\]")
MARKERS = {
    "start": "Attempting claim",
    "built": "seconds to build instance",
    "terminate": "Terminating instance",
    "gone": "to deallocate network for instance",
}
PHASES = {"build": ("start", "built"), "running": ("built", "terminate"),
          "delete": ("terminate", "gone"), "total": ("start", "gone")}
MAX_TIMELINE = 40
CAVEAT = ("Only 4 VMs are labelled, and the timing pattern was noticed by looking at them, so "
          "this is a promising signal, not an accuracy claim.")


@dataclass
class VM:
    instance: str
    source_file: str
    first: float
    last: float
    marks: dict[str, float] = field(default_factory=dict)
    lines: list[tuple[int, float, str]] = field(default_factory=list)  # (line_no, ts, message)

    def add(self, line_no: int, ts: float, message: str) -> None:
        self.first, self.last = min(self.first, ts), max(self.last, ts)
        for name, text in MARKERS.items():
            if text in message:
                self.marks.setdefault(name, ts)
        if len(self.lines) < MAX_TIMELINE:
            self.lines.append((line_no, ts, message))

    def durations(self) -> dict[str, float]:
        return {phase: self.marks[b] - self.marks[a] for phase, (a, b) in PHASES.items()
                if a in self.marks and b in self.marks and self.marks[b] >= self.marks[a]}


def collect(rows: Iterable[tuple[str, int, float, str]]) -> dict[str, VM]:
    """rows: (source_file, line_no, epoch_seconds, message)."""
    vms: dict[str, VM] = {}
    for source, line_no, ts, message in rows:
        match = INSTANCE_RE.search(message)
        if not match:
            continue
        key = match.group(1)
        if key not in vms:
            vms[key] = VM(key, source, ts, ts)
        vms[key].add(line_no, ts, message)
    return vms


def read_vms(events: Path, cfg: Config) -> dict[str, VM]:
    def rows():
        for chunk in iter_events(events, ["source_file", "line_no", "ts", "message"],
                                 cfg.chunk_rows):
            chunk = chunk[chunk["message"].str.contains("[instance: ", regex=False, na=False)]
            yield from zip(chunk["source_file"], chunk["line_no"], epoch_seconds(chunk["ts"]),
                           chunk["message"])
    return collect(rows())


def learn_limits(vms: Iterable[VM], percentile: float) -> dict[str, dict[str, float]]:
    values: dict[str, list[float]] = {phase: [] for phase in PHASES}
    for vm in vms:
        for phase, seconds in vm.durations().items():
            values[phase].append(seconds)
    return {phase: {"limit": float(np.percentile(v, percentile)), "median": float(np.median(v)),
                    "max": float(max(v)), "n": len(v)}
            for phase, v in values.items() if v}


def exceeded(vm: VM, limits: dict[str, dict[str, float]]) -> dict[str, tuple[float, float]]:
    """phase -> (observed seconds, limit) for every phase above its limit."""
    return {phase: (round(seconds, 2), round(limits[phase]["limit"], 2))
            for phase, seconds in vm.durations().items()
            if phase in limits and seconds > limits[phase]["limit"]}


def _stamp(seconds: float) -> str:
    return str(pd.Timestamp(int(seconds * 1000), unit="ms"))


def analyse(events: Path, split: Split, cfg: Config) -> Optional[dict[str, Any]]:
    """Learn limits on fit VMs and flag every VM. None when there are no usable instances."""
    vms = read_vms(events, cfg)
    if not vms:
        return None
    first = pd.Series([vm.first for vm in vms.values()])
    fit = split.is_fit(pd.Series([vm.source_file for vm in vms.values()]), first.to_numpy())
    fit_ids = {vm.instance for vm, flag in zip(vms.values(), fit) if flag}
    limits = learn_limits((vms[i] for i in fit_ids), cfg.lifecycle_percentile)
    if not limits:
        return None
    rows = []
    for vm in vms.values():
        over = exceeded(vm, limits)
        durations = vm.durations()
        rows.append({"instance": vm.instance, "source_file": vm.source_file,
                     "fit": vm.instance in fit_ids, "start": _stamp(vm.first),
                     "first": vm.first, "last": vm.last, "measured": bool(durations),
                     **{f"{p}_s": round(durations[p], 3) if p in durations else None
                        for p in PHASES},
                     "flagged": bool(over), "exceeded": over})
    return {"percentile": cfg.lifecycle_percentile, "limits": limits, "vms": rows,
            "timelines": {row["instance"]: vms[row["instance"]].lines
                          for row in rows if row["flagged"]}}


def timeline(lines: list[tuple[int, float, str]]) -> list[dict[str, Any]]:
    """Citable lifecycle events of one VM, with seconds since its first line."""
    if not lines:
        return []
    start = min(ts for _, ts, _ in lines)
    return [{"line_no": int(n), "time": _stamp(ts), "after_s": round(ts - start, 2),
             "message": INSTANCE_RE.sub("", message).strip()[:160]}
            for n, ts, message in sorted(lines, key=lambda r: (r[1], r[0]))]
