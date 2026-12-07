"""`make deck`: presentation (md + pptx), RESULTS.md and DEMO_SCRIPT.md from the run artifacts.

Every number is read from reports/<Dataset>/{metrics,analysis}.json and predictions.json.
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

from logpulse import insights  # noqa: E402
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
        out[key] = {"metrics": load(f"reports/{name}/metrics.json"),
                    "analysis": load(f"reports/{name}/analysis.json")}
    preds = load("data/processed/OpenStack/predictions.json")["predictions"]
    out["example"] = next(p for p in preds if p.get("labelled"))
    for key, name in (("bgl", "BGL"), ("os", "OpenStack")):
        check = load(f"data/processed/{name}/query_check.json")
        rows = insights.capabilities(out[key]["metrics"], out[key]["analysis"], check)
        out[key]["ratings"] = {r["capability"]: r for r in rows}
    return out


def tables(x: dict[str, Any]) -> dict[str, list[list[str]]]:
    bgl, os_ = x["bgl"]["analysis"], x["os"]["analysis"]
    ev = bgl["evaluation"]
    detection = [["Anomaly detection", "precision", "recall", "F1", "false-alarm rate"]]
    for name, row in (("BGL windows: LogPulse", ev["test"]),
                      ("BGL windows: flag everything", ev["baselines"]["flag_everything"]),
                      ("BGL windows: random", ev["baselines"]["random_same_rate"])):
        detection.append([name, f(row["precision"]), f(row["recall"]), f(row["f1"]),
                          f(row["false_alarm_rate"])])
    vm = os_["evaluation"]["vm"]
    vms = [["OpenStack VMs", "caught", "false alarms", "missed", "precision", "recall"]]
    for name, row in vm["methods"].items():
        vms.append([name, str(row["tp"]), str(row["fp"]), str(row["fn"]), f(row["precision"]),
                    f(row["recall"])])
    pred = bgl["prediction"]
    prediction = [["BGL prediction (test 20%)", "PR-AUC", "precision", "recall", "F1",
                   "false-alarm rate"]]
    for name, row in pred["models"].items():
        t = row["test"]
        prediction.append([name, f(row["test_pr_auc"], 3), f(t["precision"]), f(t["recall"]),
                           f(t["f1"]), f(t["false_alarm_rate"])])
    for name, row in pred["baselines"].items():
        prediction.append([name, f(row["pr_auc"], 3), f(row["precision"]), f(row["recall"]),
                           f(row["f1"]), f(row["false_alarm_rate"])])
    fc = [["Forecast method", "validation MAE", "test MAE", "estimates", "right within 2 h",
           "real crossings"]]
    for name, m in bgl["forecast"]["methods"].items():
        t = m["time_to_failure"]
        fc.append([name, f(m["validation_mae"], 3), f(m["test_mae"], 3), str(t["estimates"]),
                   str(t["correct_within_tolerance"]), str(t["real_crossings"])])
    r = bgl["rootcause"]["windows"]
    n = r["with_alerts"]
    root = [["Root cause, BGL", f"correct of {n}"],
            ["LogPulse ranking, top 1", str(r["top1"])], ["LogPulse ranking, top 2", str(r["top2"])],
            ["baseline: component with most errors", str(r["most_errors_baseline"])],
            [f"baseline: always {r['majority_component']}", str(r["majority_baseline"])]]
    risk = os_["vm_risk"]
    progress = [["VM in-progress alarm", "TP", "FP", "FN", "TN", "precision"]]
    for name, key in (("predicting a build over the limit", "predicting_slow_build"),
                      ("against the listed VMs", "against_labels")):
        row = risk[key]
        progress.append([name, str(row["tp"]), str(row["fp"]), str(row["fn"]), str(row["tn"]),
                         f(row["precision"])])
    return {"detection": detection, "vms": vms, "prediction": prediction, "forecast": fc,
            "root": root, "progress": progress}


def md_table(rows: list[list[str]]) -> str:
    out = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * len(rows[0])]
    out += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(out)


def slides(x: dict[str, Any]) -> list[dict[str, Any]]:
    bm, om = x["bgl"]["metrics"], x["os"]["metrics"]
    bgl, os_ = x["bgl"]["analysis"], x["os"]["analysis"]
    ev = bgl["evaluation"]
    life = os_["evaluation"]["vm"]["methods"]["lifecycle timing"]
    pred = bgl["prediction"]
    chosen = pred["models"][pred["chosen"]]
    p = x["example"]
    risk = os_["vm_risk"]
    cited = bgl["citations"]["cited"] + os_["citations"]["cited"]
    positive = os_["evaluation"]["vm"]["positive"]
    ratings = x["bgl"]["ratings"]
    verdict = "; ".join(f"{k.lower()} {v['rating'].lower()}" for k, v in ratings.items()
                        if k != "Query")
    weak = [k.lower() for k, v in ratings.items() if v["rating"] == "Weak"]
    bad = bgl["citations"]["unverified"] + os_["citations"]["unverified"]
    return [
        {"title": "The problem", "bullets": [
            "Systems write millions of log lines; people read them after the outage.",
            "Goal: see problems in the logs, explain them with evidence, and warn early where "
            "the data allows it.",
            "Rule we kept: every number is measured and compared with a trivial baseline."],
         "notes": "LogPulse is offline and works from log text only."},
        {"title": "Six agents, one shared state (LangGraph)", "diagram": True, "bullets": [
            "A supervisor routes; each agent has a role, tools and a written decision log.",
            "The Day 1 pipeline stages are the tools of the first two agents."],
         "notes": "The Agent Trace page replays every decision."},
        {"title": "Data", "bullets": [
            f"BlueGene/L: {bm['parse']['lines_processed']:,} lines, all parsed, "
            f"{bm['templates']['templates']} message templates, alert labels per line.",
            f"OpenStack: {om['parse']['lines_processed']:,} lines, all parsed, "
            f"{om['templates']['templates']} templates, "
            f"{os_['evaluation']['vm']['positive']} VMs with injected anomalies among "
            f"{os_['evaluation']['vm']['vms']} held out.",
            "Learning uses training data only; labels are never model inputs.",
            "No CPU or memory metrics exist: resource pressure is a keyword proxy."],
         "notes": "Public Loghub datasets."},
        {"title": "Results, with baselines", "table": [
            ["", "LogPulse", "baseline"],
            ["BGL detection F1 (held-out)", f(ev["test"]["f1"]),
             f"{f(ev['baselines']['flag_everything']['f1'])} flag everything"],
            ["OpenStack: listed VMs caught", f"{life['tp']} of {positive}, {life['fp']} false alarms",
             f"{os_['evaluation']['vm']['methods']['window detector']['tp']} of {positive} by "
             "counting messages"],
            ["BGL prediction PR-AUC (6 h)", f(chosen["test_pr_auc"], 3),
             f"{f(pred['base_rate_test'], 3)} chance (before calibration "
             f"{f(chosen['uncalibrated_test_pr_auc'], 3)})"],
            ["BGL root cause, top 1 (held-out)", f"{bgl['rootcause']['windows_test']['top1']} of "
             f"{bgl['rootcause']['windows_test']['with_alerts']}",
             f"{bgl['rootcause']['windows_test']['most_errors_baseline']} most-errors rule"]],
         "bullets": [f"BGL confidence: {verdict}."],
         "notes": "Say the failures out loud; they are on screen anyway."},
        {"title": "Demo", "images": [("slide_summary.png", "Summary"),
                                     ("slide_vm.png", "VM timing")],
         "bullets": [], "notes": "Switch to the live dashboard here."},
        {"title": "A prediction, with why and what next", "images": [
            ("slide_prediction.png", "Prediction card")], "bullets": [
            f"{p['headline']}.", f"Why: {p['why'][0]['text']}.",
            f"What next: {p['actions'][0]}", f"Afterwards: {p['outcome']}.",
            f"Warned a median {risk['median_lead_s']:.1f} s before the build ended. "
            + insights.vm_caveat(positive)],
         "notes": "Every cited line is checked against the data."},
        {"title": "Impact and limits", "bullets": [
            f"Useful now: structured search, anomaly evidence, slow-VM warnings, "
            f"{cited} cited lines with {bad} unverifiable.",
            f"Weak on BGL today: {', '.join(weak) or 'nothing'}.",
            insights.vm_caveat(positive),
            "Next: more labelled incidents, host metrics, per-step limits validated on new data."],
         "notes": "End on what would change our mind."},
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
    names = ["Ingestion and Parsing", "Anomaly Detection", "Correlation and Root Cause",
             "Failure Prediction", "Recommendation and Explanation", "Query"]
    width, gap = Inches(1.85), Inches(0.2)
    box(slide, Inches(4.9), top, Inches(3.5), Inches(0.6), "Supervisor", ORANGE, 18, INK, True,
        PP_ALIGN.CENTER, True)
    for i, name in enumerate(names):
        left = Inches(0.55) + i * (width + gap)
        box(slide, left, top + Inches(1.3), width, Inches(1.1), name, BLUE, 15, WHITE, True,
            PP_ALIGN.CENTER, True)
        slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(6.65), top + Inches(0.6),
                                   left + width // 2, top + Inches(1.3))
    box(slide, Inches(0.55), top + Inches(2.55), Inches(12), Inches(0.5),
        "Shared typed state: events → anomalies → evidence graph → predictions → explanations",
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
            box(slide, Inches(0.6), Inches(5.0), Inches(12), Inches(1.6), bullets, None, 20)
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
    comp = pred["component_model"]
    sens = [["horizon (h)", "chance (base rate)", "test PR-AUC"]] + [
        [str(s["horizon"]), f(s["base_rate"], 3), f(s["test_pr_auc"], 3)] for s in pred["sensitivity"]]
    return "\n".join([
        "# Results", "", "Generated by `make deck` from `reports/<Dataset>/analysis.json`.", "",
        "## Leakage control and split design", "",
        "- BGL alert tags and OpenStack VM labels are **never model inputs**. Labels are used to "
        "tune thresholds on training data, as the prediction target, and to score.",
        "- Anomaly detection: BGL fit and tune on the first 60% of the timeline, test on the last 40%. "
        "OpenStack fits on the normal logs and tests on the abnormal log plus a held-out normal slice.",
        f"- Prediction: train 60% / validation 20% / test 20% by time; the last {pred['horizon']} windows "
        "of train and validation are dropped so targets cannot cross a boundary. Features use past "
        "windows only (tests check that changing labels or the future changes nothing).",
        "- Root cause ranking uses only windows up to the incident's first window.",
        "- VM limits and survival estimates come from normal fit VMs only.",
        "- Evaluation choices changed after a first look (documented in DAY1.md and below).", "",
        "## 1. Anomaly detection", "", md_table(t["detection"]), "", md_table(t["vms"]), "",
        f"OpenStack window-level F1: {f(os_['evaluation']['test']['f1'], 3)} (flag everything "
        f"{f(os_['evaluation']['baselines']['flag_everything']['f1'], 3)}).", "",
        "## 2. Prediction (BGL)", "", f"Target: {pred['target']}. {pred['features']} features. "
        f"Model chosen on validation: {pred['chosen']}. Alarm budget {pred['alarm_budget']:.0%}.", "",
        md_table(t["prediction"]), "",
        f"**Verdict: {x['bgl']['ratings']['Prediction']['rating']}.** "
        f"{insights.calibration_caution(bgl) or x['bgl']['ratings']['Prediction']['reason']}", "",
        f"Alert runs warned: {lead['warned']} of {lead['alert_runs']}; "
        f"independently scattered random alarms at the same rate would warn about "
        f"{lead['expected_warned_if_random']}. The first operating point (best F1, no budget) alarmed "
        "all the time, so the budget was added.", "", md_table(sens), "",
        f"Per-component risk model: PR-AUC {f(comp['pr_auc'], 3)}; knowing only which component it is "
        f"gives {f(comp['prior_only_pr_auc'], 3)}; chance {f(comp['base_rate'], 3)}.", "",
        "## 3. Trend forecasting / time to failure (BGL)", "",
        f"Indicator: {bgl['forecast']['indicator']}; rolling-origin backtest over "
        f"{bgl['forecast']['test_origins']} test origins.", "", md_table(t["forecast"]), "",
        f"80% interval coverage on test: {bgl['forecast']['interval_80_coverage']:.0%}. "
        f"**Verdict: {x['bgl']['ratings']['Forecasting']['rating']}.** "
        f"{insights.forecast_verdict(bgl['forecast'])}", "",
        "## 4. Root cause", "", md_table(t["root"]), "",
        f"**Verdict: {x['bgl']['ratings']['Root cause']['rating']}** "
        f"({x['bgl']['ratings']['Root cause']['reason']}). "
        f"{insights.rootcause_caution(bgl['rootcause']) or ''}", "",
        f"OpenStack: slowest lifecycle step of the {os_['rootcause']['vms']['listed_vms']} listed VMs: "
        f"{os_['rootcause']['vms']['slowest_step_counts']}. Qualitative: {os_['rootcause']['vms']['note']}.", "",
        "## 5. OpenStack in-progress prediction", "", md_table(t["progress"]), "",
        f"{risk['held_out_vms']} held-out VMs; median warning {risk['median_lead_s']:.1f} s before the "
        f"build finished. **{insights.vm_caveat(os_['evaluation']['vm']['positive'])}**", "",
        "## Limitations", "",
        "- Log text only; no CPU, memory or traffic measurements.",
        "- One dataset per scenario; no cross-system validation.",
        "- 'What next' actions are fixed rules, not verified remedies.",
        "- Health scores and OpenStack risk are heuristics; BGL component risk is a calibrated "
        "probability of a model with little skill.",
        "- The optional LLM path is covered by unit tests of its guard only; it was not run with a key.",
    ]) + "\n"


def demo_script(x: dict[str, Any]) -> str:
    bgl, os_ = x["bgl"]["analysis"], x["os"]["analysis"]
    ev, pred = bgl["evaluation"], bgl["prediction"]
    chosen = pred["models"][pred["chosen"]]
    vm = os_["evaluation"]["vm"]
    life, positive = vm["methods"]["lifecycle timing"], vm["positive"]
    root = bgl["rootcause"]["windows_test"]
    p, risk = x["example"], os_["vm_risk"]
    ratings = x["bgl"]["ratings"]
    lines = x["bgl"]["metrics"]["parse"]["lines_processed"]
    caveat = insights.vm_caveat(positive)
    calibration = insights.calibration_caution(bgl) or ratings["Prediction"]["reason"]
    early = ev["early_warning"]
    stored = sum(bool(e.get("evidence")) for e in load("data/processed/BGL/anomalies.json")
                 if e["kind"] == "anomaly")
    os_early = os_["evaluation"]["early_warning"]
    trend = ("Trend warnings did not help." if not os_early["runs_with_prior_warning"] else
             f"Trend warnings preceded {os_early['runs_with_prior_warning']} of "
             f"{os_early['positive_runs']} alert runs.")
    prediction = {"Weak": "Our BGL prediction is not usable.",
                  "Partial": "Our BGL prediction shows limited skill.",
                  "Strong": "Our BGL prediction clearly beats chance."}[ratings["Prediction"]["rating"]]
    facts = insights.calibration(bgl)
    broken = bool(facts) and facts["slope"] <= 0
    fix = "fix calibration, " if broken else ""
    bug = ("\n**Is your calibration bug fixed?** Not yet. The dashboard shows both numbers and "
           "flags it.\n" if broken else "")
    return f"""# Demo script

Generated by `make deck`. Numbers and verdicts come from the run artifacts.

**Before you start:** `make demo`, choose dataset **BGL**, turn on *Presenter mode*, and open each of
the five sections once so charts are cached. Move with the sidebar.

## 3 minutes, click by click

| time | click | say |
|---|---|---|
| 0:00 | *1. Summary* (BGL) | "{lines:,} log lines, all parsed. This table is our own confidence in each capability. Weak means weak." |
| 0:30 | *4. Anomaly Detection*; pick the first episode in the evidence drawer | "Held-out F1 {f(ev['test']['f1'])} against {f(ev['baselines']['flag_everything']['f1'])} for flagging everything. The {stored} strongest anomalies open real log lines." |
| 1:00 | same page, *Sensitivity*: move k to 1 | "Thresholds can be explored live. This scores held-out data, so it is not how we chose them." |
| 1:15 | Dataset **OpenStack**, *5. Early Warning* | "{trend} Watching each build does: here {p['why'][0]['text']}. Then {p['outcome']}." |
| 1:45 | *6. OpenStack VM Timing*, the scatter chart | "{life['tp']} of {positive} listed VMs are above a limit, with {life['fp']} false alarms. {caveat}" |
| 2:15 | Dataset **BGL**, *7. Evaluation*; scroll to the precision-recall curve | "{prediction} {calibration}" |
| 2:45 | scroll to the forecast error bars, then stop | "Forecasting rates {ratings['Forecasting']['rating'].lower()} too. Next: {fix}collect labelled incidents, add host metrics." |

## 60-second backup (no live app)

Run `make viewer-static` beforehand and open `reports/day1_viewer.html`.

1. OpenStack, *1. Summary*: "Six agents turn raw logs into findings, each with a confidence rating."
2. *5. Early Warning*: "We warned during the build of VM {p['instance'][:8]}."
3. *6. OpenStack VM Timing*: "{life['tp']} of {positive} listed VMs caught, {life['fp']} false alarms."
4. Close: "{caveat}"

## Likely judge questions, answered honestly

**Does it predict failures?** On BGL: {prediction} {calibration}
On OpenStack it warns about slow VM builds a median {risk['median_lead_s']:.1f} s early, which is a narrow thing.

{bug}
**Does the trend test warn early?** On BGL, {early['runs_with_prior_warning']} of {early['positive_runs']} alert runs were warned in advance.

**Is catching {life['tp']} of {positive} overfitting?** Possibly. Limits come only from normal VMs, but we chose to measure timing after
seeing labelled VMs. It needs new incidents.

**Is your root cause right?** On held-out BGL incidents the top component is correct in {root['top1']} of {root['with_alerts']}; picking the one
with most errors gets {root['most_errors_baseline']}. The OpenStack step is qualitative.

**Where is the LLM?** Optional, and never run with a key here. The demo runs offline.

**Did labels leak into the models?** They are never features. Tests change the labels and the future and
check that the features do not change.

**Does it scale?** The full {lines:,}-line run takes a few minutes on a laptop with about 1 GB of memory; the
dashboard reads only aggregates.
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
