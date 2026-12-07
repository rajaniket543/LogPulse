"""Log Ingestion and Parsing Agent, and Anomaly Detection Agent.

Their tools are the Day 1 pipeline stages (logpulse.agent.NODES), called unchanged.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from .. import agent as day1
from ..artifacts import events_path, summary_of
from ..config import Config
from ..discover import discover
from ..io import SCHEMA_VERSION
from ..report import write_day1
from ..state import AnalysisState, DetectionResult, IngestionResult
from .base import Agent

STAGES = dict(day1.NODES)
INGEST = ["discover", "profile", "plan", "parse", "selfcheck", "split", "templates"]
DETECT = ["metrics", "anomalies", "evaluate", "lifecycle", "summarize"]


def cached_summary(state: AnalysisState) -> Optional[dict[str, Any]]:
    """Day 1 artifacts that cover the whole input and still match the raw files."""
    summary = summary_of(state.reports)
    if state.force or not summary or summary.get("schema_version") != SCHEMA_VERSION:
        return None
    if summary["parse"]["coverage"] < 1 or not (state.processed / "windows.csv").is_file():
        return None
    if not events_path(state.processed).is_file():
        return None
    found = discover(state.raw_dir).get(state.dataset)
    if found and found.files:
        on_disk = {str(p.relative_to(found.path)): p.stat().st_size for p in found.files}
        recorded = {f["file"]: f["bytes"] for f in summary["profile"]["files"]}
        if on_disk != recorded:
            return None
    return summary


def _run(state: AnalysisState, names: list[str]) -> None:
    for name in names:
        if state.pipeline.up_to_date:
            return
        print(f"[{state.dataset}] {name}")
        STAGES[name](state.pipeline)


class IngestionAgent(Agent):
    name = "Log Ingestion and Parsing Agent"
    role = "Find, parse and structure the raw logs into events and templates."
    tools = {name: STAGES[name] for name in INGEST}

    def work(self, state: AnalysisState) -> None:
        summary = cached_summary(state)
        if summary:
            parse = summary["parse"]
            reason = "cached artifacts cover every line and match the input files"
            reused = True
        else:
            cfg = Config(raw_dir=state.raw_dir, processed_dir=state.processed_dir,
                         reports_dir=state.reports_dir, max_lines=0, force=state.force,
                         use_llm=state.use_llm)
            state.pipeline = day1.PipelineState(cfg, state.dataset)
            _run(state, INGEST)
            if state.pipeline.up_to_date:
                summary = state.pipeline.summary
                parse, reused = summary["parse"], True
                reason = "the Day 1 cache key matches"
            else:
                parse, reused = state.pipeline.parse, False
                reason = "no usable cache, parsed from raw logs"
                for step in state.pipeline.trace:
                    state.log(self.name, step["decision"], step["reason"], f"day1.{step['step']}")
        templates = summary["templates"] if reused else state.pipeline.templates
        formats = list(summary["formats"]) if reused else state.pipeline.profile["formats"]
        state.ingestion = IngestionResult(
            parse["lines_processed"], parse["lines_total"], parse["parse_rate"],
            templates["templates"], formats, reused)
        self.log(state, f"{'reused' if reused else 'parsed'} {parse['lines_processed']:,} of "
                        f"{parse['lines_total']:,} lines into {templates['templates']:,} templates",
                 reason, "day1." + ", day1.".join(INGEST),
                 {"parse_rate": parse["parse_rate"], "formats": formats})


class DetectionAgent(Agent):
    name = "Anomaly Detection Agent"
    role = "Window the events, detect anomalies against fit-only baselines and score them."
    tools = {name: STAGES[name] for name in DETECT}

    def work(self, state: AnalysisState) -> None:
        reused = state.ingestion.reused
        if not reused:
            before = len(state.pipeline.trace)
            _run(state, DETECT)
            for step in state.pipeline.trace[before:]:
                state.log(self.name, step["decision"], step["reason"], f"day1.{step['step']}")
            write_day1(Path(state.reports_dir), [])
        summary = summary_of(state.reports)
        evaluation = summary["evaluation"]
        kind = ("vm_labels" if "vm" in evaluation else
                "window_labels" if evaluation.get("mode") == "labeled" else "unlabeled")
        state.detection = DetectionResult(
            len(summary["anomalies"]), summary["transient_spikes"], len(summary["warnings"]),
            evaluation.get("mode") == "labeled", kind)
        result = ""
        if evaluation.get("mode") == "labeled":
            test = evaluation["test"]
            result = f"; held-out window F1 {test['f1']:.3f}"
        if "vm" in evaluation:
            life = evaluation["vm"]["methods"]["lifecycle timing"]
            result += f"; VM lifecycle timing TP {life['tp']} FP {life['fp']} FN {life['fn']}"
        self.log(state, f"{state.detection.anomalies} anomalies, {state.detection.transient_spikes} "
                        f"transient spikes, {state.detection.trend_warnings} trend warnings{result}",
                 "reused cached detection results" if reused else "ran the Day 1 detectors",
                 "day1." + ", day1.".join(DETECT))
