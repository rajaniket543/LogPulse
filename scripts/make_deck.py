"""`make deck`: presentation (md + pptx), RESULTS.md and DEMO_SCRIPT.md from the run artifacts.

Every number and verdict is read from the artifacts of the last analysis.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import sys

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from logpulse import advisor, insights  # noqa: E402
DOCS, SHOTS = ROOT / "docs", ROOT / "docs" / "screenshots"
BLUE, ORANGE, INK = RGBColor(0x00, 0x72, 0xB2), RGBColor(0xE6, 0x9F, 0x00), RGBColor(0x19, 0x19, 0x19)
WHITE, GREY = RGBColor(0xFF, 0xFF, 0xFF), RGBColor(0x66, 0x66, 0x66)


def load(path: str) -> Any:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def f(value: Any, digits: int = 2) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def facts() -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, name in (("bgl", "BGL"), ("os", "OpenStack")):
        folder = f"data/processed/{name}"
        d = {"metrics": load(f"reports/{name}/metrics.json"),
             "analysis": load(f"reports/{name}/analysis.json"),
             "predictions": load(f"{folder}/predictions.json")["predictions"],
             "recommendations": load(f"{folder}/recommendations.json")["recommendations"]}
        rows = insights.capabilities(d["metrics"], d["analysis"], load(f"{folder}/query_check.json"))
        d["ratings"] = {r["capability"]: r for r in rows}
        out[key] = d
    out["example"] = advisor.top_prediction(out["os"]["predictions"])
    out["advice"] = next(r for r in out["os"]["recommendations"]
                         if r["prediction"] == out["example"]["id"])
    out["datasets"] = []
    for path in sorted((ROOT / "reports").glob("*/metrics.json")):
        metrics = load(str(path.relative_to(ROOT)))
        summary = load(f"reports/{path.parent.name}/summary.json")
        out["datasets"].append([
            path.parent.name, f"{metrics['parse']['lines_processed']:,}",
            f"{metrics['parse']['parse_rate']:.1%}",
            "verified" if all(summary["formats"].values()) else "unverified",
            "Loghub 2k sample" if summary["sample_only"] else "full dataset",
            "labelled" if metrics["parse"]["label_kind"] != "none" else "no labels"])
    return out


def grouping_row(analysis: dict) -> tuple[float, float, dict, dict]:
    e = analysis["correlation"]["evaluation"]
    return e["logpulse"]["purity"], e["time_only_baseline"]["purity"], e["logpulse"], e["time_only_baseline"]


def level_row(analysis: dict, level: str) -> dict:
    return next(r for r in analysis["levels"]["rows"]
                if r["method"].startswith("LogPulse") and r["level"] == level)


def tables(x: dict[str, Any]) -> dict[str, list[list[str]]]:
    bgl, os_ = x["bgl"]["analysis"], x["os"]["analysis"]
    ev = bgl["evaluation"]
    detection = [["Anomaly detection", "precision", "recall", "F1", "false-alarm rate"]]
    for name, row in (("BGL windows: LogPulse", ev["test"]),
                      ("BGL windows: flag everything", ev["baselines"]["flag_everything"]),
                      ("BGL windows: random", ev["baselines"]["random_same_rate"])):
        detection.append([name, f(row["precision"]), f(row["recall"]), f(row["f1"]),
                          f(row["false_alarm_rate"])])
    vms = [["OpenStack VMs", "caught", "false alarms", "missed", "precision", "recall"]]
    for name, row in os_["evaluation"]["vm"]["methods"].items():
        vms.append([name, str(row["tp"]), str(row["fp"]), str(row["fn"]), f(row["precision"]),
                    f(row["recall"])])
    correlation = [["Correlation (held-out)", "candidates", "with labelled events", "purity",
                    "labelled events covered"]]
    for label, d in (("BGL", bgl), ("OpenStack", os_)):
        _, _, ours, base = grouping_row(d)
        for name, r in (("LogPulse", ours), ("time-only baseline", base)):
            correlation.append([f"{label}: {name}", f"{r['candidates']:,}",
                                f"{r['with_labelled_events']:,}", f(r["purity"]),
                                f(r["labelled_coverage"])])
    levels = [["Risk level (held-out)", "flagged", "correct", "precision", "recall"]]
    for label, d in (("BGL", bgl), ("OpenStack", os_)):
        for r in d["levels"]["rows"]:
            levels.append([f"{label}: {r['method']}, {r['level']}", f"{r['flagged']:,}",
                           f"{r['correct']:,}", f(r["precision"]), f(r["recall"])])
    pred = bgl["prediction"]
    prediction = [["BGL prediction (test 20%)", "PR-AUC", "before calibration", "precision",
                   "recall", "F1"]]
    for name, row in pred["models"].items():
        t = row["test"]
        prediction.append([name, f(row["test_pr_auc"], 3), f(row.get("uncalibrated_test_pr_auc"), 3),
                           f(t["precision"]), f(t["recall"]), f(t["f1"])])
    for name, row in pred["baselines"].items():
        prediction.append([name, f(row["pr_auc"], 3), "", f(row["precision"]), f(row["recall"]),
                           f(row["f1"])])
    fc = [["Forecast method", "validation MAE", "test MAE", "estimates", "right within 2 h",
           "real crossings"]]
    for name, m in bgl["forecast"]["methods"].items():
        t = m["time_to_failure"]
        fc.append([name, f(m["validation_mae"], 3), f(m["test_mae"], 3), str(t["estimates"]),
                   str(t["correct_within_tolerance"]), str(t["real_crossings"])])
    root = [["Root cause, BGL", "held-out", "training period"]]
    held, train = bgl["rootcause"]["windows_test"], bgl["rootcause"]["windows_fit"]
    for label, key in (("incidents with alerts", "with_alerts"), ("LogPulse ranking, top 1", "top1"),
                       ("LogPulse ranking, top 2", "top2"),
                       ("baseline: most errors", "most_errors_baseline"),
                       (f"baseline: always {held['majority_component']}", "majority_baseline")):
        root.append([label, str(held[key]), str(train[key])])
    risk = os_["vm_risk"]
    progress = [["VM in-progress alarm", "TP", "FP", "FN", "TN", "precision"]]
    for name, key in (("predicting a build over the limit", "predicting_slow_build"),
                      ("against the listed VMs", "against_labels")):
        row = risk[key]
        progress.append([name, str(row["tp"]), str(row["fp"]), str(row["fn"]), str(row["tn"]),
                         f(row["precision"])])
    datasets = [["dataset", "lines", "parsed", "parser", "data", "labels"], *x["datasets"]]
    return {"detection": detection, "vms": vms, "correlation": correlation, "levels": levels,
            "prediction": prediction, "forecast": fc, "root": root, "progress": progress,
            "datasets": datasets}


def md_table(rows: list[list[str]]) -> str:
    out = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * len(rows[0])]
    out += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(out)


def slides(x: dict[str, Any]) -> list[dict[str, Any]]:
    bgl, os_ = x["bgl"]["analysis"], x["os"]["analysis"]
    bm, om = x["bgl"]["metrics"], x["os"]["metrics"]
    p, advice = x["example"], x["advice"]
    risk = os_["vm_risk"]
    vm = os_["evaluation"]["vm"]
    life = vm["methods"]["lifecycle timing"]
    ev = bgl["evaluation"]
    pred = bgl["prediction"]
    chosen = pred["models"][pred["chosen"]]
    os_purity, os_base, _, _ = grouping_row(os_)
    bgl_purity, bgl_base, _, _ = grouping_row(bgl)
    held = bgl["rootcause"]["windows_test"]
    weak = [k.lower() for k, v in x["bgl"]["ratings"].items() if v["rating"] == "Weak"]
    cited = bgl["citations"]["cited"] + os_["citations"]["cited"]
    return [
        {"title": "From logs to what to do next", "bullets": [
            "Systems write millions of lines; people read them after the outage.",
            "LogPulse correlates events, predicts risk, suggests actions and answers questions.",
            "Every claim opens a log line. Every result sits next to a simple baseline."],
         "notes": "Offline, log text only. 20 seconds."},
        {"title": "Eight agents, one shared state (LangGraph)", "diagram": True, "bullets": [
            "A supervisor routes them; each writes down inputs, outputs, timing and why.",
            "No agent uses an LLM to decide anything. An LLM is optional, for wording only."],
         "notes": "40 seconds."},
        {"title": "Correlate and enrich", "table": [
            ["Grouping events into incidents", "LogPulse", "time only"],
            ["OpenStack purity (held-out)", f(os_purity), f(os_base, 3)],
            ["BGL purity (held-out)", f(bgl_purity), f(bgl_base)]],
         "bullets": [
            f"Data: {bm['parse']['lines_processed']:,} BlueGene/L and "
            f"{om['parse']['lines_processed']:,} OpenStack lines, all parsed.",
            "Linked by instance, request, job and node ids; labels only score it."],
         "notes": "Strong where ids exist; on BGL barely better than time."},
        {"title": "Predict: what works and what does not", "table": [
            ["Held-out result", "LogPulse", "baseline"],
            ["OpenStack: slow VMs caught", f"{life['tp']} of {vm['positive']}, {life['fp']} false",
             f"{vm['methods']['window detector']['tp']} of {vm['positive']} by counting"],
            ["BGL anomaly detection F1", f(ev["test"]["f1"]),
             f"{f(ev['baselines']['flag_everything']['f1'])} flag all"],
            ["BGL failure prediction PR-AUC", f(chosen["test_pr_auc"], 3),
             f"{f(pred['base_rate_test'], 3)} chance"],
            ["BGL root cause, top 1", f"{held['top1']} of {held['with_alerts']}",
             f"{held['most_errors_baseline']} most-errors rule"]],
         "bullets": [f"Weak on BGL today: {', '.join(weak) or 'nothing'}."],
         "notes": "Say the failures out loud."},
        {"title": "Predict, explain, recommend", "images": [("slide_incident.png", "Incident View")],
         "bullets": [
            f"{p['headline']} ({p['level']}, {p['probability']:.0%}).",
            f"Why: {p['why'][0]['text']}.",
            f"Do: {advice['steps'][0]}", f"Afterwards: {p['outcome']}.",
            f"Median warning {risk['median_lead_s']:.1f} s before the build ended."],
         "notes": "60 seconds."},
        {"title": "Live replay and the Advisor", "images": [
            ("slide_command.png", "Command Center"), ("advisor_openstack.png", "Advisor")],
         "bullets": [], "notes": "Switch to the live dashboard here. 90 seconds."},
        {"title": "How it would run in real life", "bullets": [
            "Shippers (Fluent Bit, Filebeat) → queue (Kafka) → streaming parser and windows",
            "→ model service → webhooks (Slack, PagerDuty, Jira) → dashboard.",
            "Built: replay engine, read-only log tailer, dashboard, offline bundle.",
            "Not built: queue, webhooks, authentication, retraining, drift monitoring."],
         "notes": "20 seconds."},
        {"title": "Honest limits and next steps", "bullets": [
            insights.vm_caveat(vm["positive"]),
            "No CPU or memory metrics; 'resource pressure' is a keyword proxy.",
            "Recommendations are playbook suggestions, never executed and not verified.",
            f"{cited} cited lines checked against their events.",
            "Next: labelled incidents, host metrics, validate on unseen systems."],
         "notes": "End on what would change our mind. 30 seconds."},
    ]


def box(slide, left, top, width, height, text, fill=None, size=18, colour=INK, bold=False,
        align=PP_ALIGN.LEFT, rounded=False):
    if fill is None:
        shape = slide.shapes.add_textbox(left, top, width, height)
    else:
        shape = slide.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE, left, top, width, height)
        shape.fill.solid()
        shape.fill.fore_color.rgb = fill
        shape.line.fill.background()
    frame = shape.text_frame
    frame.word_wrap = True
    for i, line in enumerate(text if isinstance(text, list) else [text]):
        paragraph = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
        paragraph.text = line
        paragraph.alignment = align
        paragraph.space_after = Pt(8)
        paragraph.font.size = Pt(size)
        paragraph.font.color.rgb = colour
        paragraph.font.bold = bold
    return shape


def diagram(slide, top):
    names = ["Ingestion", "Parsing and Enrichment", "Anomaly Detection", "Root Cause",
             "Correlation", "Failure Prediction", "Recommend-ation", "Advisor"]
    width, gap = Inches(1.4), Inches(0.13)
    box(slide, Inches(4.9), top, Inches(3.5), Inches(0.6), "Supervisor", ORANGE, 18, INK, True,
        PP_ALIGN.CENTER, True)
    for i, name in enumerate(names):
        left = Inches(0.55) + i * (width + gap)
        box(slide, left, top + Inches(1.3), width, Inches(1.1), name, BLUE, 13, WHITE, True,
            PP_ALIGN.CENTER, True)
        slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(6.65), top + Inches(0.6),
                                   left + width // 2, top + Inches(1.3))
    box(slide, Inches(0.55), top + Inches(2.55), Inches(12), Inches(0.5),
        "Shared typed state: events → context → anomalies → incidents → risks → actions → answers",
        None, 15, GREY, False, PP_ALIGN.CENTER)


def add_table(slide, rows, top):
    shape = slide.shapes.add_table(len(rows), len(rows[0]), Inches(0.6), top, Inches(12.1),
                                   Inches(0.55 * len(rows)))
    for i, row in enumerate(rows):
        for j, value in enumerate(row):
            cell = shape.table.cell(i, j)
            cell.text = value
            cell.text_frame.paragraphs[0].font.size = Pt(16)


def build_pptx(content: list[dict[str, Any]]) -> Path:
    deck = Presentation()
    deck.slide_width, deck.slide_height = Inches(13.333), Inches(7.5)
    for number, item in enumerate(content, 1):
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        box(slide, Inches(0), Inches(0), Inches(13.333), Inches(0.14), "", BLUE)
        box(slide, Inches(0.6), Inches(0.4), Inches(11), Inches(0.8), item["title"], None, 30, INK, True)
        box(slide, Inches(11.9), Inches(0.5), Inches(0.9), Inches(0.4), f"{number}/{len(content)}",
            None, 14, GREY)
        top = Inches(1.5)
        bullets = [f"•  {b}" for b in item["bullets"]]
        images = [(SHOTS / name, caption) for name, caption in item.get("images", [])
                  if (SHOTS / name).is_file()]
        if item.get("diagram"):
            diagram(slide, top)
            box(slide, Inches(0.6), Inches(5.2), Inches(12), Inches(1.6), bullets, None, 18)
        elif "table" in item:
            add_table(slide, item["table"], top)
            below = top + Inches(0.55 * len(item["table"]) + 0.4)
            box(slide, Inches(0.6), below, Inches(12), Inches(1.4), bullets, None, 18)
        elif len(images) == 2:
            for i, (path, caption) in enumerate(images):
                left = Inches(0.5 + i * 6.3)
                slide.shapes.add_picture(str(path), left, top, width=Inches(6.0))
                box(slide, left, Inches(6.8), Inches(6), Inches(0.4), caption, None, 14, GREY)
        elif images:
            box(slide, Inches(0.6), top, Inches(6.0), Inches(5.5), bullets, None, 18)
            slide.shapes.add_picture(str(images[0][0]), Inches(6.8), top, width=Inches(6.2))
        else:
            box(slide, Inches(0.6), top, Inches(12), Inches(5.2), bullets, None, 22)
        slide.notes_slide.notes_text_frame.text = item["notes"]
    out = DOCS / "presentation.pptx"
    deck.save(out)
    return out


def presentation_md(content: list[dict[str, Any]]) -> str:
    out = ["# LogPulse: 5-minute presentation", "",
           "Generated by `make deck` from the run artifacts. Slides: [presentation.pptx](presentation.pptx).", ""]
    for number, item in enumerate(content, 1):
        out += [f"## {number}. {item['title']}", ""]
        out += [f"- {b}" for b in item["bullets"]]
        if "table" in item:
            out += ["", md_table([[c or " " for c in item["table"][0]], *item["table"][1:]])]
        for name, caption in item.get("images", []):
            out += ["", f"![{caption}](screenshots/{name})"]
        out += ["", f"*Speaker note:* {item['notes']}", ""]
    return "\n".join(out)


def results_md(x: dict[str, Any], t: dict[str, list]) -> str:
    bgl, os_ = x["bgl"]["analysis"], x["os"]["analysis"]
    pred, risk = bgl["prediction"], os_["vm_risk"]
    lead = pred["lead_time"]
    ratings = x["bgl"]["ratings"]
    return "\n".join([
        "# Results", "", "Generated by `make deck` from `reports/<Dataset>/analysis.json`. "
        "Held-out data unless stated.", "",
        "## Leakage control and split design", "",
        "- Labels are never model inputs. They tune thresholds on training data, serve as the "
        "prediction target and score results.",
        "- BGL: detection fits on the first 60% of the timeline and tests on the rest; prediction "
        "uses 60% training, 20% validation, 20% test with a gap. OpenStack: normal logs fit, the "
        "abnormal log plus a held-out normal slice test.",
        "- Calibration and risk-level thresholds come from validation only. Routine-warning, "
        "pattern and VM limits come from training only. The replay engine sees only the past.", "",
        "## 1. Anomaly detection", "", md_table(t["detection"]), "", md_table(t["vms"]), "",
        "## 2. Correlation", "", md_table(t["correlation"]), "",
        "Precision of grouping depends on how many groups each method makes; read it with purity.", "",
        "## 3. Prediction (BGL)", "", f"Target: {pred['target']}. Model chosen on validation: "
        f"{pred['chosen']}. Alarm budget {pred['alarm_budget']:.0%}.", "", md_table(t["prediction"]), "",
        f"**Verdict: {ratings['Prediction']['rating']}.** {ratings['Prediction']['reason']}. "
        f"{insights.calibration_caution(bgl) or ''}", "",
        f"Alert runs warned: {lead['warned']} of {lead['alert_runs']} (scattered random alarms at the "
        f"same rate: about {lead['expected_warned_if_random']}).", "",
        "## 4. Risk levels", "", md_table(t["levels"]), "",
        f"BGL levels are cuts on a nearly flat probability. OpenStack levels are {os_['levels']['kind']}.", "",
        "## 5. Trend forecasting / time to failure (BGL)", "", md_table(t["forecast"]), "",
        f"80% interval coverage on test: {bgl['forecast']['interval_80_coverage']:.0%}. "
        f"**Verdict: {ratings['Forecasting']['rating']}.** {insights.forecast_verdict(bgl['forecast'])}", "",
        "## 6. Root cause", "", md_table(t["root"]), "",
        f"**Verdict: {ratings['Root cause']['rating']}** ({ratings['Root cause']['reason']}).", "",
        f"OpenStack: slowest lifecycle step of the listed VMs: "
        f"{os_['rootcause']['vms']['slowest_step_counts']}; {os_['rootcause']['vms']['note']}.", "",
        "## 7. OpenStack in-progress prediction", "", md_table(t["progress"]), "",
        f"{risk['held_out_vms']} held-out VMs; median warning {risk['median_lead_s']:.1f} s before "
        f"the build finished. **{insights.vm_caveat(os_['evaluation']['vm']['positive'])}**", "",
        "## 8. Datasets", "", md_table(t["datasets"]), "",
        "'Verified' means the parser matched Loghub's reference parse on the 2k sample (and the full "
        "files for BGL and OpenStack). Samples without labels have no accuracy figures.", "",
        "## Limitations", "",
        "- Log text only; no CPU, memory or traffic measurements.",
        "- One system per scenario; no cross-system validation.",
        "- Recommendations are playbook suggestions, not verified remedies.",
        "- Correlation confidence, health scores and ratings are hand-set heuristics.",
        "- The LLM path was tested with a mocked client only; it was never run with a key.",
    ]) + "\n"


def demo_script(x: dict[str, Any]) -> str:
    bgl, os_ = x["bgl"]["analysis"], x["os"]["analysis"]
    ev, pred = bgl["evaluation"], bgl["prediction"]
    vm = os_["evaluation"]["vm"]
    life, positive = vm["methods"]["lifecycle timing"], vm["positive"]
    p, advice, risk = x["example"], x["advice"], os_["vm_risk"]
    ratings = x["bgl"]["ratings"]
    purity, base, ours, _ = grouping_row(os_)
    bgl_purity, bgl_base, _, _ = grouping_row(bgl)
    held = bgl["rootcause"]["windows_test"]
    high = level_row(bgl, "High")
    lines = x["bgl"]["metrics"]["parse"]["lines_processed"]
    caveat = insights.vm_caveat(positive)
    prediction = {"Weak": "BGL failure prediction shows no reliable skill.",
                  "Partial": "BGL failure prediction shows limited skill.",
                  "Strong": "BGL failure prediction clearly beats chance."}[ratings["Prediction"]["rating"]]
    return f"""# Demo script

Generated by `make deck`. Numbers and verdicts come from the run artifacts.

**Before you start:** `make demo-bundle && make demo`, dataset **OpenStack**, *Presenter mode* on.
Open Command Center, Incident View and Advisor once so they are cached (the first load takes about 5 s).

## 3 minutes: logs in, correlate, predict, recommend, ask

| time | click | say |
|---|---|---|
| 0:00 | *Command Center* | "Raw logs go in. Eight agents correlate, predict and recommend, offline." |
| 0:15 | toggle **Play** at 10x | "This replays held-out data one event at a time; it only knows the past. Watch the warnings and cards appear." |
| 0:45 | pause; click a service on the health map | "Services are linked by shared request and instance ids. A click shows real lines." |
| 1:00 | *Next* to *Incident View*, section 2 | "Events for one VM, correlated across services. Grouping purity {f(purity)} against {f(base, 3)} for grouping by time." |
| 1:20 | sections 1 and 4 | "Why: {p['why'][0]['text']}. Do: {advice['steps'][0]} Then {p['outcome']}." |
| 1:50 | *Next* to *Advisor*, *What should I do?* | "Answers come from tools, with citations. Nothing is executed." |
| 2:10 | button *Why is CPU high?* | "There is no CPU metric, and it says so instead of guessing." |
| 2:30 | *7. Evaluation*, dataset **BGL** | "{prediction} PR-AUC {f(pred['models'][pred['chosen']]['test_pr_auc'], 3)} against {f(pred['base_rate_test'], 3)} for chance. We show it." |
| 2:50 | stop | "{caveat}" |

## 5 minutes (talk plus demo)

| time | what |
|---|---|
| 0:00-0:20 | Slide 1: the problem |
| 0:20-1:00 | Slide 2: eight agents |
| 1:00-1:30 | Slides 3 and 4: correlation and prediction results with baselines |
| 1:30-4:30 | Live demo, the 3-minute path above |
| 4:30-5:00 | Slides 7 and 8: real-life design and limits |

## Backup without the app (60 seconds)

`make viewer-static` beforehand; open `reports/day1_viewer.html`, dataset OpenStack: *Command
Center*, *Incident View*, *Advisor*, then *7. Evaluation*.

## Q&A sheet

**Does it predict failures?** On OpenStack it warns about slow VM builds a median {risk['median_lead_s']:.1f} s early
({life['tp']} of {positive} listed VMs caught). On BGL: {prediction} Detail: {ratings['Prediction']['reason'].removeprefix('no reliable skill: ')}.

**What was wrong with prediction before?** Calibration had a negative slope and reversed the ranking. It is now
monotonic. The corrected score is above chance on test, but not on validation, and the interval includes zero.

**What do High, Medium and Low mean?** OpenStack: the share of training VMs in the same state that ran over.
BGL: cuts on validation; on held-out data High was right {high['correct']} of {high['flagged']} times, about the base rate.

**Is {life['tp']} of {positive} overfitting?** Possibly. Limits come only from normal VMs, but we chose to measure timing
after seeing labelled VMs.

**Is correlation any good?** With ids, yes: OpenStack purity {f(purity)} against {f(base, 3)}, although only
{ours['with_labelled_events']} of {ours['candidates']} candidates hold a labelled event. On BGL: {f(bgl_purity)} against {f(bgl_base)}.

**Is the root cause right?** Held-out BGL incidents: top component correct {held['top1']} of {held['with_alerts']}; picking the
component with most errors gets {held['most_errors_baseline']}.

**Where is the LLM?** Optional, for intent and wording, with a number check. Tested with a mock, never with a key.

**Would this run in production?** Not as it is. There is a read-only tailer and a replay engine; no queue,
alerting, authentication, retraining or drift monitoring (docs/DEPLOYMENT.md).

**Does it scale?** {lines:,} lines take a few minutes on a laptop with under 2 GB of memory, in chunks.
"""


def main() -> None:
    x = facts()
    t = tables(x)
    content = slides(x)
    (DOCS / "presentation.md").write_text(presentation_md(content), encoding="utf-8")
    path = build_pptx(content)
    (DOCS / "RESULTS.md").write_text(results_md(x, t), encoding="utf-8")
    (DOCS / "DEMO_SCRIPT.md").write_text(demo_script(x), encoding="utf-8")
    print(f"wrote {path.relative_to(ROOT)} ({len(content)} slides), docs/presentation.md, "
          "docs/RESULTS.md, docs/DEMO_SCRIPT.md")


if __name__ == "__main__":
    main()
