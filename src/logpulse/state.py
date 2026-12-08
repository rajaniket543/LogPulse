"""Typed state shared by the agents of the analysis graph."""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional


@dataclass
class TraceStep:
    step: int
    agent: str
    action: str  # what it did
    reason: str  # why
    tool: str  # which function(s) it called
    outputs: dict[str, Any] = field(default_factory=dict)
    seconds: float = 0.0
    inputs: list[str] = field(default_factory=list)


@dataclass
class IngestionResult:
    lines_processed: int
    lines_total: int
    parse_rate: float
    templates: int
    formats: list[str]
    reused: bool


@dataclass
class DetectionResult:
    anomalies: int
    transient_spikes: int
    trend_warnings: int
    labeled: bool
    kind: str  # "window_labels", "vm_labels" or "unlabeled"


@dataclass
class RootCauseResult:
    incidents: int
    validation: dict[str, Any]


@dataclass
class PredictionResult:
    kind: str  # "window_model", "vm_progress" or "none"
    predictions: int
    headline: dict[str, Any]


@dataclass
class ExplanationResult:
    explained: int
    citations: int
    unverified: int
    llm_used: bool


@dataclass
class EnrichmentResult:
    templates: int
    services: int
    dependency_edges: int


@dataclass
class CorrelationResult:
    candidates: int
    evaluation: dict[str, Any]


@dataclass
class RecommendationResult:
    recommendations: int
    rules_used: list[str]


@dataclass
class QueryResult:
    question: str
    intent: str
    answer: str
    citations: list[str]


@dataclass
class AnalysisState:
    dataset: str
    raw_dir: str = "data/raw"
    processed_dir: str = "data/processed"
    reports_dir: str = "reports"
    force: bool = False
    use_llm: bool = False
    question: Optional[str] = None
    max_lines: int = 0  # 0: every line
    chunk_rows: int = 50_000

    ingestion: Optional[IngestionResult] = None
    enrichment: Optional[EnrichmentResult] = None
    correlation: Optional[CorrelationResult] = None
    recommendation: Optional[RecommendationResult] = None
    detection: Optional[DetectionResult] = None
    rootcause: Optional[RootCauseResult] = None
    prediction: Optional[PredictionResult] = None
    explanation: Optional[ExplanationResult] = None
    query: Optional[QueryResult] = None
    trace: list[TraceStep] = field(default_factory=list)
    pipeline: Any = None  # Day 1 PipelineState, passed from ingestion to detection
    workspace: dict[str, Any] = field(default_factory=dict)  # in-memory hand-over

    @property
    def processed(self) -> Path:
        return Path(self.processed_dir) / self.dataset

    @property
    def reports(self) -> Path:
        return Path(self.reports_dir) / self.dataset

    def log(self, agent: str, action: str, reason: str, tool: str = "",
            outputs: Optional[dict[str, Any]] = None, started: Optional[float] = None,
            inputs: Optional[list[str]] = None) -> None:
        seconds = round(time.time() - started, 2) if started else 0.0
        self.trace.append(TraceStep(len(self.trace) + 1, agent, action, reason, tool,
                                    outputs or {}, seconds, inputs or []))
        print(f"  [{agent}] {action} ({reason})")

    def write_trace(self) -> None:
        self.reports.mkdir(parents=True, exist_ok=True)
        steps = [asdict(s) for s in self.trace]
        (self.reports / "agent_trace.json").write_text(json.dumps(steps, indent=1, default=str),
                                                       encoding="utf-8")
        cell = lambda v: str(v).replace("|", "\\|").replace("\n", " ")
        lines = [f"# Agent run trace: {self.dataset}", "",
                 "| # | agent | action | why | inputs | outputs | tool | seconds |",
                 "|---|---|---|---|---|---|---|---|"]
        lines += [f"| {s.step} | {s.agent} | {cell(s.action)} | {cell(s.reason)} | "
                  f"{cell(', '.join(s.inputs))} | {cell(json.dumps(s.outputs) if s.outputs else '')} "
                  f"| {cell(s.tool)} | {s.seconds} |" for s in self.trace]
        (self.reports / "agent_trace.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
