"""Advisor Agent: natural-language questions answered through tools, with citations."""
from __future__ import annotations

from .. import advisor
from ..state import AnalysisState, QueryResult
from .base import Agent


class AdvisorAgent(Agent):
    name = "Advisor Agent"
    role = "Answer questions with tools over the artifacts; never invent numbers; cite lines."
    tools = dict(advisor.TOOLS)
    inputs = ["predictions.json", "recommendations.json", "correlations.json", "health.parquet"]

    def work(self, state: AnalysisState) -> None:
        store = advisor.Store(state.reports_dir, state.processed_dir)
        if not (state.reports / "analysis.json").is_file():
            (state.reports / "analysis.json").write_text("{}")
        answer = advisor.ask(state.question, state.dataset, store, use_llm=state.use_llm)
        state.query = QueryResult(state.question, answer["intent"], answer["answer"],
                                  [c["ref"] for c in answer["citations"]])
        for step in answer["trace"]:
            self.log(state, f"{step['step']}: {step['detail']}", answer["routed_by"],
                     f"advisor.{step['step']}")
