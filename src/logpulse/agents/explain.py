"""Recommendation and Explanation Agent: why, evidence, graph path and what next."""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from .. import evidence_graph, predict, recommend
from ..artifacts import events_path, ref, save_json, summary_of
from ..evidence import fetch_raw_lines
from ..insights import vm_caveat
from ..io import iter_events
from ..state import AnalysisState, ExplanationResult
from .base import Agent
from .rootcause import raw_root, template_texts

POLISH_LIMIT = 5
FEATURE_NAMES = {"errors": "errors", "warns": "warnings", "volume": "events",
                 "key_events": "failure-keyword events", "new_templates": "new message types"}


def feature_text(item: dict[str, Any]) -> str:
    name = item["feature"]
    for key, label in FEATURE_NAMES.items():
        if name.startswith(f"{key}_sum"):
            name = f"{label} in the last {name.rsplit('sum', 1)[1]} windows"
            break
    name = name.replace("_errors_sum6", " errors in the last 6 windows").replace("_", " ")
    return f"{name}: {item['value']:g} (usual {item['usual']:g})"


def _flat(text: str) -> str:
    return " ".join(text.split())


def verify(references: list[dict[str, str]], known: dict[str, str]) -> list[str]:
    """Citations that fail: no parsed event at that file:line, or the cited text does not
    contain that event's message."""
    bad = []
    for item in references:
        message = known.get(item["ref"])
        # a merged stack trace keeps its first line's text before the first separator
        head = None if message is None else _flat(message.split(" | ")[0])
        if head is None or (item["text"] and head not in _flat(item["text"])):
            bad.append(item["ref"])
    return bad


def existing_refs(state: AnalysisState, wanted: dict[str, set[int]]) -> dict[str, str]:
    """file:line -> parsed message, for the cited lines that exist."""
    found: dict[str, str] = {}
    for chunk in iter_events(events_path(state.processed),
                             ["source_file", "line_no", "message"], 200_000):
        for name, lines in wanted.items():
            hit = chunk[(chunk["source_file"] == name) & chunk["line_no"].isin(lines)]
            found.update({ref(name, n): m for n, m in zip(hit["line_no"], hit["message"])})
    return found


class ExplanationAgent(Agent):
    name = "Recommendation and Explanation Agent"
    role = "Explain every prediction with evidence and suggest preventive actions."
    tools = {"contributions": predict.contributions, "actions": recommend.actions,
             "rank": evidence_graph.rank, "verify": verify, "polish": recommend.polish}

    def work(self, state: AnalysisState) -> None:
        kind = state.prediction.kind
        if kind == "window_model":
            predictions = self._window_predictions(state)
        elif kind == "vm_progress":
            predictions = self._vm_predictions(state)
        else:
            predictions = []
        wanted: dict[str, set[int]] = {}
        for p in predictions:
            for e in p["evidence"]:
                name, line = e["ref"].rsplit(":", 1)
                wanted.setdefault(name, set()).add(int(line))
        root = raw_root(state)
        raw = fetch_raw_lines(root, wanted) if root else {}
        for p in predictions:
            for e in p["evidence"]:
                name, line = e["ref"].rsplit(":", 1)
                e["text"] = raw.get((name, int(line)), e["text"])
        known = existing_refs(state, wanted)
        cited = [e for p in predictions for e in p["evidence"]]
        failed = set(verify(cited, known))
        unverified = sum(e["ref"] in failed for e in cited)
        for p in predictions:  # drop anything that could not be verified
            p["evidence"] = [e for e in p["evidence"] if e["ref"] not in failed]
            for e in p["evidence"]:
                e["text"] = e["text"] or known[e["ref"]]
            if p["kind"] == "alert within horizon" and p["graph_path"] and p["evidence"]:
                p["graph_path"][0] = str(known[p["evidence"][0]["ref"]])[:70]
        self.log(state, f"verified {len(cited) - unverified} of {len(cited)} cited lines",
                 "each cited line must contain the parsed event's message", "explain.verify")
        used_llm = False
        for p in sorted(predictions, key=lambda x: -x["risk"])[:POLISH_LIMIT]:
            refs = {e["ref"] for e in p["evidence"]}
            p["summary"], used = recommend.polish(p["summary"], refs, state.use_llm)
            used_llm |= used
        save_json(state.processed / "predictions.json",
                  {"actions_note": recommend.LABEL, "predictions": predictions})
        state.explanation = ExplanationResult(len(predictions), len(cited), unverified, used_llm)
        self.log(state, f"explained {len(predictions)} predictions with why and what next",
                 "LLM wording used" if used_llm else "templated wording (offline)",
                 "recommend.actions")

    def _window_predictions(self, state: AnalysisState) -> list[dict[str, Any]]:
        ws = state.workspace
        result, parts, grid = ws["window_result"], ws["parts"], ws["grid"]
        alarm, test = result["alarm"], result["split"]["test"]
        starts = [i for i in np.flatnonzero(alarm & test) if i == 0 or not (alarm[i - 1] and test[i - 1])]
        texts = template_texts(state)
        templates, horizon = parts["templates"], result["metrics"]["horizon"]
        metrics = result["metrics"]
        chosen = metrics["models"][metrics["chosen"]]
        reliability = (("" if metrics["beats_chance"] else "Low: ") +
                       f"test PR-AUC {chosen['test_pr_auc']:.2f} against "
                       f"{metrics['base_rate_test']:.2f} for chance; skill {metrics['skill']}.")
        out = []
        for number, t in enumerate(starts, 1):
            t = int(t)
            why = predict.contributions(result["model"], result["x"].iloc[[t]], result["usual"])
            ranking = evidence_graph.rank(parts["components"], t, ws["usual"])[:3]
            seen = templates[(templates["window"] <= t) & (templates["window"] > t - 6)]
            top = [r["component"] for r in ranking[:2]]
            seen = seen[seen["component"].isin(top)] if top else seen
            chosen = (seen.sort_values(["errors", "events"], ascending=False)
                      .drop_duplicates("template_id").head(3))
            evidence = [{"ref": ref(r.source_file, r.line_no), "text": ""} for r in chosen.itertuples()]
            main = texts.get(int(chosen.iloc[0]["template_id"]), "") if len(chosen) else ""
            signals = [main, *top, *[texts.get(int(i), "") for i in chosen["template_id"]]]
            path = []
            if ranking:
                path = [main[:60] or "recent events", ranking[0]["component"],
                        f"predicted alert within {grid.duration(horizon)}"]
            risk = float(result["risk"][t])
            reasons = "; ".join(feature_text(w) for w in why) or "no single feature dominates"
            out.append({
                "id": f"P{number}", "kind": "alert within horizon", "window": t,
                "time": grid.start_label(t + 1), "risk": round(risk, 3),
                "horizon": grid.duration(horizon),
                "headline": f"{risk:.0%} risk of a new alert run within {grid.duration(horizon)}",
                "summary": f"Risk {risk:.0%} at {grid.start_label(t + 1)}. Why: {reasons}. "
                           f"Most implicated: {ranking[0]['component'] if ranking else 'unknown'}.",
                "why": [{"text": feature_text(w), "effect": w["effect"]} for w in why],
                "ranking": ranking, "graph_path": path, "evidence": evidence,
                "actions": recommend.actions(signals), "reliability": reliability,
                "outcome": "an alert run did start within the horizon" if result["target"][t]
                           else "no new alert run started (false alarm)",
                "correct": bool(result["target"][t])})
        return out

    def _vm_predictions(self, state: AnalysisState) -> list[dict[str, Any]]:
        from ..artifacts import load_json

        result = load_json(state.processed / "vm_risk.json")
        vms = state.workspace["vms"]
        model = result["model"]
        labelled_total = len(state.workspace["labelled"])
        out = []
        for number, row in enumerate((r for r in result["rows"] if r["alarm"]), 1):
            vm = vms[row["instance"]]
            alarm_time = row["claim_time"] + row["alarm_at_s"]
            # only lines that existed when the alarm fired
            seen = sorted((line for line in vm.lines if line[1] <= alarm_time), key=lambda r: r[1])
            picked = [seen[0], seen[-1]] if len(seen) > 1 else seen
            evidence = [{"ref": ref(vm.source_file, n), "text": m} for n, _, m in picked]
            missing = row["rule"].startswith("no 'VM Started'")
            why = [{"text": (f"{row['alarm_at_s']:.1f} s after the claim: {row['rule']} (normal "
                             f"median {model['median_start' if missing else 'median_build']:.1f} s, "
                             f"limit {model['limit_start' if missing else 'limit_build']:.1f} s)"),
                    "effect": row["probability"]}]
            step = "image to hypervisor start" if missing else "slow build"
            built = row["build_s"]
            outcome = ("build never completed" if built is None else
                       f"build took {built:.1f} s, " + ("over" if row["exceeded"] else "within")
                       + f" the {model['limit_build']:.1f} s limit")
            out.append({
                "id": f"P{number}", "kind": "slow VM build", "window": row["window"],
                "instance": row["instance"], "time": str(pd.Timestamp(int(alarm_time), unit="s")),
                "risk": row["probability"], "horizon": f"before {model['limit_build']:.1f} s",
                "headline": (f"VM {row['instance'][:8]} likely to exceed the build limit"
                             if row["probability"] >= 0.5 else
                             f"VM {row['instance'][:8]} is late to start; its build may exceed "
                             "the limit"),
                "summary": f"VM {row['instance'][:8]}: {why[0]['text']}.",
                "why": why, "ranking": [], "evidence": evidence,
                "graph_path": [f"VM {row['instance'][:8]}", step, "nova-compute"],
                "actions": recommend.actions([step, "nova-compute", "neutron vif"]),
                "outcome": outcome, "correct": bool(row["exceeded"]),
                "reliability": vm_caveat(labelled_total),
                "labelled": row["labelled"]})
        return out
