"""Evidence graph and root-cause ranking. Only data at or before the anomaly time is used.

Component score = 0.4 * share of errors in the lookback
                + 0.3 * earliness of its first error
                + 0.3 * lift over its usual error level (log scaled, capped)
"""
from __future__ import annotations

import math
import re
from typing import Any, Optional

import numpy as np
import pandas as pd

from .lifecycle import VM

LOOKBACK = 4  # windows, ending with the anomaly's first window
REQUEST_RE = re.compile(r"req-[0-9a-f\-]{36}")
STEPS = [  # (name, from marker, to marker, service that does the work)
    ("claim to image", "Attempting claim", "Creating image", "nova-compute"),
    ("image to hypervisor start", "Creating image", "VM Started", "nova-compute"),
    ("start to resume (network plug)", "VM Started", "VM Resumed", "neutron (inferred)"),
    ("resume to built", "VM Resumed", "seconds to build instance", "nova-compute"),
    ("terminate to destroyed", "Terminating instance", "destroyed successfully", "nova-compute"),
    ("destroyed to network freed", "destroyed successfully", "to deallocate network",
     "neutron (inferred)"),
]


def usual_levels(components: pd.DataFrame, fit: np.ndarray) -> dict[str, float]:
    """Mean errors per fit window for each component."""
    train = components[fit[components["window"].to_numpy()]]
    return (train.groupby("component")["errors"].sum() / max(1, int(fit.sum()))).to_dict()


def rank(components: pd.DataFrame, anchor: int, usual: dict[str, float],
         lookback: int = LOOKBACK) -> list[dict[str, Any]]:
    """Rank components using windows [anchor - lookback + 1, anchor] only."""
    first = max(0, anchor - lookback + 1)
    seen = components[(components["window"] >= first) & (components["window"] <= anchor)]
    if seen.empty:
        return []
    # a volume-only incident has no errors: fall back to event counts
    metric = "errors" if seen["errors"].sum() else "events"
    grouped = seen.groupby("component").agg(
        {metric: "sum", "bad_ts": "min", "ts": "min"}).reset_index()
    grouped = grouped[grouped[metric] > 0]
    start, end = seen["ts"].min(), seen["ts"].max()
    span = max(end - start, 1.0)
    total = grouped[metric].sum()
    rows = []
    for r in grouped.itertuples():
        count = getattr(r, metric)
        onset = r.bad_ts if metric == "errors" and np.isfinite(r.bad_ts) else r.ts
        share = count / total
        early = 1 - (onset - start) / span
        expected = usual.get(r.component, 0.0) * (anchor - first + 1)
        lift = count / (expected + 1)
        parts = {"error_share": 0.4 * share, "earliness": 0.3 * early,
                 "lift": 0.3 * min(1.0, math.log1p(lift) / math.log(50))}
        score = sum(parts.values())
        rows.append({
            "component": r.component, "score": round(float(score), 3), "count": int(count),
            "metric": metric, "first_seen": float(onset),
            "parts": {k: round(float(v), 3) for k, v in parts.items()},
            "why": f"{share:.0%} of {metric} in the lookback, first seen "
                   f"{onset - start:.0f} s after it began, {lift:.1f}x its usual level"})
    return sorted(rows, key=lambda x: (-x["score"], x["component"]))


class Graph:
    def __init__(self) -> None:
        self.nodes: dict[str, dict[str, Any]] = {}
        self.edges: list[dict[str, Any]] = []

    def node(self, key: str, label: str, kind: str, evidence: Optional[list] = None) -> str:
        entry = self.nodes.setdefault(key, {"id": key, "label": label, "type": kind,
                                            "evidence": []})
        entry["evidence"] += [e for e in (evidence or []) if e not in entry["evidence"]]
        return key

    def edge(self, source: str, target: str, relation: str, confidence: float,
             evidence: Optional[list] = None) -> None:
        self.edges.append({"source": source, "target": target, "relation": relation,
                           "confidence": round(float(confidence), 2), "evidence": evidence or []})

    def to_dict(self) -> dict[str, Any]:
        return {"nodes": list(self.nodes.values()), "edges": self.edges}


def incident_graph(parts: dict[str, pd.DataFrame], anchor: int, ranking: list[dict[str, Any]],
                   texts: dict[int, str], lines: dict[tuple[str, int], str],
                   title: str) -> dict[str, Any]:
    """Components, their main templates and nodes for one incident."""
    graph = Graph()
    window_range = range(max(0, anchor - LOOKBACK + 1), anchor + 1)
    graph.node("incident", title, "anomaly")
    top = ranking[:4]
    templates = parts["templates"]
    templates = templates[templates["window"].isin(window_range)]
    for item in top:
        name = item["component"]
        key = graph.node(f"c:{name}", name, "component")
        graph.edge(key, "incident", "co-occurs", item["score"])
        mine = templates[templates["component"] == name]
        mine = (mine.groupby("template_id").agg(
            {"errors": "sum", "events": "sum", "source_file": "first", "line_no": "first",
             "ts": "min"}).sort_values(["errors", "events"], ascending=False).head(3))
        for tid, row in mine.iterrows():
            where = (row["source_file"], int(row["line_no"]))
            evidence = [{"ref": f"{where[0]}:{where[1]}", "text": lines.get(where, "")}]
            event = graph.node(f"t:{name}:{tid}", texts.get(int(tid), f"T{tid}")[:60], "event",
                               evidence)
            graph.node(key, name, "component", evidence)
            graph.edge(event, key, "same-entity", row["events"] / max(1, mine["events"].sum()),
                       [evidence[0]["ref"]])
        nodes = parts["nodes"]
        nodes = nodes[(nodes["window"].isin(window_range)) & (nodes["component"] == name)]
        for node, count in nodes.groupby("node")["errors"].sum().nlargest(3).items():
            entity = graph.node(f"n:{node}", node, "entity")
            graph.edge(entity, key, "same-entity", count / max(1, item["count"]))
    ordered = sorted(top, key=lambda x: x["first_seen"])
    for a, b in zip(ordered, ordered[1:]):
        gap = b["first_seen"] - a["first_seen"]
        graph.edge(f"c:{a['component']}", f"c:{b['component']}", "precedes",
                   1 / (1 + gap / 3600))
    return graph.to_dict()


def vm_steps(vm: VM) -> dict[str, dict[str, Any]]:
    """Duration of each lifecycle step of one VM, with the lines that bound it."""
    marks: dict[str, tuple[int, float, str]] = {}
    for line_no, ts, message in sorted(vm.lines, key=lambda r: r[1]):
        for _, a, b, _service in STEPS:
            for marker in (a, b):
                if marker in message:
                    marks.setdefault(marker, (line_no, ts, message))
    out = {}
    for name, a, b, service in STEPS:
        if a in marks and b in marks and marks[b][1] >= marks[a][1]:
            out[name] = {"seconds": marks[b][1] - marks[a][1], "service": service,
                         "from_line": int(marks[a][0]), "to_line": int(marks[b][0])}
    return out


def step_baselines(vms: list[VM], percentile: float) -> dict[str, dict[str, float]]:
    values: dict[str, list[float]] = {}
    for vm in vms:
        for name, step in vm_steps(vm).items():
            values.setdefault(name, []).append(step["seconds"])
    return {name: {"median": float(np.median(v)), "limit": float(np.percentile(v, percentile)),
                   "n": len(v)} for name, v in values.items()}


def rank_vm(vm: VM, baselines: dict[str, dict[str, float]]) -> list[dict[str, Any]]:
    """Lifecycle steps ordered by time lost against the normal median."""
    rows = []
    for name, step in vm_steps(vm).items():
        base = baselines.get(name)
        if not base:
            continue
        excess = step["seconds"] - base["median"]
        rows.append({"step": name, "component": step["service"],
                     "seconds": round(step["seconds"], 2), "median": round(base["median"], 2),
                     "limit": round(base["limit"], 2), "excess": round(excess, 2),
                     "over_limit": step["seconds"] > base["limit"],
                     "from_line": step["from_line"], "to_line": step["to_line"],
                     "why": f"{name} took {step['seconds']:.1f} s against a normal median of "
                            f"{base['median']:.1f} s (limit {base['limit']:.1f} s)"})
    return sorted(rows, key=lambda r: -r["excess"])


def vm_graph(vm: VM, ranking: list[dict[str, Any]], lines: dict[tuple[str, int], str]) -> dict:
    """VM, its requests, services and ordered lifecycle events."""
    graph = Graph()
    root = graph.node("vm", f"VM {vm.instance[:8]}", "entity")
    previous = None
    markers = [a for _, a, _, _ in STEPS] + [STEPS[-1][2], "seconds to build instance"]
    done: set[str] = set()
    for line_no, ts, message in sorted(vm.lines, key=lambda r: r[1]):
        marker = next((m for m in markers if m in message and m not in done), None)
        if marker is None:
            continue
        done.add(marker)
        raw = lines.get((vm.source_file, int(line_no)), message)
        evidence = [{"ref": f"{vm.source_file}:{int(line_no)}", "text": raw}]
        key = graph.node(f"e:{marker}", marker, "event", evidence)
        graph.edge(key, root, "same-entity", 1.0, [evidence[0]["ref"]])
        request = REQUEST_RE.search(raw)
        if request:
            req = graph.node(f"r:{request.group(0)}", request.group(0)[:12], "request", evidence)
            graph.edge(key, req, "same-request", 1.0, [evidence[0]["ref"]])
        if previous:
            graph.edge(previous[0], key, "precedes", 1.0, [previous[1], evidence[0]["ref"]])
        previous = (key, evidence[0]["ref"])
    for step in ranking[:3]:
        service = graph.node(f"c:{step['component']}", step["component"], "component")
        marker = next((b for name, _, b, _ in STEPS if name == step["step"]), None)
        if marker and f"e:{marker}" in graph.nodes:
            graph.node(service, step["component"], "component", graph.nodes[f"e:{marker}"]["evidence"])
            weight = max(0.0, step["excess"]) / max(1e-9, sum(max(0.0, r["excess"]) for r in ranking))
            graph.edge(service, f"e:{marker}", "co-occurs", weight)
    return graph.to_dict()
