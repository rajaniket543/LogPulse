"""Log templates: drain3 when installed, otherwise masking of variable tokens."""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Optional

import numpy as np
import pandas as pd

from .config import Config
from .events import EVENT_TYPES, classify
from .io import EventWriter, epoch_seconds, iter_events
from .latency import LatencyBaseline, endpoints
from .split import Split

try:
    from drain3 import TemplateMiner
    from drain3.template_miner_config import TemplateMinerConfig
except ImportError:  # pragma: no cover - depends on environment
    TemplateMiner = None

KEY_EVENT_PATTERN = (r"(?i)(?:fail|exception|timeout|timed out|refused|denied|abort|kill|"
                     r"restart|unavailable|retry|panic|fatal|lost|corrupt)")
KEY_EVENT_RE = re.compile(KEY_EVENT_PATTERN)

MASKS = [(re.compile(p), r) for p, r in (
    (r"blk_-?\d+", "<*>"),
    (r"\b[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}\b", "<*>"),
    (r"\b(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?\b", "<*>"),
    (r"\b0x[0-9a-fA-F]+\b", "<*>"),
    (r"(?<![\w<])(?:/[\w.\-$]+){2,}/?", "<*>"),
    (r"\b(?=[0-9a-fA-F]*\d)(?=[0-9a-fA-F]*[a-fA-F])[0-9a-fA-F]{8,}\b", "<*>"),
    (r"(?<![A-Za-z])[-+]?\d+(?:\.\d+)?", "<*>"),
)]


def mask(message: str) -> str:
    text = message[:600]
    for pattern, repl in MASKS:
        text = pattern.sub(repl, text)
    return " ".join(text.split())


class MaskingMiner:
    name = "masking"

    def __init__(self) -> None:
        self.ids: dict[str, int] = {}

    def learn(self, masked: str) -> int:
        return self.ids.setdefault(masked, len(self.ids) + 1)

    apply = learn

    def texts(self) -> dict[int, str]:
        return {i: t for t, i in self.ids.items()}


class DrainMiner:
    name = "drain3"

    def __init__(self) -> None:
        config = TemplateMinerConfig()
        config.profiling_enabled = False
        config.drain_sim_th = 0.5
        config.drain_max_clusters = 20_000
        self.miner = TemplateMiner(config=config)
        self.seen: dict[int, str] = {}

    def learn(self, masked: str) -> int:
        result = self.miner.add_log_message(masked)
        cid = int(result["cluster_id"])
        self.seen[cid] = result["template_mined"]
        return cid

    def apply(self, masked: str) -> int:
        cluster = self.miner.match(masked)
        return int(cluster.cluster_id) if cluster is not None else self.learn(masked)

    def texts(self) -> dict[int, str]:
        return dict(self.seen)


def make_miner():
    return DrainMiner() if TemplateMiner is not None else MaskingMiner()


def run_templates(parsed: Path, out_events: Path, out_csv: Path, cfg: Config,
                  split: Optional[Split] = None) -> dict[str, Any]:
    """Learn templates and latency baselines from fit data only, then label every event."""
    split = split or Split()
    miner = make_miner()
    cache: dict[str, int] = {}
    trained = 0
    names, values = [], []
    columns = ["source_file", "ts", "message", "latency_ms"]
    for chunk in iter_events(parsed, columns, cfg.chunk_rows):
        fit = chunk[split.is_fit(chunk["source_file"], epoch_seconds(chunk["ts"]))]
        latency = fit["latency_ms"].to_numpy(dtype=float, na_value=np.nan)
        has = np.isfinite(latency)
        if has.any():
            names.append(endpoints(fit["message"][has]))
            values.append(latency[has])
        for message in fit["message"].fillna("").iloc[:max(0, cfg.template_train_lines - trained)]:
            masked = mask(message)
            if masked not in cache:
                tid = miner.learn(masked)
                if len(cache) < 200_000:
                    cache[masked] = tid
            trained += 1
    baseline = LatencyBaseline.learn(
        np.concatenate(names) if names else np.array([]),
        np.concatenate(values) if values else np.array([]), cfg.slow_request_ms)

    stats: dict[int, dict[str, Any]] = defaultdict(
        lambda: {"count": 0, "errors": 0, "first": np.inf, "last": -np.inf, "example": ""})
    known: set[int] = set()
    type_counts: Counter = Counter()
    writer = EventWriter(out_events)
    for chunk in iter_events(parsed, chunk_rows=cfg.chunk_rows):
        messages = chunk["message"].fillna("").tolist()
        ids = np.empty(len(messages), dtype=np.int64)
        for i, message in enumerate(messages):
            masked = mask(message)
            tid = cache.get(masked)
            if tid is None:
                tid = miner.apply(masked)
                if len(cache) < 200_000:
                    cache[masked] = tid
            ids[i] = tid
        chunk["template_id"] = ids
        latency = chunk["latency_ms"].to_numpy(dtype=float, na_value=np.nan)
        slow = np.zeros(len(chunk), dtype=bool)
        has = np.isfinite(latency)
        if has.any():
            slow[has] = baseline.slow(endpoints(chunk["message"][has]), latency[has])
        chunk["event_types"] = classify(chunk, slow)
        type_counts.update(t for row in chunk["event_types"] if row for t in row.split(","))
        writer.write(chunk)

        seconds = epoch_seconds(chunk["ts"])
        if split.kind == "files":
            known.update(ids[split.is_fit(chunk["source_file"], seconds)].tolist())
        work = pd.DataFrame({
            "tid": ids,
            "ts": seconds,
            "error": chunk["level"].isin(["ERROR", "FATAL"]).to_numpy(),
            "message": messages,
        })
        # pseudo-times must not mix with real ones in first/last seen
        pseudo = (chunk["ts_source"] == "line_order").to_numpy()
        if not pseudo.all():
            work.loc[pseudo, "ts"] = np.nan
        agg = work.groupby("tid").agg(count=("tid", "size"), errors=("error", "sum"),
                                      first=("ts", "min"), last=("ts", "max"),
                                      example=("message", "first"))
        for tid, row in agg.iterrows():
            entry = stats[int(tid)]
            entry["count"] += int(row["count"])
            entry["errors"] += int(row["errors"])
            entry["first"] = np.fmin(entry["first"], row["first"])
            entry["last"] = np.fmax(entry["last"], row["last"])
            entry["example"] = entry["example"] or row["example"][:300]
    writer.close()

    texts = miner.texts()
    rows = []
    for tid, entry in stats.items():
        template = texts.get(tid, "")
        rows.append({
            "template_id": tid,
            "template": template,
            "count": entry["count"],
            "first_seen": _iso(entry["first"]),
            "last_seen": _iso(entry["last"]),
            "error_share": round(entry["errors"] / entry["count"], 4),
            "key_event": bool(KEY_EVENT_RE.search(template) or KEY_EVENT_RE.search(entry["example"])),
            "example": entry["example"],
        })
    table = pd.DataFrame(rows, columns=["template_id", "template", "count", "first_seen",
                                        "last_seen", "error_share", "key_event", "example"])
    table = table.sort_values("count", ascending=False)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(out_csv, index=False)
    return {"engine": miner.name, "templates": len(table),
            "key_event_templates": int(table["key_event"].sum()),
            "train_lines": trained, "latency": baseline.to_dict(),
            "known_templates": sorted(known),
            "event_types": {name: type_counts[name] for name in EVENT_TYPES}}


def _iso(seconds: float) -> str:
    if not np.isfinite(seconds):
        return ""
    return pd.Timestamp(int(seconds * 1_000_000), unit="us").isoformat(sep=" ")
