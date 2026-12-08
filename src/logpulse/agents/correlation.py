"""Correlation Agent: related events across services and time become incident candidates."""
from __future__ import annotations

from .. import correlate
from ..artifacts import summary_of
from ..state import AnalysisState, CorrelationResult
from .base import Agent
from .rootcause import raw_root


class CorrelationAgent(Agent):
    name = "Correlation Agent"
    role = "Link events by shared ids, time and template co-occurrence into incident candidates."
    tools = {"correlate": correlate.correlate}
    inputs = ["enriched.parquet", "templates.csv", "windows.csv"]

    def work(self, state: AnalysisState) -> None:
        result = correlate.correlate(state.processed, summary_of(state.reports), raw_root(state))
        total = result.get("total_candidates", 0)
        state.correlation = CorrelationResult(total, result["evaluation"])
        outputs = {}
        if result["evaluation"]:
            ours = result["evaluation"]["logpulse"]
            base = result["evaluation"]["time_only_baseline"]
            outputs = {"purity": ours["purity"], "time_only_purity": base["purity"]}
        self.log(state, f"{total:,} incident candidates, {len(result['candidates'])} with timelines",
                 "linked by ids within time gaps; routine warnings learned from training",
                 "correlate.correlate", outputs)
