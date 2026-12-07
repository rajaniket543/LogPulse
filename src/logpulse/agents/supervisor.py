"""Supervisor: routes the shared state between the six agents (LangGraph when installed)."""
from __future__ import annotations

from typing import TypedDict

from .. import exports
from ..artifacts import load_json, save_json, summary_of
from ..state import AnalysisState
from .explain import ExplanationAgent
from .ingestion import DetectionAgent, IngestionAgent
from .prediction import PredictionAgent
from .query import QueryAgent
from .rootcause import RootCauseAgent

try:
    from langgraph.graph import END, StateGraph
except ImportError:  # pragma: no cover - same graph as a small state machine
    StateGraph = None

# (state field that proves the work is done, agent)
PLAN = [("ingestion", IngestionAgent), ("detection", DetectionAgent),
        ("rootcause", RootCauseAgent), ("prediction", PredictionAgent),
        ("explanation", ExplanationAgent)]
AGENTS = {name: cls for name, cls in PLAN} | {"query": QueryAgent}


def route(state: AnalysisState) -> str:
    """The next agent to run, or "end"."""
    for name, _ in PLAN:
        if getattr(state, name) is None:
            return name
    if state.question and state.query is None:
        return "query"
    return "end"


def _supervise(state: AnalysisState) -> str:
    chosen = route(state)
    if chosen == "end":
        state.log("Supervisor", "finish", "every requested result is present")
    else:
        state.log("Supervisor", f"route to {AGENTS[chosen].name}", f"no {chosen} result yet")
    return chosen


def build_graph():
    class Box(TypedDict):
        s: AnalysisState
        next: str

    graph = StateGraph(Box)
    graph.add_node("supervisor", lambda box: {"s": box["s"], "next": _supervise(box["s"])})
    for name, cls in AGENTS.items():
        def step(box, cls=cls):
            cls().run(box["s"])
            return {"s": box["s"], "next": ""}
        graph.add_node(f"{name}_agent", step)
        graph.add_edge(f"{name}_agent", "supervisor")
    graph.set_entry_point("supervisor")
    graph.add_conditional_edges(
        "supervisor", lambda box: box["next"],
        {**{name: f"{name}_agent" for name in AGENTS}, "end": END})
    return graph.compile()


def run_analysis(state: AnalysisState) -> AnalysisState:
    engine = "LangGraph" if StateGraph is not None else "pure-Python state machine"
    state.log("Supervisor", f"start analysis of {state.dataset}", f"orchestrated with {engine}")
    if StateGraph is not None:
        state = build_graph().invoke({"s": state, "next": ""}, {"recursion_limit": 40})["s"]
    else:  # pragma: no cover
        while (chosen := _supervise(state)) != "end":
            AGENTS[chosen]().run(state)
    exports.run(state.reports_dir, state.processed_dir, state.dataset)
    state.write_trace()
    write_analysis(state)
    return state


def write_analysis(state: AnalysisState) -> None:
    """Small, curated numbers of this run (git-tracked, read by UI, deck and docs)."""
    p = state.processed
    summary = summary_of(state.reports)
    rootcause = load_json(p / "rootcause.json", {})
    data = {"dataset": state.dataset, "engine": "LangGraph" if StateGraph else "pure Python",
            "evaluation": summary["evaluation"], "rootcause": rootcause.get("validation", {})}
    if prediction := load_json(p / "prediction.json"):
        data["prediction"] = prediction
    if forecast := load_json(p / "forecast.json"):
        data["forecast"] = {k: forecast[k] for k in (
            "indicator", "threshold", "horizon", "chosen", "methods", "interval_80_coverage",
            "test_origins")}
    if vm := load_json(p / "vm_risk.json"):
        data["vm_risk"] = {k: v for k, v in vm.items() if k != "rows"}
    predictions = load_json(p / "predictions.json", {}).get("predictions", [])
    data["predictions"] = {"count": len(predictions),
                           "correct": sum(x["correct"] for x in predictions)}
    if state.explanation:
        data["citations"] = {"cited": state.explanation.citations,
                             "unverified": state.explanation.unverified}
    save_json(state.reports / "analysis.json", data)
