"""Add context to every event: service, environment, node, midplane, job, ids, version, severity.

Writes enriched.parquet (same rows and order as events.parquet, chunk by chunk) and
services.json, a dependency graph derived from ids that several services share.
Nothing here reads a label.
"""
from __future__ import annotations

from collections import Counter
from itertools import combinations
from pathlib import Path
from typing import Any

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from .aggregate import service_of
from .artifacts import events_path, save_json
from .io import iter_events

SEVERITY = {"DEBUG": 0, "UNKNOWN": 1, "INFO": 1, "WARN": 2, "ERROR": 3, "FATAL": 4}
INSTANCE_RE = r"\[instance: ([0-9a-f]{8}-[0-9a-f\-]{27})\]|/servers/([0-9a-f]{8}-[0-9a-f\-]{27})"
JOB_RE = r"(?i)\bjob[ =:#]{0,2}(\d{2,})\b"
VERSION_RE = r"(?i)\bversion[ :=]{1,2}v?(\d+(?:\.\d+)+)"
MIDPLANE_RE = r"^(R\d\d-M\d)"
COLUMNS = ["source_file", "line_no", "ts", "ts_source", "level", "component", "host_or_node",
           "message", "template_id", "request_id", "entity_id"]
SCHEMA = pa.schema([("source_file", pa.string()), ("line_no", pa.int64()),
                    ("ts", pa.timestamp("us")), ("service", pa.string()),
                    ("severity", pa.int8()), ("environment", pa.string()), ("node", pa.string()),
                    ("midplane", pa.string()), ("job_id", pa.string()),
                    ("request_id", pa.string()), ("instance_id", pa.string()),
                    ("version", pa.string()), ("template_id", pa.int32()),
                    ("entity_id", pa.string())])


def enrich_chunk(chunk: pd.DataFrame, dataset: str) -> pd.DataFrame:
    message = chunk["message"].fillna("")
    instance = message.str.extract(INSTANCE_RE)
    node = chunk["host_or_node"].where(~chunk["host_or_node"].isin(["-", "NULL", "UNKNOWN_LOCATION"]))
    out = pd.DataFrame({
        "source_file": chunk["source_file"], "line_no": chunk["line_no"], "ts": chunk["ts"],
        "service": chunk["component"].fillna("(none)").map(service_of),
        "severity": chunk["level"].map(SEVERITY).fillna(1).astype("int8"),
        "environment": dataset, "node": node,
        "midplane": node.str.extract(MIDPLANE_RE, expand=False),
        "job_id": message.str.extract(JOB_RE, expand=False),
        "request_id": chunk["request_id"],
        "instance_id": instance[0].fillna(instance[1]),
        "version": message.str.extract(VERSION_RE, expand=False),
        "template_id": chunk["template_id"].astype("Int32"),
        "entity_id": chunk["entity_id"],
    })
    return out


def _services_by_key(frame: pd.DataFrame, key: str) -> pd.DataFrame:
    part = frame[frame[key].notna()]
    return part.groupby([key, "service"], as_index=False)["ts"].min()


def dependency_edges(seen: pd.DataFrame, key: str, kind: str) -> list[dict[str, Any]]:
    """One edge per pair of services that share a key; direction = who appeared first."""
    if seen.empty:
        return []
    seen = seen.groupby([key, "service"], as_index=False)["ts"].min().sort_values([key, "ts"])
    multi = seen[seen.groupby(key)["service"].transform("size") > 1]
    pairs: Counter = Counter()
    for _, services in multi.groupby(key)["service"]:
        for a, b in combinations(list(services), 2):
            pairs[(a, b)] += 1
    merged: dict[frozenset, dict[str, Any]] = {}
    for (a, b), count in pairs.most_common():
        edge = merged.setdefault(frozenset((a, b)), {"source": a, "target": b, "kind": kind,
                                                     "shared": 0, "forward": 0})
        edge["shared"] += count
        edge["forward"] += count if edge["source"] == a else 0
    for edge in merged.values():
        edge["order_agreement"] = round(edge.pop("forward") / edge["shared"], 2)
    return list(merged.values())


def run(processed: Path, dataset: str, chunk_rows: int = 200_000) -> dict[str, Any]:
    target = processed / "enriched.parquet"
    writer = pq.ParquetWriter(target, SCHEMA)
    totals: Counter = Counter()
    services: Counter = Counter()
    errors: Counter = Counter()
    keyed: dict[str, list[pd.DataFrame]] = {"request_id": [], "instance_id": [], "job_id": [],
                                            "midplane_hour": []}
    for chunk in iter_events(events_path(processed), COLUMNS, chunk_rows):
        out = enrich_chunk(chunk, dataset)
        writer.write_table(pa.Table.from_pandas(out, schema=SCHEMA, preserve_index=False))
        totals["events"] += len(out)
        for column in ("node", "midplane", "job_id", "request_id", "instance_id", "version"):
            totals[column] += int(out[column].notna().sum())
        services.update(out["service"].value_counts().to_dict())
        errors.update(out.loc[out["severity"] >= 3, "service"].value_counts().to_dict())
        for key in ("request_id", "instance_id", "job_id"):
            keyed[key].append(_services_by_key(out, key))
        with_plane = out[out["midplane"].notna()]
        hour = with_plane["midplane"] + "@" + with_plane["ts"].dt.strftime("%Y%m%d%H")
        keyed["midplane_hour"].append(_services_by_key(with_plane.assign(midplane_hour=hour),
                                                       "midplane_hour"))
    writer.close()
    edges = []
    for key, kind in (("request_id", "same request"), ("instance_id", "same instance"),
                      ("job_id", "same job"), ("midplane_hour", "same midplane and hour")):
        frames = [f for f in keyed[key] if len(f)]
        if frames:
            edges += dependency_edges(pd.concat(frames, ignore_index=True), key, kind)
    coverage = {k: totals[k] for k in ("events", "node", "midplane", "job_id", "request_id",
                                       "instance_id", "version")}
    graph = {"services": [{"service": s, "events": n, "errors": errors[s]}
                          for s, n in services.most_common()],
             "edges": sorted(edges, key=lambda e: -e["shared"]), "coverage": coverage,
             "note": "derived from shared ids and co-presence in logs; not a deployment map"}
    save_json(processed / "services.json", graph)
    return graph


def severity_name(value: int) -> str:
    return {0: "debug", 1: "info", 2: "warning", 3: "error", 4: "fatal"}.get(int(value), "info")


__all__ = ["run", "enrich_chunk", "dependency_edges", "severity_name"]
