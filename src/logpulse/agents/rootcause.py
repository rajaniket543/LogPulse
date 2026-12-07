"""Correlation and Root Cause Agent."""
from __future__ import annotations

from collections import Counter
from typing import Any, Optional

import numpy as np
import pandas as pd

from .. import aggregate, evidence_graph, lifecycle
from ..artifacts import events_path, load_grid, load_windows, save_json, summary_of
from ..config import Config
from ..discover import discover
from ..evaluate_labeled import split_masks
from ..evidence import fetch_raw_lines
from ..labels import load_labeler
from ..split import Split
from ..state import AnalysisState, RootCauseResult
from .base import Agent

GRAPHS = 30  # incidents that get a full graph


def raw_root(state: AnalysisState):
    found = discover(state.raw_dir).get(state.dataset)
    return found.path if found else None


def split_of(summary: dict[str, Any]) -> Split:
    data = dict(summary["split"])
    data["fit_files"] = tuple(data.get("fit_files", ()))
    return Split(**data)


def template_texts(state: AnalysisState) -> dict[int, str]:
    table = pd.read_csv(state.processed / "templates.csv", keep_default_na=False)
    return dict(zip(table["template_id"], table["template"]))


def alert_truth(components: pd.DataFrame, first: int, last: int) -> Optional[str]:
    """Component with the most alert lines in the incident (evaluation only)."""
    inside = components[(components["window"] >= first) & (components["window"] <= last)]
    alerts = inside.groupby("component")["alerts"].sum()
    return None if alerts.sum() == 0 else str(alerts.idxmax())


def validate_windows(components: pd.DataFrame, incidents: list[dict[str, Any]],
                     majority: str) -> dict[str, Any]:
    """How often the top-ranked component is the one carrying most alert lines."""
    counts: Counter = Counter()
    for item in incidents:
        truth = alert_truth(components, item["window"], item["last_window"])
        if truth is None or not item["ranking"]:
            counts["without_alerts"] += 1
            continue
        names = [r["component"] for r in item["ranking"]]
        seen = components[(components["window"] > item["window"] - evidence_graph.LOOKBACK)
                          & (components["window"] <= item["window"])]
        most = seen.groupby("component")["errors"].sum()
        counts["with_alerts"] += 1
        counts["top1"] += names[0] == truth
        counts["top2"] += truth in names[:2]
        counts["most_errors_baseline"] += bool(len(most)) and str(most.idxmax()) == truth
        counts["majority_baseline"] += majority == truth
    return {k: int(counts[k]) for k in ("with_alerts", "without_alerts", "top1", "top2",
                                        "most_errors_baseline", "majority_baseline")} | {
        "majority_component": majority}


class RootCauseAgent(Agent):
    name = "Correlation and Root Cause Agent"
    role = "Build the evidence graph and rank likely originating services for each incident."
    tools = {"aggregate": aggregate.aggregate, "rank": evidence_graph.rank,
             "incident_graph": evidence_graph.incident_graph, "vm_graph": evidence_graph.vm_graph}

    def work(self, state: AnalysisState) -> None:
        summary = summary_of(state.reports)
        windows = load_windows(state.processed)
        grid = load_grid(summary, windows)
        parts = aggregate.aggregate(events_path(state.processed), grid)
        aggregate.save(parts, state.processed)
        components = parts["components"]
        fit = split_masks(windows)[0]
        usual = evidence_graph.usual_levels(components, fit)
        self.log(state, f"aggregated {len(components):,} window-component rows",
                 "ranking and prediction work from compact aggregates, not raw events",
                 "aggregate.aggregate")

        episodes = summary["anomalies"] or summary["spike_examples"]
        kind = "anomaly" if summary["anomalies"] else "transient spike"
        incidents = []
        for number, e in enumerate(episodes, 1):
            incidents.append({
                "id": f"{'A' if kind == 'anomaly' else 'S'}{number}", "kind": kind,
                "window": int(e["start"]), "last_window": int(e["end"]),
                "time": grid.start_label(e["start"]), "title": f"{kind}: {e['category']}",
                "severity": e["severity"],
                "ranking": evidence_graph.rank(components, int(e["start"]), usual)})
        majority = max(usual, key=usual.get) if usual else ""
        validation: dict[str, Any] = {}
        if state.detection.kind == "window_labels":
            held = split_masks(windows)[1]
            for key, chosen in (("windows", incidents),
                                ("windows_fit", [i for i in incidents if fit[i["window"]]]),
                                ("windows_test", [i for i in incidents if held[i["window"]]])):
                validation[key] = validate_windows(components, chosen, majority)
        self.log(state, f"ranked components for {len(incidents)} incidents",
                 f"using only the {evidence_graph.LOOKBACK} windows ending at each incident's "
                 "first window", "evidence_graph.rank")

        texts = template_texts(state)
        root = raw_root(state)
        wanted: dict[str, set[int]] = {}
        templates = parts["templates"]
        for item in incidents[:GRAPHS]:
            window = templates[(templates["window"] <= item["window"])
                               & (templates["window"] > item["window"] - evidence_graph.LOOKBACK)]
            names = [r["component"] for r in item["ranking"][:4]]
            for row in window[window["component"].isin(names)].itertuples():
                wanted.setdefault(row.source_file, set()).add(int(row.line_no))

        vm_items, vms = self._vm_incidents(state, summary, wanted)
        lines = fetch_raw_lines(root, wanted) if root else {}
        for item in incidents[:GRAPHS]:
            item["graph"] = evidence_graph.incident_graph(
                parts, item["window"], item["ranking"], texts, lines, item["title"])
        for item in vm_items:
            item["graph"] = evidence_graph.vm_graph(vms[item["instance"]], item["ranking"], lines)
        if vm_items:
            listed = [i for i in vm_items if i["labelled"]]
            steps = Counter(i["ranking"][0]["step"] for i in listed if i["ranking"])
            validation["vms"] = {
                "listed_vms": len(listed), "slowest_step_counts": dict(steps),
                "note": "qualitative: the labels name the VMs but not which service caused it"}
            self.log(state, f"slowest step of the listed VMs: {dict(steps)}",
                     "compared each lifecycle step with normal fit VMs",
                     "evidence_graph.rank_vm")
        save_json(state.processed / "rootcause.json",
                  {"incidents": incidents, "vm_incidents": vm_items, "validation": validation,
                   "lookback_windows": evidence_graph.LOOKBACK})
        state.workspace.update(parts=parts, usual=usual, grid=grid, windows=windows)
        state.rootcause = RootCauseResult(len(incidents) + len(vm_items), validation)
        graphs = min(GRAPHS, len(incidents)) + len(vm_items)
        self.log(state, f"built {graphs} evidence graphs with cited lines",
                 "strongest incidents and every VM over a limit", "evidence_graph.incident_graph")

    def _vm_incidents(self, state: AnalysisState, summary: dict[str, Any],
                      wanted: dict[str, set[int]]):
        if not summary.get("lifecycle"):
            return [], {}
        vms = lifecycle.read_vms(events_path(state.processed), Config())
        split = split_of(summary)
        first = np.array([vm.first for vm in vms.values()])
        fit = split.is_fit(pd.Series([vm.source_file for vm in vms.values()]), first)
        fit_ids = {vm.instance for vm, flag in zip(vms.values(), fit) if flag}
        baselines = evidence_graph.step_baselines([vms[i] for i in fit_ids],
                                                  Config().lifecycle_percentile)
        found = discover(state.raw_dir).get(state.dataset)
        labelled = load_labeler(found).instances if found else {
            f["instance"] for f in summary["lifecycle"]["flagged"] if f["labelled"]}
        items = []
        for number, flagged in enumerate(summary["lifecycle"]["flagged"], 1):
            vm = vms[flagged["instance"]]
            for line_no, _, _ in vm.lines:
                wanted.setdefault(vm.source_file, set()).add(int(line_no))
            items.append({"id": f"V{number}", "kind": "slow VM", "instance": vm.instance,
                          "source_file": vm.source_file, "labelled": flagged["labelled"],
                          "title": f"VM {vm.instance[:8]} over lifecycle limit",
                          "time": flagged["start"],
                          "ranking": evidence_graph.rank_vm(vm, baselines)})
        state.workspace.update(vms=vms, fit_ids=fit_ids, labelled=labelled,
                               step_baselines=baselines)
        return items, vms
