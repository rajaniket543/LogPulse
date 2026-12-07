"""Small derived artifacts the story pages need. Reads processed data only; changes no result."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from . import advisor, evidence_graph, lifecycle, reflag
from .aggregate import service_of
from .artifacts import events_path, load_json, load_windows, save_json, summary_of
from .config import Config
from .enrich import SEVERITY
from .evaluate_labeled import Z_GRID, split_masks
from .io import epoch_seconds, iter_events
from .latency import endpoints
from .split import Split

ENDPOINTS = 8
QUESTIONS = ["What is wrong with my logs?", "Why is CPU high?", "What should I do?",
             "Which service is riskiest right now?", "What happened before the failure?",
             "Show evidence for the top risk"]


def detector(summary: dict[str, Any], processed: Path) -> None:
    windows = load_windows(processed)
    evaluation = summary["evaluation"]
    params = evaluation.get("params") or {}
    cfg = Config(**params)
    fit = split_masks(windows)[0] if evaluation.get("mode") == "labeled" else None
    frame, base = reflag.window_scores(windows, cfg, fit)
    frame.to_parquet(processed / "window_scores.parquet", index=False)
    save_json(processed / "detector.json", {
        "baseline": base, "z_threshold": cfg.z_threshold, "consecutive_k": cfg.consecutive_k,
        "min_events": cfg.min_events, "min_signals": cfg.min_signals, "tuning_z_grid": Z_GRID})


def _split(summary: dict[str, Any]) -> Split:
    data = dict(summary["split"])
    data["fit_files"] = tuple(data.get("fit_files", ()))
    return Split(**data)


def latency(summary: dict[str, Any], processed: Path) -> None:
    """Histogram of response times per endpoint, fit and held-out separately."""
    known = summary["templates"]["latency"]["by_endpoint"]
    if not known:
        return
    names = sorted(known, key=lambda n: -known[n][2])
    names = [n for n in names if n][:ENDPOINTS]
    split = _split(summary)
    edges = np.logspace(-1, 4, 61)
    counts = {n: {"fit": np.zeros(60, dtype=int), "held_out": np.zeros(60, dtype=int)}
              for n in names}
    for chunk in iter_events(events_path(processed), ["source_file", "ts", "message", "latency_ms"]):
        chunk = chunk[chunk["latency_ms"].notna()]
        if chunk.empty:
            continue
        endpoint = endpoints(chunk["message"])
        fit = split.is_fit(chunk["source_file"], epoch_seconds(chunk["ts"]))
        values = np.clip(chunk["latency_ms"].to_numpy(dtype=float), edges[0], edges[-1])
        for name in names:
            for part, mask in (("fit", fit), ("held_out", ~fit)):
                counts[name][part] += np.histogram(values[(endpoint == name) & mask], edges)[0]
    save_json(processed / "latency.json", {
        "edges_ms": edges.tolist(),
        "endpoints": [{"name": n, "median_ms": known[n][0], "p95_ms": known[n][1],
                       "fit": counts[n]["fit"].tolist(),
                       "held_out": counts[n]["held_out"].tolist()} for n in names]})


def vm_steps(processed: Path) -> None:
    """Lifecycle step offsets of every held-out VM, for the timeline picker."""
    path = processed / "vm_lifecycle.csv"
    if not path.is_file():
        return
    table = pd.read_csv(path)
    held = set(table.loc[~table["fit"], "instance"])
    out = []
    for instance, vm in lifecycle.read_vms(events_path(processed), Config()).items():
        if instance not in held:
            continue
        times = {int(n): ts for n, ts, _ in vm.lines}
        origin = vm.marks.get("start", vm.first)
        out.append({"instance": instance, "source_file": vm.source_file, "steps": [
            {"step": name, "service": s["service"], "start_s": round(times[s["from_line"]] - origin, 2),
             "seconds": round(s["seconds"], 2), "from_line": s["from_line"], "to_line": s["to_line"]}
            for name, s in evidence_graph.vm_steps(vm).items()]})
    save_json(processed / "vm_steps.json", out)


def data_quality(processed: Path) -> None:
    """How many ERROR/FATAL events are really lines of a stack trace."""
    parts = []
    for chunk in iter_events(events_path(processed),
                             ["source_file", "ts", "pid", "level", "message"]):
        parts.append(chunk[chunk["level"].isin(["ERROR", "FATAL"])])
    errors = pd.concat(parts, ignore_index=True)
    keys = ["source_file", "ts", "pid"]
    heads = errors[errors["message"].str.startswith("Traceback (most recent", na=False)]
    traces = heads[keys].drop_duplicates()
    inside = errors.merge(traces, on=keys, how="inner") if len(traces) else errors.iloc[:0]
    save_json(processed / "data_quality.json", {
        "error_events": int(len(errors)), "stack_traces": int(len(traces)),
        "error_events_in_stack_traces": int(len(inside))})


def query_check(reports_dir: str, processed_dir: str, dataset: str) -> None:
    """Do the example questions come back with citations? Correctness is not measured."""
    store = advisor.Store(reports_dir, processed_dir)
    rows = []
    for question in QUESTIONS:
        answer = advisor.ask(question, dataset, store)
        rows.append({"question": question, "intent": answer["intent"],
                     "citations": len(answer["citations"])})
    save_json(Path(processed_dir) / dataset / "query_check.json", {
        "questions": len(rows), "with_citations": sum(r["citations"] > 0 for r in rows),
        "rows": rows, "correctness_measured": False})


SLICE_ROWS = 60_000
SLICE_COLUMNS = ["source_file", "line_no", "ts", "level", "component", "message", "template_id",
                 "latency_ms", "event_types"]


def stream_slice(summary: dict[str, Any], processed: Path) -> None:
    """A held-out stretch of events to replay, plus the templates known before it starts."""
    windows = load_windows(processed)
    starts = pd.to_datetime(windows["start"])
    volume = windows["volume"].to_numpy()
    held = (windows["fit_events"] == 0).to_numpy() & (volume > 0)
    if summary["split"]["kind"] == "all" or not held.any():
        held = volume > 0
    first = int(np.flatnonzero(held)[0])
    predictions = load_json(processed / "predictions.json") or {}
    wanted = [p["window"] for p in predictions.get("predictions", []) if held[p["window"]]]
    if wanted:  # start a little before the first prediction in held-out data
        first = max(first, min(wanted) - 6)
    taken = np.cumsum(np.where(np.arange(len(windows)) >= first, volume, 0))
    last = int(np.searchsorted(taken, SLICE_ROWS, side="right")) - 1
    last = min(len(windows) - 1, max(last, first + 1))
    start, end = starts.iloc[first], starts.iloc[last] + pd.Timedelta(
        seconds=summary["grid"]["width"])
    parts = []
    for chunk in iter_events(events_path(processed), SLICE_COLUMNS, 200_000):
        keep = (chunk["ts"] >= start) & (chunk["ts"] < end)
        if keep.any():
            parts.append(chunk[keep])
    frame = pd.concat(parts).sort_values("ts", kind="stable").head(SLICE_ROWS)
    frame.to_parquet(processed / "stream_slice.parquet", index=False)
    templates = pd.read_csv(processed / "templates.csv", keep_default_na=False)
    meta = load_json(processed / "templates_meta.json") or {"result": {}}
    known = meta["result"].get("known_templates") or [
        int(t) for t, seen in zip(templates["template_id"], templates["first_seen"])
        if seen and pd.Timestamp(seen) < start]
    save_json(processed / "stream_meta.json", {
        "start": str(start), "end": str(frame["ts"].iloc[-1]), "events": len(frame),
        "known_templates": known, "next_template": int(templates["template_id"].max()) + 1})


def held_out_from(summary: dict[str, Any], processed: Path) -> pd.Timestamp:
    """Start of the data nothing was learned or tuned on: the prediction test split if there
    is one, otherwise the first window outside detector training."""
    windows = load_windows(processed)
    starts = pd.to_datetime(windows["start"])
    path = processed / "risk_windows.parquet"
    if path.is_file():
        risk = pd.read_parquet(path, columns=["start", "split"])
        test = pd.to_datetime(risk.loc[risk["split"] == "test", "start"])
        if len(test):
            return test.min()
    held = (windows["fit_events"] == 0) & (windows["volume"] > 0)
    if summary["split"]["kind"] == "all" or not held.any():
        held = windows["volume"] > 0
    return starts[held].min()


def command_moments(summary: dict[str, Any], processed: Path) -> None:
    """The two moments the Command Center shows, with each service's lines leading up to them."""
    health = pd.read_parquet(processed / "health.parquet")
    starts = pd.to_datetime(load_windows(processed)["start"])
    width = pd.Timedelta(seconds=summary["grid"]["width"])
    boundary = held_out_from(summary, processed)
    seen = health[health["events"] > 0]
    usable = seen[seen["window"].map(starts) >= boundary]
    usable = seen if usable.empty else usable
    chosen = {"risk": int(usable.sort_values(["risk", "errors", "window"],
                                             ascending=False)["window"].iloc[0]),
              "end": int(seen["window"].max())}
    spans = {k: (starts[w] - 5 * width, starts[w] + width) for k, w in chosen.items()}
    parts: dict[str, list[pd.DataFrame]] = {k: [] for k in spans}
    columns = ["ts", "level", "component", "source_file", "line_no", "message"]
    for chunk in iter_events(events_path(processed), columns, 200_000):
        for key, (first, end) in spans.items():
            near = chunk[(chunk["ts"] >= first) & (chunk["ts"] < end)]
            if len(near):
                parts[key].append(near)
    moments = {}
    for key, window in chosen.items():
        lines: dict[str, list[str]] = {}
        if parts[key]:
            near = pd.concat(parts[key])
            near = near.assign(service=near["component"].fillna("(none)").map(service_of),
                               severity=near["level"].map(SEVERITY).fillna(1))
            near = near.sort_values(["severity", "ts"], ascending=False)
            for service, group in near.groupby("service", sort=False):
                lines[service] = [f"{r.source_file}:{r.line_no}  {r.level} {str(r.message)[:200]}"
                                  for r in group.head(4).itertuples()]
        moments[key] = {"window": window, "start": str(starts[window]), "lines": lines}
    save_json(processed / "command_center.json",
              {"held_out_from": str(boundary), "windows_before": 6, "moments": moments})


def run(reports_dir: str, processed_dir: str, dataset: str) -> None:
    processed = Path(processed_dir) / dataset
    summary = summary_of(Path(reports_dir) / dataset)
    detector(summary, processed)
    latency(summary, processed)
    vm_steps(processed)
    data_quality(processed)
    query_check(reports_dir, processed_dir, dataset)
    stream_slice(summary, processed)
    command_moments(summary, processed)
