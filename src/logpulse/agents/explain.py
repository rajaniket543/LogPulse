"""Explanations for predictions: why, evidence and graph path, with every citation checked."""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from .. import evidence_graph, predict, risk as levels
from ..artifacts import events_path, load_json, ref
from ..evidence import fetch_raw_lines
from ..insights import vm_caveat
from ..io import iter_events
from ..state import AnalysisState
from .rootcause import raw_root, template_texts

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


def check_citations(state: AnalysisState, predictions: list[dict[str, Any]]) -> tuple[int, int]:
    """Attach raw lines, then drop any citation that does not match its parsed event."""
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
    for p in predictions:
        p["evidence"] = [e for e in p["evidence"] if e["ref"] not in failed]
        for e in p["evidence"]:
            e["text"] = e["text"] or known[e["ref"]]
        if p["kind"] == "alert within horizon" and p["graph_path"] and p["evidence"]:
            p["graph_path"][0] = str(known[p["evidence"][0]["ref"]])[:70]
    return len(cited), sum(e["ref"] in failed for e in cited)


def window_predictions(state: AnalysisState) -> list[dict[str, Any]]:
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
            "probability": round(risk, 3), "calibrated": True,
            "level": levels.level_of(risk, ws["level_thresholds"]),
            "ranking": ranking, "graph_path": path, "evidence": evidence,
            "reliability": reliability, "signals": [s for s in signals if s],
            "outcome": "an alert run did start within the horizon" if result["target"][t]
                       else "no new alert run started (false alarm)",
            "correct": bool(result["target"][t])})
    return out

def vm_predictions(state: AnalysisState) -> list[dict[str, Any]]:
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
            "probability": row["probability"], "calibrated": True, "level": row["level"],
            "stalled_after_s": row["alarm_at_s"],
            "stalled_limit_s": round(model["limit_start" if missing else "limit_build"], 2),
            "headline": (f"VM {row['instance'][:8]} likely to exceed the build limit"
                         if row["probability"] >= 0.5 else
                         f"VM {row['instance'][:8]} is late to start; its build may exceed "
                         "the limit"),
            "summary": f"VM {row['instance'][:8]}: {why[0]['text']}.",
            "why": why, "ranking": [], "evidence": evidence,
            "graph_path": [f"VM {row['instance'][:8]}", step, "nova-compute"],
            "outcome": outcome, "correct": bool(row["exceeded"]),
            "reliability": vm_caveat(labelled_total),
            "labelled": row["labelled"]})
    return out


def pattern_predictions(state: AnalysisState) -> list[dict[str, Any]]:
    """Unlabelled data: one entry where a risk pattern starts. No probability is claimed."""
    ws = state.workspace
    values, bounds, grid = ws["pattern_values"], ws["pattern_limits"], ws["grid"]
    templates = ws["parts"]["templates"]
    hot = (values > pd.Series(bounds)).any(axis=1).to_numpy()
    starts = [i for i in np.flatnonzero(hot) if i == 0 or not hot[i - 1]][-20:]
    out = []
    for number, t in enumerate(starts, 1):
        t = int(t)
        active = levels.active(values, bounds, t)
        seen = templates[(templates["window"] <= t) & (templates["window"] > t - levels.SPAN)]
        chosen = seen.sort_values(["errors", "events"], ascending=False).drop_duplicates(
            "template_id").head(3)
        names = ", ".join(p["label"] for p in active)
        out.append({
            "id": f"P{number}", "kind": "risk pattern", "window": t, "time": grid.start_label(t + 1),
            "risk": None, "probability": None, "calibrated": False,
            "level": "High" if len(active) > 1 else "Medium", "horizon": "not estimated",
            "headline": f"Risk pattern: {names}", "summary": f"Pattern active: {names}.",
            "why": [{"text": f"{p['label']}: {p['value']:g} (training limit {p['limit']:g})",
                     "effect": 0} for p in active],
            "ranking": [], "graph_path": [names],
            "evidence": [{"ref": ref(r.source_file, r.line_no), "text": ""}
                         for r in chosen.itertuples()],
            "outcome": "unknown: this dataset has no labels", "correct": False,
            "reliability": "Not measured: no labels to check against."})
    return out
