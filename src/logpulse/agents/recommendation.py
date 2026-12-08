"""Recommendation Agent: playbook actions for every predicted risk, with their evidence."""
from __future__ import annotations

from .. import insights, recommend
from ..artifacts import load_json, save_json, summary_of
from ..state import AnalysisState, RecommendationResult
from .base import Agent

POLISH_LIMIT = 5


def recovery_text(vm_risk: dict | None) -> str:
    """Only derivable for VM builds: what a normal build takes."""
    if not vm_risk:
        return "unknown"
    model = vm_risk["model"]
    return (f"a normal build takes {model['median_build']:.0f} s (99th percentile "
            f"{model['limit_build']:.0f} s), so a rebuilt instance should be up in that range")


class RecommendationAgent(Agent):
    name = "Recommendation Agent"
    role = "Map each predicted risk and its evidence to playbook actions."
    tools = {"recommend": recommend.recommend, "polish": recommend.polish}
    inputs = ["predictions.json", "rootcause.json", "config/playbooks"]

    def work(self, state: AnalysisState) -> None:
        payload = load_json(state.processed / "predictions.json")
        predictions = payload["predictions"]
        analysis = {"prediction": load_json(state.processed / "prediction.json"),
                    "vm_risk": load_json(state.processed / "vm_risk.json")}
        summary = summary_of(state.reports)
        row = insights.prediction({"evaluation": summary["evaluation"]},
                                  {k: v for k, v in analysis.items() if v})
        weak = row["rating"] in ("Weak", "Not measured")
        recovery = recovery_text(analysis["vm_risk"])
        out = []
        for p in predictions:
            component = (p["ranking"][0]["component"] if p.get("ranking")
                         else "nova-compute" if p["kind"] == "slow VM build" else "")
            found = recommend.recommend(p, state.dataset, component, recovery, weak)
            for number, item in enumerate(found, 1):
                item["id"] = f"R{p['id'][1:]}.{number}"
                item["time"] = p["time"]
            p["actions"] = [item["steps"][0] for item in found] or [recommend.DEFAULT]
            p["recommendations"] = [item["id"] for item in found]
            out += found
        for p in sorted(predictions, key=lambda x: -(x["probability"] or 0))[:POLISH_LIMIT]:
            refs = {e["ref"] for e in p["evidence"]}
            p["summary"], used = recommend.polish(p["summary"], refs, state.use_llm)
            p["worded_by_llm"] = used
        save_json(state.processed / "predictions.json", payload)
        used_rules = sorted({r["rule"] for r in out})
        save_json(state.processed / "recommendations.json",
                  {"note": recommend.LABEL, "recommendations": out, "rules_used": used_rules})
        state.recommendation = RecommendationResult(len(out), used_rules)
        self.log(state, f"{len(out)} recommendations from {len(used_rules)} playbook rules",
                 "a rule fires only when its trigger and evidence are present; nothing is executed",
                 "recommend.recommend", {"rules": used_rules})
