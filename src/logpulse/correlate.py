"""Group related events into incident candidates and build their timelines.

Events are linked when they share an id (instance, request, job, node, midplane) within a time
gap, and groups that overlap are merged when their main templates co-occur far more often than
chance in TRAINING windows. Which warnings are routine is learned from training windows too.
Labels are used only to score the grouping, against grouping by time alone.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Optional

import numpy as np
import pandas as pd

from .artifacts import events_path, load_windows, save_json
from .evaluate_labeled import split_masks, test_period
from .evidence import fetch_raw_lines
from .io import epoch_seconds, iter_events

GAPS = {"instance_id": 300.0, "request_id": 120.0, "job_id": 600.0, "node": 600.0,
        "midplane": 60.0, "entity_id": 300.0}
TIME_GAP = 60.0          # the baseline, and merging by template lift
MAX_SPAN = 6 * 3600.0    # a candidate never grows longer than this
BACKGROUND_S = 600.0     # a request id that lives longer is a periodic task, not one request
ROUTINE_SHARE = 0.05     # a warning template seen in more training windows than this is routine
MIN_LIFT, MIN_PAIRS = 5.0, 5
TOP = 100                # candidates written with timelines
TIMELINE_ROWS = 40


class Groups:
    """Union-find that refuses merges which would make a group longer than MAX_SPAN."""

    def __init__(self, times: np.ndarray) -> None:
        self.parent = np.arange(len(times))
        self.first, self.last = times.copy(), times.copy()

    def find(self, i: int) -> int:
        parent = self.parent
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(self, a: int, b: int) -> bool:
        a, b = self.find(a), self.find(b)
        if a == b:
            return True
        first, last = min(self.first[a], self.first[b]), max(self.last[a], self.last[b])
        if last - first > MAX_SPAN:
            return False
        self.parent[b] = a
        self.first[a], self.last[a] = first, last
        return True

    def labels(self) -> np.ndarray:
        return np.array([self.find(i) for i in range(len(self.parent))])


def link_by_keys(frame: pd.DataFrame, groups: Groups, keys: list[str]) -> list[tuple[int, str, str]]:
    """Union events that share a key value within that key's gap. Frame is in time order."""
    links = []
    times = frame["time"].to_numpy()
    for key in keys:
        last: dict[str, int] = {}
        for i, value in enumerate(frame[key].to_numpy()):
            if not isinstance(value, str):
                continue
            j = last.get(value)
            if j is not None and times[i] - times[j] <= GAPS[key] and groups.union(j, i):
                links.append((i, key, value))
            last[value] = i
    return links


def time_only(times: np.ndarray, gap: float = TIME_GAP) -> np.ndarray:
    """The baseline: a new group after a quiet gap, or when the span limit is reached."""
    out = np.zeros(len(times), dtype=np.int64)
    group, start = 0, times[0] if len(times) else 0.0
    for i in range(1, len(times)):
        if times[i] - times[i - 1] > gap or times[i] - start > MAX_SPAN:
            group, start = group + 1, times[i]
        out[i] = group
    return out


def template_lift(pairs: pd.DataFrame, windows: int) -> dict[frozenset, float]:
    """Lift of two templates appearing in the same training window."""
    counts = pairs["template_id"].value_counts()
    sets: dict[int, list[int]] = defaultdict(list)
    for window, template in zip(pairs["window"], pairs["template_id"]):
        sets[window].append(template)
    together: Counter = Counter()
    for items in sets.values():
        items = sorted(items)[:40]
        together.update((a, b) for i, a in enumerate(items) for b in items[i + 1:])
    out = {}
    for (a, b), n in together.items():
        if n >= MIN_PAIRS:
            lift = n * windows / (counts[a] * counts[b])
            if lift >= MIN_LIFT:
                out[frozenset((a, b))] = float(lift)
    return out


def merge_by_lift(frame: pd.DataFrame, groups: Groups,
                  lift: dict[frozenset, float]) -> list[tuple[int, str, str]]:
    labels = groups.labels()
    info = pd.DataFrame({"g": labels, "t": frame["template_id"].to_numpy(),
                         "time": frame["time"].to_numpy(), "i": np.arange(len(frame))})
    main = info.groupby("g").agg(start=("time", "min"), end=("time", "max"), head=("i", "first"))
    counts = info.groupby(["g", "t"]).size()
    main["t"] = counts.sort_values(ascending=False, kind="stable").reset_index().drop_duplicates(
        "g").set_index("g")["t"]
    main = main.sort_values("start")
    links, recent = [], []
    for row in main.itertuples():
        recent = [r for r in recent if row.start - r.end <= TIME_GAP]
        for other in reversed(recent[-20:]):
            value = lift.get(frozenset((int(row.t), int(other.t))))
            if value and groups.union(int(other.head), int(row.head)):
                links.append((int(row.head), "template lift",
                              f"T{int(other.t)}+T{int(row.t)} (lift {value:.0f})"))
                break
        recent.append(row)
    return links


def grouping_scores(group: np.ndarray, labelled: np.ndarray, notable: np.ndarray) -> dict[str, Any]:
    """Only groups with a notable event count as incident candidates."""
    table = pd.DataFrame({"g": group, "label": labelled.astype(int), "notable": notable.astype(int)})
    agg = table.groupby("g").agg(size=("label", "size"), label=("label", "sum"),
                                 notable=("notable", "sum"))
    agg = agg[agg["notable"] > 0]
    hit = agg[agg["label"] > 0]
    total = int(labelled.sum())
    return {"candidates": int(len(agg)), "with_labelled_events": int(len(hit)),
            "precision": float(len(hit) / len(agg)) if len(agg) else None,
            "purity": float(hit["label"].sum() / hit["size"].sum()) if len(hit) else None,
            "labelled_coverage": float(hit["label"].sum() / total) if total else None,
            "median_size": float(agg["size"].median()) if len(agg) else None}


def _routine_templates(processed: Path, grid_times: tuple[float, float, int],
                       fit: np.ndarray) -> tuple[set[int], pd.DataFrame]:
    """Warning templates common in training windows, and (window, template) pairs of training."""
    t0, width, n = grid_times
    parts = []
    for chunk in iter_events(processed / "enriched.parquet", ["ts", "severity", "template_id"],
                             200_000):
        window = np.clip(((epoch_seconds(chunk["ts"]) - t0) // width).astype(np.int64), 0, n - 1)
        keep = fit[window] & (chunk["severity"].to_numpy() >= 2)
        parts.append(pd.DataFrame({"window": window[keep],
                                   "template_id": chunk["template_id"].to_numpy()[keep],
                                   "severity": chunk["severity"].to_numpy()[keep]})
                     .drop_duplicates())
    pairs = pd.concat(parts, ignore_index=True).drop_duplicates(["window", "template_id"])
    warnings = pairs[pairs["severity"] == 2]
    share = warnings["template_id"].value_counts() / max(1, int(fit.sum()))
    return set(share[share > ROUTINE_SHARE].index.astype(int)), pairs


def _load(processed: Path, with_ids: bool, routine: set[int],
          stalled: set[str]) -> pd.DataFrame:
    """The events to be grouped: every event with an id (OpenStack), else only notable ones."""
    labels = iter_events(events_path(processed), ["label"], 200_000)
    parts = []
    columns = ["source_file", "line_no", "ts", "service", "severity", "node", "midplane",
               "job_id", "request_id", "instance_id", "template_id", "entity_id"]
    for chunk, label in zip(iter_events(processed / "enriched.parquet", columns, 200_000), labels):
        severity = chunk["severity"].to_numpy()
        notable = (severity >= 3) | ((severity == 2)
                                     & ~chunk["template_id"].isin(routine).to_numpy())
        notable |= chunk["instance_id"].isin(stalled).to_numpy()
        keep = (chunk["instance_id"].notna() | chunk["request_id"].notna()).to_numpy() | notable \
            if with_ids else notable
        part = chunk[keep].copy()
        part["notable"] = notable[keep]
        part["label"] = (label["label"].to_numpy(dtype=float, na_value=0) == 1)[keep]
        parts.append(part)
    frame = pd.concat(parts, ignore_index=True)
    frame["time"] = epoch_seconds(frame["ts"])
    return frame[np.isfinite(frame["time"])].sort_values("time", kind="stable").reset_index(drop=True)


def correlate(processed: Path, summary: dict[str, Any], raw_root: Optional[Path]) -> dict[str, Any]:
    windows = load_windows(processed)
    width = summary["grid"]["width"]
    t0 = (pd.Timestamp(windows["start"].iloc[0]) - pd.Timestamp(0)).total_seconds()
    n = len(windows)
    labeled = summary["parse"]["label_kind"] != "none"
    fit, _ = split_masks(windows) if labeled else (np.ones(n, dtype=bool), None)
    held = test_period(windows) if labeled else np.zeros(n, dtype=bool)
    routine, train_pairs = _routine_templates(processed, (t0, width, n), fit)
    stalled: set[str] = set()
    if (processed / "vm_lifecycle.csv").is_file():
        vms = pd.read_csv(processed / "vm_lifecycle.csv")
        stalled = set(vms.loc[vms["flagged"], "instance"])
    with_ids = bool(stalled) or (processed / "vm_lifecycle.csv").is_file()
    frame = _load(processed, with_ids, routine, stalled)
    result: dict[str, Any] = {"candidates": [], "evaluation": {}, "settings": {
        "gaps_s": GAPS, "max_span_s": MAX_SPAN, "background_request_s": BACKGROUND_S, "routine_share": ROUTINE_SHARE,
        "min_lift": MIN_LIFT, "routine_warning_templates": len(routine)}}
    if frame.empty:
        save_json(processed / "correlations.json", result)
        return result

    background: set[str] = set()
    if with_ids:
        life = frame.groupby("request_id")["time"].agg(["min", "max"])
        background = set(life[life["max"] - life["min"] > BACKGROUND_S].index)
        frame.loc[frame["request_id"].isin(background), "request_id"] = None
    result["settings"]["background_request_ids"] = len(background)
    groups = Groups(frame["time"].to_numpy())
    keys = ["instance_id", "request_id"] if with_ids else ["job_id", "node", "midplane"]
    if not with_ids and frame["node"].isna().all():
        keys = ["entity_id", "job_id"]  # block, container or client address
    links = link_by_keys(frame, groups, keys)
    lift = template_lift(train_pairs[["window", "template_id"]], max(1, int(fit.sum())))
    if not with_ids:  # ids already identify a VM; lift would join unrelated VMs
        links += merge_by_lift(frame, groups, lift)
    group = groups.labels()
    frame["group"] = group
    window = np.clip(((frame["time"].to_numpy() - t0) // width).astype(np.int64), 0, n - 1)
    frame["held_out"] = held[window]

    if labeled and frame["label"].any():
        mask = frame["held_out"].to_numpy()
        base = time_only(frame["time"].to_numpy())
        result["evaluation"] = {
            "scope": "held-out events" if mask.any() else "all events",
            "events_grouped": int(mask.sum() or len(frame)),
            "labelled_events": int(frame.loc[mask, "label"].sum()),
            "logpulse": grouping_scores(group[mask], frame["label"].to_numpy()[mask],
                                        frame["notable"].to_numpy()[mask]),
            "time_only_baseline": grouping_scores(base[mask], frame["label"].to_numpy()[mask],
                                                  frame["notable"].to_numpy()[mask])}
    _describe(result, frame, links, processed, raw_root)
    save_json(processed / "correlations.json", result)
    return result


def _describe(result: dict, frame: pd.DataFrame, links: list, processed: Path,
              raw_root: Optional[Path]) -> None:
    agg = frame.groupby("group").agg(
        events=("time", "size"), notable=("notable", "sum"), first=("time", "min"),
        last=("time", "max"), services=("service", "nunique"), severity=("severity", "max"),
        held_out=("held_out", "all"))
    agg = agg[(agg["notable"] > 0) & (agg["events"] > 1)]
    linked: Counter = Counter()
    kinds: dict[int, Counter] = defaultdict(Counter)
    group = frame["group"].to_numpy()
    for i, key, value in links:
        linked[group[i]] += 1
        kinds[group[i]][(key, value)] += 1
    agg["id_share"] = [min(1.0, (linked[g] + 1) / n) for g, n in zip(agg.index, agg["events"])]
    agg["confidence"] = (0.4 * agg["id_share"] + 0.3 * np.minimum(1, (agg["services"] - 1) / 2)
                         + 0.3 * (agg["severity"] >= 3)).round(2)
    agg["score"] = agg["confidence"] * np.log1p(agg["notable"])
    chosen = agg.sort_values(["held_out", "score", "first"], ascending=[False, False, True]).head(TOP)
    texts = pd.read_csv(processed / "templates.csv", keep_default_na=False)
    texts = dict(zip(texts["template_id"], texts["template"]))
    members = frame[frame["group"].isin(chosen.index)]
    rows, wanted = [], defaultdict(set)
    for number, (g, info) in enumerate(chosen.iterrows(), 1):
        part = members[members["group"] == g]
        # the first and last events, plus the most severe in between, kept in time order
        keep = part.sort_values(["notable", "severity"], ascending=False).head(TIMELINE_ROWS - 2)
        keep = pd.concat([part.head(1), keep, part.tail(1)]).drop_duplicates(
            ["source_file", "line_no"]).sort_values("time", kind="stable")
        previous = None
        for order, r in enumerate(keep.itertuples(), 1):
            rows.append({"candidate": f"C{number}", "order": order, "time": r.ts,
                         "delta_s": 0.0 if previous is None else round(r.time - previous, 3),
                         "service": r.service, "severity": int(r.severity),
                         "template_id": int(r.template_id), "notable": bool(r.notable),
                         "template": texts.get(int(r.template_id), "")[:200],
                         "source_file": r.source_file, "line_no": int(r.line_no)})
            wanted[r.source_file].add(int(r.line_no))
            previous = r.time
        bad = part[part["notable"]]
        entry = {
            "id": f"C{number}", "first": str(pd.Timestamp(int(info["first"]), unit="s")),
            "last": str(pd.Timestamp(int(info["last"]), unit="s")),
            "duration_s": round(float(info["last"] - info["first"]), 1),
            "events": int(info["events"]), "notable_events": int(info["notable"]),
            "services": part["service"].value_counts().head(6).index.tolist(),
            "nodes": part["node"].dropna().value_counts().head(5).index.tolist(),
            "instances": part["instance_id"].dropna().value_counts().head(3).index.tolist(),
            "jobs": part["job_id"].dropna().value_counts().head(3).index.tolist(),
            "max_severity": int(info["severity"]), "confidence": float(info["confidence"]),
            "held_out": bool(info["held_out"]),
            "strongest_links": [{"type": k, "key": v, "events": c}
                                for (k, v), c in kinds[g].most_common(4)],
            "main_templates": [{"template_id": int(t), "template": texts.get(int(t), "")[:160],
                                "events": int(c)}
                               for t, c in bad["template_id"].value_counts().head(4).items()],
        }
        result["candidates"].append(entry)
    raw = fetch_raw_lines(raw_root, wanted) if raw_root else {}
    for row in rows:
        row["text"] = raw.get((row["source_file"], row["line_no"]), "")
    columns = ["candidate", "order", "time", "delta_s", "service", "severity", "template_id",
               "notable", "template", "source_file", "line_no", "text"]
    pd.DataFrame(rows, columns=columns).to_parquet(processed / "timelines.parquet", index=False)
    result["total_candidates"] = int(len(agg))
    result["confidence_note"] = ("heuristic: 0.4 x share linked by an id or template, 0.3 x spread "
                                 "over services, 0.3 if an error is present")
