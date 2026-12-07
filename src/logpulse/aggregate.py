"""One pass over events -> per (window, component), node and template aggregates.

Shared by root cause ranking, prediction and explanations. `alerts` counts labelled lines and
is kept in its own column so it can be used for evaluation only.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .events import EVENT_TYPES
from .io import epoch_seconds, iter_events
from .metrics import Grid

COLUMNS = ["source_file", "line_no", "ts", "ts_source", "level", "component", "host_or_node",
           "template_id", "label", "event_types", "message"]

SERVICES = {"nova.scheduler": "nova-scheduler", "nova.compute": "nova-compute",
            "nova.virt": "nova-compute", "oslo_service": "nova-compute",
            "nova.api": "nova-api", "nova.osapi_compute": "nova-api",
            "nova.metadata": "nova-api", "keystonemiddleware": "nova-api"}


def service_of(component: str) -> str:
    """OpenStack module -> service; other components stand for themselves."""
    for prefix, service in SERVICES.items():
        if component.startswith(prefix):
            return service
    return component


def aggregate(events: Path, grid: Grid, chunk_rows: int = 200_000) -> dict[str, pd.DataFrame]:
    comps, nodes, templates = [], [], []
    for chunk in iter_events(events, COLUMNS, chunk_rows):
        seconds = epoch_seconds(chunk["ts"])
        keep = np.isfinite(seconds)
        if grid.unit != "lines":
            keep &= (chunk["ts_source"] != "line_order").to_numpy()
        chunk, seconds = chunk[keep], seconds[keep]
        if chunk.empty:
            continue
        types = chunk["event_types"].fillna("")
        bad = (chunk["level"].isin(["ERROR", "FATAL"]) | types.str.contains("error", regex=False))
        frame = pd.DataFrame({
            "window": grid.index(seconds),
            "component": chunk["component"].fillna("(none)").map(service_of).to_numpy(),
            "node": chunk["host_or_node"].fillna("").to_numpy(),
            "template_id": chunk["template_id"].to_numpy(dtype="int64", na_value=0),
            "ts": seconds,
            "bad_ts": np.where(bad, seconds, np.nan),
            "events": 1,
            "errors": bad.to_numpy(dtype=int),
            "alerts": (chunk["label"] == 1).fillna(False).to_numpy(dtype=int),
            "source_file": chunk["source_file"].to_numpy(),
            "line_no": chunk["line_no"].to_numpy(),
        })
        for name in EVENT_TYPES[1:]:
            frame[name] = types.str.contains(name, regex=False).to_numpy(dtype=int)
        sums = {c: "sum" for c in ["events", "errors", "alerts", *EVENT_TYPES[1:]]}
        comps.append(frame.groupby(["window", "component"], as_index=False)
                     .agg({**sums, "bad_ts": "min", "ts": "min"}))
        nodes.append(frame[(frame.errors > 0) & (frame.node != "")]
                     .groupby(["window", "component", "node"], as_index=False)
                     .agg({"errors": "sum"}))
        ordered = frame.sort_values(["errors", "ts"], ascending=[False, True])
        first = ordered.groupby(["window", "component", "template_id"], as_index=False).first()
        counts = frame.groupby(["window", "component", "template_id"], as_index=False).agg(
            {"events": "sum", "errors": "sum"})
        templates.append(counts.merge(
            first[["window", "component", "template_id", "source_file", "line_no", "ts"]],
            on=["window", "component", "template_id"]))

    def combine(parts, keys, how):
        if not parts:
            return pd.DataFrame(columns=keys + list(how))
        return pd.concat(parts, ignore_index=True).groupby(keys, as_index=False).agg(how)

    sums = {c: "sum" for c in ["events", "errors", "alerts", *EVENT_TYPES[1:]]}
    return {
        "components": combine(comps, ["window", "component"], {**sums, "bad_ts": "min", "ts": "min"}),
        "nodes": combine(nodes, ["window", "component", "node"], {"errors": "sum"}),
        "templates": combine(templates, ["window", "component", "template_id"],
                             {"events": "sum", "errors": "sum", "source_file": "first",
                              "line_no": "first", "ts": "first"}),
    }


def save(parts: dict[str, pd.DataFrame], processed: Path) -> None:
    for name, frame in parts.items():
        frame.to_parquet(processed / f"agg_{name}.parquet", index=False)


def load(processed: Path) -> dict[str, pd.DataFrame]:
    return {name: pd.read_parquet(processed / f"agg_{name}.parquet")
            for name in ("components", "nodes", "templates")}
