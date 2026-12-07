"""Ingestion, Parsing and Enrichment, and Anomaly Detection agents.

Their tools are the Day 1 pipeline stages (logpulse.agent.NODES), called unchanged.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from .. import agent as day1
from .. import enrich
from ..artifacts import events_path, summary_of
from ..config import Config
from ..discover import discover
from ..io import SCHEMA_VERSION
from ..report import write_day1
from ..state import AnalysisState, DetectionResult, EnrichmentResult, IngestionResult
from .base import Agent

STAGES = dict(day1.NODES)
INGEST = ["discover", "profile", "plan", "parse", "selfcheck", "split"]
TEMPLATES = ["templates"]
DETECT = ["metrics", "anomalies", "evaluate", "lifecycle", "summarize"]


def pipeline_config(state: AnalysisState) -> Config:
    return Config(raw_dir=state.raw_dir, processed_dir=state.processed_dir,
                  reports_dir=state.reports_dir, max_lines=state.max_lines,
                  chunk_rows=state.chunk_rows, force=state.force, use_llm=state.use_llm)


def cached_summary(state: AnalysisState) -> Optional[dict[str, Any]]:
    """Day 1 artifacts, only if inputs, configuration, schema and code all still match."""
    summary = summary_of(state.reports)
    if state.force or not summary or summary.get("schema_version") != SCHEMA_VERSION:
        return None
    if not (state.processed / "windows.csv").is_file() or not events_path(state.processed).is_file():
        return None
    found = discover(state.raw_dir).get(state.dataset)
    if not found or not found.files:
        return summary  # no raw logs here (cache only): nothing to compare against
    probe = day1.PipelineState(pipeline_config(state), state.dataset)
    STAGES["discover"](probe)
    return summary if probe.up_to_date else None


def _run(state: AnalysisState, names: list[str]) -> None:
    for name in names:
        if state.pipeline.up_to_date:
            return
        print(f"[{state.dataset}] {name}")
        STAGES[name](state.pipeline)


class IngestionAgent(Agent):
    name = "Log Ingestion Agent"
    role = "Find the raw logs, choose a parser and stream them into events, in chunks."
    tools = {name: STAGES[name] for name in INGEST}
    inputs = ["data/raw"]

    def work(self, state: AnalysisState) -> None:
        summary = cached_summary(state)
        if summary:
            parse, reused = summary["parse"], True
            reason = "inputs, configuration, schema and code hash all match the cache"
        else:
            state.pipeline = day1.PipelineState(pipeline_config(state), state.dataset)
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
        formats = list(summary["formats"]) if reused else state.pipeline.profile["formats"]
        state.ingestion = IngestionResult(
            parse["lines_processed"], parse["lines_total"], parse["parse_rate"],
            summary["templates"]["templates"] if reused else 0, formats, reused)
        self.log(state, f"{'reused' if reused else 'parsed'} {parse['lines_processed']:,} of "
                        f"{parse['lines_total']:,} lines", reason, "day1." + ", day1.".join(INGEST),
                 {"parse_rate": parse["parse_rate"], "formats": formats})


class EnrichmentAgent(Agent):
    name = "Parsing and Enrichment Agent"
    role = "Mine message templates and add service, node, job, id and severity context."
    tools = {"templates": STAGES["templates"], "enrich": enrich.run}
    inputs = ["events_parsed.parquet", "events.parquet"]

    def work(self, state: AnalysisState) -> None:
        if state.ingestion.reused:
            templates = summary_of(state.reports)["templates"]["templates"]
        else:
            _run(state, TEMPLATES)
            templates = state.pipeline.templates["templates"]
        state.ingestion.templates = templates
        graph = enrich.run(state.processed, state.dataset)
        state.enrichment = EnrichmentResult(templates, len(graph["services"]), len(graph["edges"]))
        self.log(state, f"{templates:,} templates; {len(graph['services'])} services and "
                        f"{len(graph['edges'])} dependency links", "context added to every event",
                 "day1.templates, enrich.run", graph["coverage"])


class DetectionAgent(Agent):
    name = "Anomaly Detection Agent"
    role = "Window the events, detect anomalies against fit-only baselines and score them."
    tools = {name: STAGES[name] for name in DETECT}
    inputs = ["events.parquet", "templates.csv"]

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
