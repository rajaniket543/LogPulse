"""Per-dataset report and the cross-dataset Day 1 summary."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any, Optional

from . import mdhtml

CANDIDATE_NOTE = "candidates, not proven prediction; prediction and validation are Day 2"

DESCRIPTIONS = {
    "HDFS_v1": "Hadoop Distributed File System block operations from a large cloud cluster.",
    "HDFS_v2": "HDFS name-node and data-node daemon logs from a lab cluster.",
    "HDFS_v3": "Instrumented HDFS traces (TraceBench) with injected faults.",
    "Hadoop": "MapReduce application logs, with some jobs run under injected failures.",
    "Spark": "Spark executor and driver logs.",
    "Zookeeper": "ZooKeeper coordination service ensemble logs.",
    "OpenStack": "OpenStack Nova cloud controller logs (the full download includes injected VM anomalies).",
    "BGL": "BlueGene/L supercomputer RAS events with alert tags.",
    "HPC": "High-performance cluster node state events.",
    "Thunderbird": "Thunderbird supercomputer syslog with alert tags.",
    "Windows": "Windows Component Based Servicing (CBS) logs.",
    "Linux": "Linux server syslog.",
    "Mac": "macOS system log from a personal machine.",
    "Android_v1": "Android framework logcat.",
    "Android_v2": "Android framework logcat (larger collection).",
    "HealthApp": "Mobile health application logs.",
    "Apache": "Apache web server error log.",
    "OpenSSH": "OpenSSH server authentication log.",
    "Proxifier": "Proxifier network proxy client log.",
}
TAG_HELP = {
    "burst": "short, sharp anomaly episodes",
    "trend": "gradual rises, some preceding anomalies",
    "root-cause": "anomalies spanning several components, suited to correlation",
    "long-span": "covers more than 30 days, suited to seasonality and drift",
    "steady": "no notable behaviour found in the analysed slice",
}


def scenario_tags(anomalies: list[dict], warnings: list[dict], span_seconds: Optional[float]) -> list[str]:
    """Tags derived from what was actually found, most prominent first."""
    tags = []
    if any(a["length"] <= 3 and a["max_z"] >= 5 for a in anomalies):
        tags.append("burst")
    if any(w["next_anomaly_start"] is not None for w in warnings) or any(
            a["length"] >= 10 for a in anomalies):
        tags.append("trend")
    if any(len(a.get("evidence", {}).get("components", [])) >= 3 for a in anomalies):
        tags.append("root-cause")
    if span_seconds and span_seconds > 30 * 86400:
        tags.append("long-span")
    return tags or ["steady"]


def _cell(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def table(header: list[str], rows: list[list[Any]]) -> list[str]:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(_cell(v) for v in row) + " |" for row in rows]
    return out


def _num(value: Any, digits: int = 2) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def _evidence_block(item: dict[str, Any]) -> list[str]:
    ev = item.get("evidence")
    if not ev:
        return ["(evidence omitted for lower-ranked item)"]
    shown = [f"{name}: baseline {m['baseline']:g}, observed {m['observed_max']:g}"
             for name, m in ev["metrics"].items() if m["observed_max"] > m["baseline"]]
    out = [f"- Window: {ev['window']['start']} to {ev['window']['end']}",
           f"- Above baseline: {'; '.join(shown) or 'none'}",
           f"- Components: {', '.join(ev['components']) or 'not available'}",
           "- Top contributing templates:"]
    out += [f"- T{t['template_id']} x{t['count']}: `{t['template'].replace('`', chr(39))}`"
            for t in ev["top_templates"]]
    out.append("")
    out.append("```")
    out += [f"[{ln['id']}] {ln['source_file']}:{ln['line_no']}  {ln['text'].replace('```', '')}"
            for ln in ev["lines"]]
    out.append("```")
    return out


def write_trace(folder: Path, dataset: str, trace: list[dict[str, str]]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    lines = [f"# Day 1 pipeline trace: {dataset}", ""]
    lines += table(["#", "step", "decision", "reason"],
                   [[i, t["step"], t["decision"], t["reason"]] for i, t in enumerate(trace, 1)])
    (folder / "pipeline_trace.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (folder / "pipeline_trace.json").write_text(json.dumps(trace, indent=1), encoding="utf-8")


def result_rows(ev: dict[str, Any]) -> list[list[str]]:
    """Detector next to the trivial baselines."""
    rows = [("LogPulse", ev["test"]), ("flag everything", ev["baselines"]["flag_everything"]),
            ("random, same flag rate", ev["baselines"]["random_same_rate"])]
    return [[name, _num(r["precision"], 3), _num(r["recall"], 3), _num(r["f1"], 3),
             _num(r["false_alarm_rate"], 3)] for name, r in rows]


def _validation(ev: dict[str, Any]) -> list[str]:
    if ev.get("mode") == "labeled":
        w, test = ev["windows"], ev["test"]
        how = (f"thresholds tuned on fit data (fit F1 {ev['train_f1']:.3f})" if ev["tuned"]
               else "thresholds NOT tuned (no positive labels in the fit data)")
        params = ev["params"]
        out = [f"Split: {ev['split']}.", "",
               f"{w['fit']:,} fit windows; {w['test']:,} test windows, {w['test_positive']:,} "
               f"positive. {how}: z>{params['z_threshold']:g}, k={params['consecutive_k']}, "
               f"min events {params['min_events']}.", ""]
        out += table(["method (held-out windows)", "precision", "recall", "F1", "false-alarm rate"],
                     result_rows(ev))
        out += ["", f"Confusion: TP {test['tp']}, FP {test['fp']}, FN {test['fn']}, "
                    f"TN {test['tn']}. Baseline rows are expected values.", "",
                "Recall by how many positive lines a window holds: " + "; ".join(
                    f"{name}: {v['detected']}/{v['windows']}"
                    for name, v in ev["recall_by_size"].items()) + "."]
        inc = ev["incidents"]
        out += ["", f"Detection (z-score/EWMA): {inc['detected']} of {inc['positive_runs']} "
                    "runs of positive windows were flagged"
                    + ("" if inc["median_delay_windows"] is None
                       else f", median delay {inc['median_delay_windows']:g} window(s)") + "."]
        early = ev["early_warning"]
        out += ["", f"Trend-based early warning (separate from detection): "
                    f"{early['trend_warnings_in_test']} warnings in the test part; "
                    f"{early['runs_with_prior_warning']} of {early['positive_runs']} positive runs "
                    f"had one in the {early['horizon']} before (median lead "
                    f"{early['median_lead'] or 'n/a'}). {early['warnings_followed']} warnings were "
                    f"followed by a positive window; a randomly placed warning would be with "
                    f"probability {_num(early['chance_followed'])}."]
        if ev.get("k_comparison"):
            out += ["", "### Spike-versus-anomaly rule: k compared on the same held-out data", ""]
            out += table(K_HEADER, k_rows(ev["k_comparison"], params["consecutive_k"]))
            out += ["", k_cost(ev["k_comparison"], params["consecutive_k"])]
        if ev.get("note"):
            out += ["", ev["note"]]
        return out
    if ev.get("skipped"):
        return [f"Synthetic injection skipped: {ev['skipped']}."]
    burst, ramp = ev["burst"], ev["ramp"]
    return [
        "> SYNTHETIC validation: this dataset has no labels. Failures were injected into a "
        "copy of the data; these numbers do not measure accuracy on real incidents.", "",
        *table(["synthetic scenario", "detected", "timing"], [
            [f"error burst (+{burst['errors_added_per_window']}/window, "
             f"{burst['windows']} windows)", "yes" if burst["detected"] else "no",
             "n/a" if burst["delay_windows"] is None
             else f"delay {burst['delay_windows']} window(s)"],
            [f"gradual ramp ({ramp['windows']} windows) as anomaly",
             "yes" if ramp["detected_as_anomaly"] else "no",
             "n/a" if ramp["windows_before_peak_detected"] is None
             else f"{ramp['windows_before_peak_detected']} windows before peak"],
            ["gradual ramp early warning", "yes" if ramp["early_warning"] else "no",
             "n/a" if not ramp["early_warning"] else f"{ramp['early_warning_lead']} before peak"],
        ])]


def vm_rows(vm: dict[str, Any]) -> list[list[Any]]:
    rows = []
    for name, r in vm["methods"].items():
        rows.append([name, r["tp"], r["fp"], r["fn"], r["tn"], _num(r["precision"], 3),
                     _num(r["recall"], 3), _num(r["f1"], 3),
                     f"{r['false_positives_abnormal_log']} of {r['normal_vms_abnormal_log']}",
                     f"{r['false_positives_heldout_normal']} of {r['normal_vms_heldout_normal']}"])
    everything = next(iter(vm["methods"].values()))["baselines"]["flag_everything"]
    positive, total = vm["positive"], vm["vms"]
    rows.append(["flag every VM", positive, total - positive, 0, 0,
                 _num(everything["precision"], 3), _num(everything["recall"], 3),
                 _num(everything["f1"], 3), "all", "all"])
    return rows


VM_HEADER = ["method (VM level)", "TP", "FP", "FN", "TN", "precision", "recall", "F1",
             "false positives, normal VMs in abnormal log",
             "false positives, held-out normal VMs"]
K_HEADER = ["k", "z", "min events", "precision", "recall", "F1", "false-alarm rate",
            "transient spikes suppressed", "positive windows among them", "trend warnings",
            "alert runs warned", "warnings followed"]


def k_rows(comparison: list[dict[str, Any]], chosen: int) -> list[list[Any]]:
    return [[f"{r['k']}" + (" (used)" if r["k"] == chosen else ""), f"{r['z_threshold']:g}",
             r["min_events"], _num(r["precision"], 3), _num(r["recall"], 3), _num(r["f1"], 3),
             _num(r["false_alarm_rate"], 3), r["spikes_suppressed"],
             r["suppressed_windows_that_were_positive"],
             r["early_warning"]["trend_warnings_in_test"],
             f"{r['early_warning']['runs_with_prior_warning']} of {r['early_warning']['positive_runs']}",
             f"{r['early_warning']['warnings_followed']} of "
             f"{r['early_warning']['trend_warnings_in_test']}"] for r in comparison]


def k_cost(comparison: list[dict[str, Any]], chosen: int) -> str:
    by_k = {r["k"]: r for r in comparison}
    return (f"Keeping the spike rule (k={chosen}) changes held-out F1 by "
            f"{by_k[chosen]['f1'] - by_k[1]['f1']:+.3f} against k=1 "
            f"({by_k[1]['f1']:.3f} to {by_k[chosen]['f1']:.3f}).")


def vm_section(s: dict[str, Any]) -> list[str]:
    vm, life = s["evaluation"].get("vm"), s.get("lifecycle")
    out: list[str] = []
    if vm:
        out += ["## VM-level results (primary OpenStack result)", "",
                f"{vm['vms']} held-out VMs, {vm['positive']} listed in anomaly_labels.txt. A VM is "
                "flagged by the window detector if an anomaly episode overlaps its lifetime, and "
                "by lifecycle timing if any phase exceeds its limit.", ""]
        out += table(VM_HEADER, vm_rows(vm))
        out += ["", f"Lifecycle limits also flag {vm['fit_flagged_by_lifecycle']} of "
                    f"{vm['fit_vms']} fit VMs (in-sample).", ""]
    if life:
        out += ["## VM lifecycle timing", "", f"> {life['caveat']}", "",
                f"Limit per phase = p{life['percentile']:g} of normal fit VMs.", ""]
        out += table(["phase", "normal VMs", "median s", "limit s", "max s"], [
            [p, f"{v['n']:,}", f"{v['median']:.2f}", f"{v['limit']:.2f}", f"{v['max']:.2f}"]
            for p, v in life["limits"].items()])
        shown = [f for f in life["flagged"] if f["labelled"]] + [
            f for f in life["flagged"] if not f["labelled"]][:2]
        out += ["", f"{life['flagged_total_held_out']} held-out VMs exceed a limit. All are in "
                    "`vm_lifecycle.json`.", ""]
        for item in shown:
            over = "; ".join(f"{p} {v[0]} s (limit {v[1]} s)" for p, v in item["exceeded"].items())
            out += [f"### VM {item['instance']} ({'listed' if item['labelled'] else 'not listed'})",
                    "", f"- {item['source_file']}: {over}", "", "```"]
            out += [f"{item['source_file']}:{e['line_no']}  +{e['after_s']:6.2f} s  {e['message']}"
                    for e in item["timeline"] if _key_event_of_lifecycle(e["message"])]
            out += ["```", ""]
    return out


def _key_event_of_lifecycle(message: str) -> bool:
    return any(text in message for text in (
        "Attempting claim", "VM Started", "VM Resumed", "spawned successfully",
        "seconds to build", "Terminating instance", "destroyed successfully",
        "seconds to destroy", "to deallocate network"))


def candidate_signals(reports_dir: Path, dataset: Optional[str] = None) -> list[str]:
    """Hand-picked, hand-verified examples kept in reports/candidate_signals.md."""
    path = reports_dir / "candidate_signals.md"
    if not path.is_file():
        return []
    rows = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.startswith("- ")]
    return [ln for ln in rows if dataset is None or ln.startswith(f"- **{dataset}")]


def category_counts(anomalies: list[dict[str, Any]]) -> dict[str, int]:
    names = ["error spike", "response-time increase", "resource-pressure (proxy)",
             "volume/novelty change"]
    found = Counter(a["category"] for a in anomalies)
    return {name: found[name] for name in names}


def write_metrics(folder: Path, s: dict[str, Any]) -> None:
    """Small, curated, git-tracked numbers for one dataset."""
    keys = ["dataset", "schema_version", "grid", "time_range", "levels", "components",
            "n_components", "trends", "transient_spikes", "evaluation", "runtime", "split"]
    data = {k: s[k] for k in keys}
    parse = s["parse"]
    data["parse"] = {k: parse[k] for k in (
        "lines_processed", "lines_total", "events", "parse_rate", "unparsed", "cleaning",
        "label_kind", "file_ranges")}
    data["templates"] = {k: s["templates"][k] for k in
                         ("engine", "templates", "key_event_templates", "event_types")}
    life = s.get("lifecycle")
    if life:
        data["lifecycle"] = {k: life[k] for k in
                             ("percentile", "limits", "flagged_total_held_out", "caveat")}
    data["anomalies"] = {"total": len(s["anomalies"]), "by_type": category_counts(s["anomalies"])}
    data["trend_warnings"] = len(s["warnings"])
    (folder / "metrics.json").write_text(json.dumps(data, indent=1, default=str) + "\n",
                                         encoding="utf-8")


def build_markdown(s: dict[str, Any], examples: Optional[list[str]] = None) -> str:
    parse, grid = s["parse"], s["grid"]
    out = [f"# LogPulse Day 1 report: {s['dataset']}", ""]
    if s["synthetic_data"]:
        out += ["> SYNTHETIC DATA: generated test input, not real logs.", ""]
    if s["sample_only"]:
        out += ["> SAMPLE ONLY: the input is the Loghub 2k-line excerpt, not the full dataset.", ""]
    out += [s["narrative"], "", f"Scenario tags: {', '.join(s['tags'])}", "",
            "## What the system is", "",
            DESCRIPTIONS.get(s["dataset"], "Unrecognised dataset; parsed by auto-detection."), "",
            "## Coverage", ""]
    out += table(["item", "value"], [
        ["lines processed / total", f"{parse['lines_processed']:,} / {parse['lines_total']:,} "
                                    f"({parse['coverage']:.1%})"],
        ["events", f"{parse['events']:,}"],
        ["parse rate", f"{parse['parse_rate']:.2%}"],
        ["removed by cleaning", f"{parse['cleaning']['removed_empty']:,} empty, "
                                f"{parse['cleaning']['removed_banner']:,} banner"],
        ["modified by cleaning", f"{parse['cleaning']['cleaned_control']:,} control/ANSI, "
                                 f"{parse['cleaning']['cleaned_whitespace']:,} whitespace"],
        ["levels", ", ".join(f"{k}: {v:,}" for k, v in sorted(s["levels"].items()))],
        ["top components", ", ".join(f"{k}: {v:,}" for k, v in list(s["components"].items())[:8])],
        ["unparseable lines", f"{parse['unparsed']:,} ({parse['unparsed_share']:.2%})"],
        ["continuation lines folded", f"{parse['continuation_lines']:,}"],
        ["formats", ", ".join(f"{f} ({'verified' if v else 'unverified'})"
                              for f, v in s["formats"].items())],
        ["timestamp sources", ", ".join(f"{k}: {v:,}" for k, v in parse["ts_sources"].items())],
        ["time range", f"{s['time_range'][0]} to {s['time_range'][1]}"],
        ["windows", f"{grid['n']:,} of {grid['window']}"],
        ["templates", f"{s['templates']['templates']:,} ({s['templates']['engine']})"],
        ["components", f"{s['n_components']:,}"],
        ["labels", parse["label_note"] or parse["label_kind"]],
        ["runtime / peak memory", f"{s['runtime']['seconds']:,} s / "
                                  f"{s['runtime']['peak_memory_mb']:,} MB"],
    ])
    out += ["", "### Files", ""]
    out += table(["file", "lines", "first event", "last event"], [
        [f["file"], f"{f['lines']:,}", *parse["file_ranges"].get(f["file"], ["not read"] * 2)]
        for f in s["profile"]["files"]])
    latency = s["templates"]["latency"]
    out += ["", "## Event types", "",
            "Counts of events by type. `resource_pressure` is a log keyword proxy for CPU/memory/"
            "disk trouble, not a measurement."
            + (" `slow_request` means slower than the p95 of the same endpoint on fit data."
               if latency["overall"] else " No latency values, so no slow requests."), ""]
    out += table(["event type", "count"], [[k, f"{v:,}"] for k, v in
                                           s["templates"]["event_types"].items()])
    if latency["by_endpoint"]:
        out += ["", "## Latency baselines per endpoint (fit data)", ""]
        busiest = sorted(latency["by_endpoint"].items(), key=lambda kv: -kv[1][2])[:10]
        out += table(["endpoint", "requests", "median ms", "p95 ms"],
                     [[name or "(other)", f"{v[2]:,}", f"{v[0]:.1f}", f"{v[1]:.1f}"]
                      for name, v in busiest])
    out += ["", "## Key events", "",
            "Templates containing failure keywords, most frequent first.", ""]
    out += table(["template", "count", "error share", "first seen", "text"], [
        [f"T{t['template_id']}", f"{t['count']:,}", f"{t['error_share']:.0%}", t["first_seen"],
         t["template"][:120]] for t in s["key_templates"]]) if s["key_templates"] else ["None found."]
    out += ["", "## Baselines and trends", "",
            "All signals are **log-derived proxies**; no CPU, memory or request metrics are "
            "available.", ""]
    out += table(["signal", "median per window", "first quarter mean", "last quarter mean"], [
        [name, _num(v["median"], 3), _num(v["first_quarter"], 3), _num(v["last_quarter"], 3)]
        for name, v in s["trends"].items()])
    out += [""]
    for title, path in s["charts"].items():
        out += [f"![{title}]({path})", ""]
    out += ["## Anomalies", "",
            f"{len(s['anomalies']):,} anomaly episode(s); {s['transient_spikes']:,} transient "
            "spike(s) not counted. Confidence is a heuristic score, not a probability.", ""]
    counts = category_counts(s["anomalies"])
    out += table(["type", "episodes"], [[k, f"{v:,}"] for k, v in counts.items()]) + [""]
    for category, total in counts.items():
        if not total:
            continue
        shown = [a for a in s["anomalies"] if a["category"] == category and a.get("evidence")][:3]
        out += [f"### {category}: strongest {len(shown)} of {total:,}", ""]
        for a in shown:
            out += [f"#### {a['evidence']['window']['start']}: {a['severity']} (confidence "
                    f"{a['confidence']:.2f}), driven by {a['driver']}", "",
                    f"Signals: {', '.join(a['groups'])}; {a['length']} window(s); "
                    f"IsolationForest agrees: {'yes' if a['iforest'] else 'no'}.", ""]
            out += _evidence_block(a) + [""]
    out += ["All episodes are in `anomalies.json`.", ""]
    if s["spike_examples"]:
        out += ["## Strongest transient spikes (not counted as anomalies)", "",
                "One window, one signal group, then back to baseline.", ""]
        for spike in s["spike_examples"]:
            out += [f"### {spike['evidence']['window']['start']}: {spike['category']}, driven by "
                    f"{spike['driver']}", ""] + _evidence_block(spike) + [""]
    if examples:
        out += ["## Candidate early signals", "", f"These are {CANDIDATE_NOTE}.", ""]
        out += examples + [""]
    out += ["## Early warnings", "",
            f"{len(s['warnings'])} rising-trend warning(s). Trends are tested on many windows, "
            "so some are expected by chance.", ""]
    for i, w in enumerate(s["warnings"][:5], 1):
        lead = ("no anomaly followed" if w["lead_windows"] is None
                else f"lead time to next anomaly: {w['lead']}")
        out += [f"### W{i}: rising {', '.join(w['metrics'])} ({lead})", ""]
        out += _evidence_block(w) + [""]
    out += ["## Affected components", ""]
    out += table(["component", "anomaly episodes involved"],
                 [[c, n] for c, n in s["affected_components"]]) if s["affected_components"] \
        else ["No component was implicated."]
    out += [""] + vm_section(s)
    out += ["## Validation (window level)", ""] + _validation(s["evaluation"])
    out += ["", "## Limitations", ""] + [f"- {item}" for item in s["limitations"]]
    out += ["", "## Inputs for Day 2", ""] + [f"- `{p}`" for p in s["day2_inputs"]]
    return "\n".join(out) + "\n"


def write_report(folder: Path, summary: dict[str, Any]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    markdown = build_markdown(summary, candidate_signals(folder.parent, summary["dataset"]))
    (folder / "report.md").write_text(markdown, encoding="utf-8")
    (folder / "report.html").write_text(
        mdhtml.convert(markdown, f"LogPulse {summary['dataset']}"), encoding="utf-8")
    (folder / "summary.json").write_text(json.dumps(summary, indent=1, default=str),
                                         encoding="utf-8")


def _result(ev: dict[str, Any]) -> str:
    if ev.get("mode") == "labeled":
        t = ev["test"]
        everything = ev["baselines"]["flag_everything"]["f1"]
        return (f"held-out F1 {_num(t['f1'])} (P {_num(t['precision'])}, R {_num(t['recall'])}); "
                f"flag-all F1 {_num(everything)}")
    if ev.get("skipped"):
        return "synthetic: skipped"
    burst, ramp = ev["burst"], ev["ramp"]
    warned = f"warned {ramp['early_warning_lead']} early" if ramp["early_warning"] else "no early warning"
    return f"synthetic: burst {'detected' if burst['detected'] else 'missed'}, ramp {warned}"


def build_day1(summaries: list[dict[str, Any]], missing: list[str],
               examples: Optional[list[str]] = None) -> str:
    out = ["# LogPulse Day 1 summary", ""]
    if any(s["synthetic_data"] for s in summaries):
        out += ["> Contains SYNTHETIC DATA results (generated test input, not real logs).", ""]
    out += ["## Datasets", ""]
    out += table(["dataset", "lines processed / total", "parse rate", "time range", "templates",
                  "anomalies", "trend warnings", "runtime", "peak memory"], [
        [s["dataset"], f"{s['parse']['lines_processed']:,} / {s['parse']['lines_total']:,}",
         f"{s['parse']['parse_rate']:.3%}", f"{s['time_range'][0]} to {s['time_range'][1]}",
         f"{s['templates']['templates']:,}", f"{len(s['anomalies']):,}", len(s["warnings"]),
         f"{s['runtime']['seconds']:,} s", f"{s['runtime']['peak_memory_mb']:,} MB"]
        for s in summaries])
    for s in summaries:
        if s["evaluation"].get("vm"):
            vm = s["evaluation"]["vm"]
            out += ["", f"## {s['dataset']}: VM-level results (primary)", "",
                    f"{vm['vms']} held-out VMs, {vm['positive']} labelled.", ""]
            out += table(VM_HEADER, vm_rows(vm))
            out += ["", f"> {s['lifecycle']['caveat']}"]
    for s in summaries:
        ev = s["evaluation"]
        if ev.get("k_comparison"):
            out += ["", f"## {s['dataset']}: spike rule, k compared (held-out windows)", ""]
            out += table(K_HEADER, k_rows(ev["k_comparison"], ev["params"]["consecutive_k"]))
            out += ["", k_cost(ev["k_comparison"], ev["params"]["consecutive_k"])]
    out += ["", "## Held-out results (window level)", ""]
    rows = []
    for s in summaries:
        ev = s["evaluation"]
        if ev.get("mode") == "labeled":
            rows += [[s["dataset"], *row] for row in result_rows(ev)]
        else:
            out += [f"- {s['dataset']}: {_result(ev)}"]
    if rows:
        out += table(["dataset", "method", "precision", "recall", "F1", "false-alarm rate"], rows)
    if missing:
        out += ["", f"Not analysed (no data found): {', '.join(missing)}."]

    out += ["", "## Checkpoint", "", "### 1. How we explored the logs", "",
            "- Streamed each dataset, detected its format from content and parsed it into one "
            "event schema.",
            "- Grouped messages into templates and counted errors, warnings, restarts, timeouts, "
            "slow requests, resource-pressure keywords and new templates per time window.",
            "- Compared each window with a baseline learned on fit data only (median/MAD, EWMA, "
            "IsolationForest) and scored against labels on held-out data.",
            "- All signals are log-derived proxies, not infrastructure metrics.", "",
            "### 2. What key patterns we found", ""]
    for s in summaries:
        levels = s["levels"]
        bad = levels.get("ERROR", 0) + levels.get("FATAL", 0)
        kinds = ", ".join(f"{v:,} {k}" for k, v in category_counts(s["anomalies"]).items() if v)
        text = (f"- **{s['dataset']}**: {bad:,} ERROR/FATAL events "
                f"({bad / max(1, sum(levels.values())):.2%}); anomalies: {kinds or 'none'}")
        if s["key_templates"]:
            top = s["key_templates"][0]
            text += f"; most frequent failure template `{top['template'][:90]}` ({top['count']:,}x)"
        out.append(text)
    out += ["", "### 3. What early signals indicate risk", ""]
    for s in summaries:
        ev = s["evaluation"]
        if ev.get("mode") != "labeled":
            continue
        early = ev["early_warning"]
        out.append(
            f"- **{s['dataset']}** trend warnings (held-out): {early['trend_warnings_in_test']} "
            f"raised; {early['runs_with_prior_warning']} of {early['positive_runs']} positive runs "
            f"warned in advance (median lead {early['median_lead'] or 'n/a'}); followed "
            f"{early['warnings_followed']}/{early['trend_warnings_in_test']} vs chance "
            f"{_num(early['chance_followed'])}")

    out += ["", "### Candidate early signals", "", f"These are {CANDIDATE_NOTE}.", ""]
    out += examples or ["None recorded."]
    return "\n".join(out) + "\n"


def write_day1(reports_dir: Path, missing: list[str]) -> Optional[Path]:
    """Rebuild the cross-dataset summary from every dataset report present."""
    summaries = [json.loads(p.read_text(encoding="utf-8"))
                 for p in sorted(reports_dir.glob("*/summary.json"))
                 if p.parent.name != "synthetic_demo"]
    if not summaries:
        return None
    markdown = build_day1(summaries, [m for m in missing
                                      if m not in {s["dataset"] for s in summaries}],
                          candidate_signals(reports_dir))
    path = reports_dir / "day1_summary.md"
    path.write_text(markdown, encoding="utf-8")
    path.with_suffix(".html").write_text(mdhtml.convert(markdown, "LogPulse Day 1"),
                                         encoding="utf-8")
    return path
