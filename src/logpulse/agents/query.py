"""Query Agent: natural-language questions over the analysis artifacts."""
from __future__ import annotations

from .. import query
from ..state import AnalysisState, QueryResult
from .base import Agent


class QueryAgent(Agent):
    name = "Query Agent"
    role = "Answer questions about the logs, citing evidence; numbers come from artifacts."
    tools = dict(query.TOOLS)

    def work(self, state: AnalysisState) -> None:
        store = query.Store(state.reports_dir, state.processed_dir)
        answer = query.ask(state.question, state.dataset, store, state.use_llm)
        state.query = QueryResult(state.question, answer["intent"], answer["answer"],
                                  answer["citations"])
        self.log(state, f"answered with intent '{answer['intent']}' and "
                        f"{len(answer['citations'])} citations",
                 answer["routed_by"], f"query.{answer['intent']}")
