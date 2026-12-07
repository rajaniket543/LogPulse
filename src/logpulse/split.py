"""Which events may be used to learn baselines, templates and thresholds ("fit" data).

files: logs named normal*/abnormal* -> fit on the normal files except the last 20% of the
       latest one's EVENTS; test on the abnormal file plus that held-out normal slice.
       (A share of events, not of time: OpenStack's normal2 ends in hours with no VM activity.)
time:  labelled data -> fit on the first `train_fraction` of the timeline, test on the rest.
all:   unlabelled data -> descriptive analysis, everything is used.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Optional

import numpy as np
import pandas as pd

from .config import Config
from .io import epoch_seconds, iter_events


@dataclass(frozen=True)
class Split:
    kind: str = "all"
    cutoff: Optional[float] = None
    fit_files: tuple[str, ...] = ()
    partial_file: Optional[str] = None
    description: str = "all data (no held-out part)"

    def is_fit(self, source: pd.Series, seconds: np.ndarray) -> np.ndarray:
        if self.kind == "time":
            return seconds < self.cutoff
        if self.kind == "files":
            fit = source.isin(self.fit_files).to_numpy(dtype=bool)
            held = (source == self.partial_file).to_numpy(dtype=bool) & (seconds >= self.cutoff)
            return fit & ~held
        return np.ones(len(source), dtype=bool)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def file_ranges(events: Path, cfg: Config) -> dict[str, tuple[float, float]]:
    out: dict[str, tuple[float, float]] = {}
    for chunk in iter_events(events, ["source_file", "ts"], cfg.chunk_rows):
        seconds = pd.Series(epoch_seconds(chunk["ts"]))
        grouped = seconds.groupby(chunk["source_file"].to_numpy()).agg(["min", "max"]).dropna()
        for name, row in grouped.iterrows():
            lo, hi = out.get(name, (np.inf, -np.inf))
            out[name] = (min(lo, row["min"]), max(hi, row["max"]))
    return out


def event_quantile(events: Path, source_file: str, fraction: float, cfg: Config) -> float:
    """Time by which `fraction` of one file's events have happened."""
    values = [epoch_seconds(c["ts"])[(c["source_file"] == source_file).to_numpy()]
              for c in iter_events(events, ["source_file", "ts"], cfg.chunk_rows)]
    return float(np.nanquantile(np.concatenate(values), fraction))


def _stamp(seconds: float) -> str:
    return str(pd.Timestamp(int(seconds), unit="s"))


def make_split(ranges: dict[str, tuple[float, float]], labeled: bool, cfg: Config,
               events: Optional[Path] = None) -> Split:
    names = {n: Path(n).name.lower() for n in ranges}
    abnormal = [n for n, low in names.items() if "abnormal" in low]
    normal = [n for n, low in names.items() if "normal" in low and "abnormal" not in low]
    if labeled and abnormal and normal:
        latest = max(normal, key=lambda n: ranges[n][1])
        lo, hi = ranges[latest]
        cutoff = (event_quantile(events, latest, cfg.normal_fit_fraction, cfg) if events
                  else lo + cfg.normal_fit_fraction * (hi - lo))
        return Split("files", cutoff, tuple(sorted(normal)), latest,
                     f"fit on {', '.join(sorted(normal))} before {_stamp(cutoff)}; test on "
                     f"{', '.join(sorted(abnormal))} plus {latest} from {_stamp(cutoff)}")
    if labeled and ranges:
        lo = min(r[0] for r in ranges.values())
        hi = max(r[1] for r in ranges.values())
        cutoff = lo + cfg.train_fraction * (hi - lo)
        return Split("time", cutoff, description=(
            f"fit and tune before {_stamp(cutoff)} (first {cfg.train_fraction:.0%} of the "
            f"timeline), test from then on"))
    return Split()
