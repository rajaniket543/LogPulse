"""The pipeline: typed shared state plus one node per stage.

discover -> profile -> plan -> parse -> selfcheck -> split -> templates -> metrics
-> anomalies -> evaluate -> lifecycle -> summarize

Every choice the agent makes is recorded and written to reports/<Dataset>/agent_trace.{md,json}.
"""
from __future__ import annotations

import hashlib
import json
import resource
import sys
import time
from collections import Counter
from dataclasses import dataclass, field, replace
from itertools import islice
from pathlib import Path
from typing import Any, Callable, Optional, TypedDict

import pandas as pd

from . import anomaly, charts, evaluate, evaluate_labeled, evidence, lifecycle, llm, metrics
from . import report, vm_scoring
from .config import DATASET_DEFAULTS, Config
from .datasets import is_sample_only
from .discover import Dataset, discover, profile
from .formats import BY_NAME, ParseContext, score_formats
from .insights import vm_caveat
from .io import EVENT_SUFFIX, SCHEMA_VERSION, iter_lines
from .labels import load_labeler
from .latency import LatencyBaseline
from .parse import run_parse
from .split import Split, file_ranges, make_split
from .templates import run_templates

try:
    from langgraph.graph import END, StateGraph
except ImportError:  # pragma: no cover - depends on environment
    StateGraph = None


@dataclass
class PipelineState:
    cfg: Config
    name: str
    dataset: Optional[Dataset] = None
    run_key: str = ""
    up_to_date: bool = False
    profile: dict[str, Any] = field(default_factory=dict)
    parse: dict[str, Any] = field(default_factory=dict)
    templates: dict[str, Any] = field(default_factory=dict)
    grid: Optional[metrics.Grid] = None
    metrics: dict[str, Any] = field(default_factory=dict)
    detection: dict[str, Any] = field(default_factory=dict)
    warnings: list[dict[str, Any]] = field(default_factory=list)
    evaluation: dict[str, Any] = field(default_factory=dict)
    summary: dict[str, Any] = field(default_factory=dict)
    plan: dict[str, Any] = field(default_factory=dict)
    trace: list[dict[str, str]] = field(default_factory=list)
    split: Split = field(default_factory=Split)
    train_f1: Optional[float] = None
    k_comparison: list[dict[str, Any]] = field(default_factory=list)
    vm: dict[str, Any] = field(default_factory=dict)
    started: float = field(default_factory=time.time)

    def decide(self, step: str, decision: str, reason: str) -> None:
        self.trace.append({"step": step, "decision": decision, "reason": reason})
        print(f"  agent: {decision} ({reason})")

    @property
    def labeled(self) -> bool:
        return self.parse.get("label_kind", "none") != "none"

    @property
    def processed(self) -> Path:
        return Path(self.cfg.processed_dir) / self.name

    @property
    def reports(self) -> Path:
        return Path(self.cfg.reports_dir) / self.name

    @property
    def parsed_path(self) -> Path:
        return self.processed / f"events_parsed{EVENT_SUFFIX}"

    @property
    def events_path(self) -> Path:
        return self.processed / f"events{EVENT_SUFFIX}"

    @property
    def templates_path(self) -> Path:
        return self.processed / "templates.csv"


def _code_version() -> str:
    digest = hashlib.sha256()
    for path in sorted(Path(__file__).parent.rglob("*.py")):
        digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


def _key(payload: Any) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _cached(meta: Path, key: str, outputs: list[Path]) -> Optional[dict[str, Any]]:
    if not meta.is_file() or not all(p.is_file() for p in outputs):
        return None
    data = json.loads(meta.read_text())
    return data["result"] if data.get("key") == key else None


def node_discover(state: PipelineState) -> None:
    found = discover(state.cfg.raw_dir)
    ds = found.get(state.name)
    if ds is None or not ds.files:
        hint = ""
        if ds is not None and ds.archives:
            hint = f" (extract first: {', '.join(p.name for p in ds.archives)})"
        raise FileNotFoundError(f"no log files for {state.name} under {state.cfg.raw_dir}/{hint}")
    state.dataset = ds
    inputs = [(str(p), p.stat().st_size, p.stat().st_mtime_ns)
              for p in ds.files + ds.label_files]
    config = {k: v for k, v in state.cfg.to_dict().items() if k != "force"}
    state.run_key = _key([inputs, config, SCHEMA_VERSION, _code_version()])
    summary = state.reports / "summary.json"
    if not state.cfg.force and summary.is_file() and state.events_path.is_file():
        previous = json.loads(summary.read_text())
        if previous.get("run_key") == state.run_key:
            state.up_to_date, state.summary = True, previous


def node_profile(state: PipelineState) -> None:
    state.profile = profile(state.dataset)
    lines, size = state.profile["total_lines"], state.profile["total_bytes"]
    print(f"  {len(state.profile['files'])} file(s), {size / 1e6:,.1f} MB, {lines:,} lines")


def node_plan(state: PipelineState) -> None:
    """Choose parser, window size and detectors from the profile."""
    cfg, info = state.cfg, state.profile
    parsers = {f["file"]: f["format"] for f in info["files"]}
    for name in sorted(set(parsers.values())):
        score = min(f["format_score"] for f in info["files"] if f["format"] == name)
        state.decide("plan", f"parser '{name}' for {list(parsers.values()).count(name)} file(s)",
                     f"content match {score:.2f} on the first 2,000 lines, "
                     f"{'verified' if BY_NAME[name].verified else 'unverified'} parser")
    lo, hi = info["ts_min_estimate"], info["ts_max_estimate"]
    events = min(info["total_lines"], cfg.max_lines or info["total_lines"])
    if lo is None or hi is None or hi <= lo:
        width = None
        state.decide("plan", "line-count windows", "no usable timestamps in head/tail")
    else:
        default = DATASET_DEFAULTS.get(state.name)
        if default and cfg.window_seconds is None and (hi - lo) / default["window_seconds"] >= 100:
            state.cfg = cfg = replace(cfg, window_seconds=default["window_seconds"],
                                      warning_horizon=int(default["warning_horizon"]))
            reason = "dataset default, fixed before evaluation"
        else:
            reason = f"time span about {hi - lo:,.0f} s and {events:,} lines"
        width = cfg.window_seconds or metrics.choose_window(hi - lo, cfg, events)
        state.decide("plan", f"window {width:g} s", reason)
    head = [ln for p in state.dataset.files[:5] for ln in islice(iter_lines(p), 2000)]
    fmt = BY_NAME[info["files"][0]["format"]]
    context = ParseContext()
    has_latency = any(r is not None and r.latency_ms is not None
                      for r in (fmt.parse(ln, context) for ln in head))
    detectors = ["robust z-score", "EWMA"]
    detectors += ["IsolationForest"] if anomaly.IsolationForest is not None else []
    detectors += ["Mann-Kendall trend"]
    state.decide("plan", f"detectors: {', '.join(detectors)}",
                 "all available libraries" if anomaly.IsolationForest is not None
                 else "scikit-learn missing")
    state.decide("plan", "latency signals " + ("on" if has_latency else "off"),
                 "response times found in sample lines" if has_latency
                 else "no response times in sample lines")
    labels = load_labeler(state.dataset).kind
    inline = state.name in ("BGL", "Thunderbird")
    state.decide("plan", "labelled evaluation on held-out data" if labels != "none" or inline
                 else "synthetic failure injection",
                 "inline alert tags" if inline else f"label source: {labels}")
    state.plan = {"parsers": parsers, "window_seconds": width, "detectors": detectors,
                  "latency": has_latency}


def node_parse(state: PipelineState) -> None:
    cfg = state.cfg
    key = _key([state.run_key, "parse"])
    meta = state.processed / "parse_meta.json"
    cached = None if cfg.force else _cached(meta, key, [state.parsed_path])
    if cached is None:
        cached = run_parse(state.dataset, state.profile, cfg, state.parsed_path)
        meta.write_text(json.dumps({"key": key, "result": cached}))
    state.parse = cached
    print(f"  processed {cached['lines_processed']:,} of {cached['lines_total']:,} lines -> "
          f"{cached['events']:,} events, {cached['unparsed_share']:.2%} unparseable")
    if not cached["events"]:
        raise ValueError("no events were parsed (check --time-slice and the input files)")


def node_selfcheck(state: PipelineState) -> None:
    """If too few lines parse with a timestamp, retry with the next best parsers."""
    cfg, stats = state.cfg, state.parse
    rate = stats["timestamp_rate"]
    if rate >= cfg.min_parse_rate:
        state.decide("selfcheck", "keep parse result",
                     f"{rate:.2%} of lines parsed with a timestamp >= {cfg.min_parse_rate:.0%}")
        return
    state.decide("selfcheck", "retry parsing",
                 f"only {rate:.2%} of lines parsed with a timestamp")
    weakest = min(state.profile["files"], key=lambda f: f["format_score"])
    sample = islice(iter_lines(state.dataset.path / weakest["file"]), 20_000)
    scores = score_formats(sample)
    ranked = [n for n in sorted(scores, key=scores.get, reverse=True)
              if scores[n] > 0 and n != weakest["format"]]
    candidates = ranked[:1] + (["generic"] if weakest["format"] != "generic" else [])
    best = stats
    for name in candidates:
        trial_path = state.processed / f"events_trial{EVENT_SUFFIX}"
        override = {f["file"]: name for f in state.profile["files"]}
        trial = run_parse(state.dataset, state.profile, cfg, trial_path, override)
        better = trial["timestamp_rate"] > best["timestamp_rate"]
        state.decide("selfcheck", f"{'accept' if better else 'reject'} parser '{name}'",
                     f"timestamp rate {trial['timestamp_rate']:.2%} vs "
                     f"{best['timestamp_rate']:.2%}")
        if better:
            trial_path.replace(state.parsed_path)
            best = trial
            state.profile["formats"] = [name]
        else:
            trial_path.unlink()
    state.parse = best
    meta = state.processed / "parse_meta.json"
    meta.write_text(json.dumps({"key": _key([state.run_key, "parse"]), "result": best}))


def node_split(state: PipelineState) -> None:
    """Decide which data may be used for learning before anything is learned."""
    ranges = file_ranges(state.parsed_path, state.cfg)
    state.split = make_split(ranges, state.labeled, state.cfg, state.parsed_path)
    state.decide("split", state.split.description,
                 "templates, latency baselines and thresholds use only the fit part")
    state.parse["file_ranges"] = {
        name: [str(pd.Timestamp(int(lo), unit="s")), str(pd.Timestamp(int(hi), unit="s"))]
        for name, (lo, hi) in sorted(ranges.items(), key=lambda kv: kv[1])}


def node_templates(state: PipelineState) -> None:
    key = _key([state.run_key, "templates"])
    meta = state.processed / "templates_meta.json"
    cached = None if state.cfg.force else _cached(
        meta, key, [state.events_path, state.templates_path])
    if cached is None:
        cached = run_templates(state.parsed_path, state.events_path, state.templates_path,
                               state.cfg, state.split)
        meta.write_text(json.dumps({"key": key, "result": cached}))
    state.templates = cached
    print(f"  {cached['templates']:,} templates ({cached['engine']}), "
          f"{cached['key_event_templates']:,} with failure keywords")


def node_metrics(state: PipelineState) -> None:
    state.grid = metrics.make_grid(state.events_path, state.parse["line_order"], state.cfg)
    state.metrics = metrics.compute_windows(
        state.events_path, state.grid, state.cfg, split=state.split,
        latency=LatencyBaseline.from_dict(state.templates["latency"]),
        known=state.templates["known_templates"])
    state.metrics["windows"].to_csv(state.processed / "windows.csv", index=False)
    state.metrics["components"].to_csv(state.processed / "component_windows.csv", index=False)
    active = int((state.metrics["windows"]["volume"] > 0).sum())
    state.decide("metrics", f"{state.grid.n:,} windows of {state.grid.duration(1)}",
                 f"{active:,} contain events")


def node_anomalies(state: PipelineState) -> None:
    table = state.metrics["windows"]
    fit = None
    if state.labeled:
        state.k_comparison = evaluate_labeled.compare_k(table, state.cfg)
        state.cfg, state.train_f1 = evaluate_labeled.tune(table, state.cfg)
        fit = evaluate_labeled.split_masks(table)[0]
        cfg = state.cfg
        state.decide(
            "anomalies",
            f"z>{cfg.z_threshold:g}, k={cfg.consecutive_k}, min events {cfg.min_events}",
            f"tuned on fit windows only (fit F1 {state.train_f1:.2f}); k limited to 2 or 3 "
            "so one-off spikes stay separate" if state.train_f1 is not None
            else "defaults: the fit data has no positive labels to tune on")
    state.detection = anomaly.detect(table, state.cfg, fit)
    state.warnings = anomaly.early_warnings(table, state.detection, state.cfg)
    templates = pd.read_csv(state.templates_path, keep_default_na=False)
    evidence.attach(state.events_path, state.dataset.path, state.grid, table, state.detection,
                    state.warnings, templates, state.cfg)
    for warning in state.warnings:
        if warning["lead_windows"] is not None:
            warning["lead"] = state.grid.duration(warning["lead_windows"])
    kinds = [e["kind"] for e in state.detection["episodes"]]
    found = Counter(e["category"] for e in state.detection["episodes"] if e["kind"] == "anomaly")
    state.decide("anomalies", "categories: " + (", ".join(
        f"{n} x {c}" for c, n in found.most_common()) or "none"),
        "resource pressure before response time before error spike")
    print(f"  {kinds.count('anomaly')} anomalies, {kinds.count('transient_spike')} transient "
          f"spikes, {len(state.warnings)} trend warnings")


def node_evaluate(state: PipelineState) -> None:
    table = state.metrics["windows"]
    if state.labeled:
        state.evaluation = evaluate_labeled.evaluate(
            table, state.grid, state.detection, state.warnings, state.cfg, state.train_f1)
        state.evaluation["note"] = state.parse["label_note"]
        state.evaluation["split"] = state.split.description
        state.evaluation["k_comparison"] = state.k_comparison
        for row in state.k_comparison:
            state.decide("evaluate", f"k={row['k']}: held-out F1 {row['f1']:.3f}, "
                                     f"{row['spikes_suppressed']} spikes suppressed",
                         "comparison only; the choice was made on fit data")
        test = state.evaluation["test"]
        print(f"  held-out: precision={test['precision']} recall={test['recall']} "
              f"f1={test['f1']} false-alarm={test['false_alarm_rate']}")
    else:
        state.evaluation = evaluate.evaluate_synthetic(
            state.events_path, table, state.grid, state.cfg)
        print(f"  synthetic injection: {report._result(state.evaluation)}")


def node_lifecycle(state: PipelineState) -> None:
    """VM timing and VM-level scoring, for OpenStack-format logs."""
    if "openstack" not in state.profile["formats"]:
        return
    result = lifecycle.analyse(state.events_path, state.split, state.cfg)
    if result is None:
        state.decide("lifecycle", "skipped", "no VM instances with measurable phases")
        return
    limits = ", ".join(f"{p} {v['limit']:.1f} s" for p, v in result["limits"].items())
    state.decide("lifecycle", f"limits (p{result['percentile']:g}): {limits}",
                 "learned from normal fit VMs only")
    labelled = load_labeler(state.dataset).instances
    if labelled:
        state.evaluation["vm"] = vm_scoring.score(
            result["vms"], labelled, state.detection["episodes"], state.grid)
        for name, r in state.evaluation["vm"]["methods"].items():
            state.decide("lifecycle", f"VM level, {name}: TP {r['tp']}, FP {r['fp']}, "
                                      f"FN {r['fn']}, TN {r['tn']}",
                         f"{state.evaluation['vm']['vms']} held-out VMs, "
                         f"{state.evaluation['vm']['positive']} labelled")
    pd.DataFrame(result["vms"]).drop(columns=["first", "last"]).to_csv(
        state.processed / "vm_lifecycle.csv", index=False)
    # evidence: labelled VMs first, then held-out false positives
    flagged = sorted((r for r in result["vms"] if r["flagged"] and not r["fit"]),
                     key=lambda r: (r["instance"] not in labelled, r["start"]))
    state.vm = {
        "percentile": result["percentile"], "limits": result["limits"],
        "caveat": vm_caveat(len(labelled)),
        "flagged": [{**{k: r[k] for k in ("instance", "source_file", "start", "exceeded",
                                          "build_s", "running_s", "delete_s", "total_s")},
                     "labelled": r["instance"] in labelled,
                     "timeline": lifecycle.timeline(result["timelines"][r["instance"]])}
                    for r in flagged[:20]],
        "flagged_total_held_out": len(flagged),
    }
    (state.processed / "vm_lifecycle.json").write_text(json.dumps(state.vm, indent=1))
    print(f"  {len(flagged)} held-out VM(s) over a lifecycle limit")


def _limitations(state: PipelineState) -> list[str]:
    out = ["Signals are derived from logs only; there are no CPU, memory or traffic metrics. "
           "'Resource pressure' is a keyword proxy.",
           "An episode is classified after it ends or persists, so detection is not instantaneous."]
    parse = state.parse
    if is_sample_only(state.dataset):
        out.insert(0, "Input is only the Loghub 2k-line sample. Results do not describe the "
                      "full system.")
        if state.name == "BGL":
            out.insert(1, "This sample spreads 2,000 lines over about 7 months (not a contiguous "
                          "slice), so per-window volume, trends and warnings reflect the sampling.")
    if state.k_comparison:
        out.append("Tuning is limited to k of 2 or 3 to keep the spike-versus-anomaly rule; "
                   "see the comparison with k=1 for what that costs.")
    if state.name == "BGL":
        out.append("BGL labels are per-line alert tags; a window counts as positive if it holds "
                   "any alert line.")
    if state.vm:
        out.append("VM lifecycle timing: " + state.vm["caveat"])
    if state.parse["label_kind"] == "openstack_instance":
        count = len(load_labeler(state.dataset).instances)
        out.append(f"OpenStack labels name {count} VM instances, so there are very few positive "
                   "windows and the scores are statistically weak. The abnormal log is older than the "
                   "normal logs used for fitting.")
    unverified = [f for f in state.profile["formats"] if not BY_NAME[f].verified]
    if unverified:
        out.append(f"Parser(s) not yet verified against real files: {', '.join(unverified)}.")
    if parse["coverage"] < 1:
        out.append(f"Only {parse['coverage']:.1%} of lines were analysed (contiguous slice per "
                   "file); conclusions apply to that slice.")
    if state.cfg.sample_every > 1:
        out.append(f"Only every {state.cfg.sample_every}th event was kept; counts are reduced.")
    if parse["ts_sources"].get("inferred"):
        year = state.cfg.assume_year or "taken from the file name, else the placeholder 2000"
        out.append(f"Some timestamps are inferred (missing year: {year}).")
    if parse["line_order"]:
        out.append("No timestamps found: windows are fixed line counts, not time.")
    if not state.metrics["windows"]["latency_n"].sum():
        out.append("No latency values were parsed.")
    if state.metrics["levels"].get("UNKNOWN", 0) > 0.5 * parse["events"]:
        out.append("Most events carry no severity level; failure keywords stand in for errors.")
    return out


def _trends(table: pd.DataFrame, baseline: dict[str, tuple[float, float]]) -> dict[str, Any]:
    quarter = max(1, len(table) // 4)
    out = {}
    for name in ("volume", "error_rate", "warn_rate", "key_rate", "new_templates", "restarts",
                 "timeouts", "retries", "connection_failures", "slow_requests",
                 "resource_pressure", "latency_p95", "latency_ratio_p95"):
        if table[name].notna().any():
            median = baseline[name][0] if name in baseline else float(table[name].median())
            out[name] = {"median": median,
                         "first_quarter": _mean(table[name].iloc[:quarter]),
                         "last_quarter": _mean(table[name].iloc[-quarter:])}
    return out


def _mean(series: pd.Series) -> Optional[float]:
    value = series.mean()
    return None if pd.isna(value) else float(value)


def node_summarize(state: PipelineState) -> None:
    table, grid = state.metrics["windows"], state.grid
    templates = pd.read_csv(state.templates_path, keep_default_na=False)
    anomalies = [e for e in state.detection["episodes"] if e["kind"] == "anomaly"]
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    anomalies.sort(key=lambda e: (order[e["severity"]], -e["max_z"]))
    involved: dict[str, int] = {}
    for episode in anomalies:
        for component in episode.get("evidence", {}).get("components", []):
            involved[component] = involved.get(component, 0) + 1
    columns = ["template_id", "template", "count", "first_seen", "error_share"]
    span = None if grid.unit == "lines" else grid.n * grid.width
    summary = {
        "dataset": state.name,
        "schema_version": SCHEMA_VERSION,
        "run_key": state.run_key,
        "role": state.dataset.role,
        "sample_only": is_sample_only(state.dataset),
        "trace": state.trace,
        "synthetic_data": all(p.name.startswith("synthetic_") for p in state.dataset.files),
        "formats": {f: BY_NAME[f].verified for f in state.profile["formats"]},
        "profile": state.profile,
        "parse": state.parse,
        "templates": {k: v for k, v in state.templates.items() if k != "known_templates"},
        "split": state.split.to_dict(),
        "time_range": [grid.start_label(0), grid.start_label(grid.n)],
        "grid": {"unit": grid.unit, "width": grid.width, "n": grid.n, "window": grid.duration(1)},
        "levels": state.metrics["levels"],
        "components": state.metrics["component_totals"],
        "n_components": state.metrics["n_components"],
        "top_templates": templates.head(10)[columns].to_dict("records"),
        "key_templates": templates[templates["key_event"]].head(10)[columns].to_dict("records"),
        "trends": _trends(table, state.detection["baseline"]),
        "anomalies": anomalies,
        "transient_spikes": sum(e["kind"] == "transient_spike" for e in state.detection["episodes"]),
        "spike_examples": sorted((e for e in state.detection["episodes"]
                                  if e["kind"] == "transient_spike" and e.get("evidence")),
                                 key=lambda e: -e["max_z"])[:3],
        "warnings": state.warnings,
        "lifecycle": state.vm,
        "affected_components": sorted(involved.items(), key=lambda kv: -kv[1])[:10],
        "evaluation": state.evaluation,
        "tags": report.scenario_tags(anomalies, state.warnings, span),
        "limitations": _limitations(state),
        "day2_inputs": [str(p) for p in (
            state.events_path, state.templates_path, state.processed / "windows.csv",
            state.processed / "component_windows.csv", state.processed / "anomalies.json",
            state.processed / "early_warnings.json")],
    }
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    summary["runtime"] = {
        "seconds": round(time.time() - state.started, 1),
        "peak_memory_mb": round(peak / (1024 * 1024 if sys.platform == "darwin" else 1024)),
    }
    summary["narrative"], summary["narrative_source"] = llm.narrative(summary, state.cfg.use_llm)
    summary["charts"] = charts.render(
        state.reports / "charts", table, grid.unit, anomalies, state.warnings,
        summary["top_templates"], summary["levels"])
    (state.processed / "anomalies.json").write_text(
        json.dumps(state.detection["episodes"], indent=1, default=str))
    (state.processed / "early_warnings.json").write_text(
        json.dumps(state.warnings, indent=1, default=str))
    report.write_report(state.reports, summary)
    report.write_trace(state.reports, state.name, state.trace)
    report.write_metrics(state.reports, summary)
    state.summary = summary
    print(f"  report: {state.reports / 'report.md'}")


NODES: list[tuple[str, Callable[[PipelineState], None]]] = [
    ("discover", node_discover), ("profile", node_profile), ("plan", node_plan),
    ("parse", node_parse), ("selfcheck", node_selfcheck), ("split", node_split),
    ("templates", node_templates), ("metrics", node_metrics), ("anomalies", node_anomalies),
    ("evaluate", node_evaluate), ("lifecycle", node_lifecycle), ("summarize", node_summarize),
]


class _GraphState(TypedDict):
    s: PipelineState


def _announce(name: str, node: Callable[[PipelineState], None], state: PipelineState) -> None:
    if state.up_to_date:
        return
    print(f"[{state.name}] {name}")
    node(state)


def _run_langgraph(state: PipelineState) -> PipelineState:
    graph = StateGraph(_GraphState)
    for name, node in NODES:
        def step(payload, name=name, node=node):
            _announce(name, node, payload["s"])
            return {"s": payload["s"]}
        graph.add_node(f"stage_{name}", step)
    for (a, _), (b, _) in zip(NODES, NODES[1:]):
        graph.add_edge(f"stage_{a}", f"stage_{b}")
    graph.set_entry_point(f"stage_{NODES[0][0]}")
    graph.add_edge(f"stage_{NODES[-1][0]}", END)
    return graph.compile().invoke({"s": state})["s"]


def run_dataset(name: str, cfg: Config) -> PipelineState:
    state = PipelineState(cfg, name)
    if StateGraph is not None:
        state = _run_langgraph(state)
    else:
        for stage, node in NODES:
            _announce(stage, node, state)
    if state.up_to_date:
        print(f"[{name}] up to date, skipped (use --force to redo)")
    return state
