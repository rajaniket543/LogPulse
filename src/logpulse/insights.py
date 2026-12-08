"""Every judgement shown to a reader, derived from the artifacts' numbers.

Pure functions of loaded JSON, so a test can change a number and see the wording change.
Ratings: Strong, Partial, Weak, Not measured. The rules are in `RULES`.
"""
from __future__ import annotations

import re
from typing import Any, Optional

SMALL = 20        # fewer positives than this can never rate Strong
GOOD = 0.7        # precision and recall needed for Strong
CHANCE_MARGIN = 0.02
ROOT_WEAK, ROOT_STRONG = 0.05, 0.15  # gain over the one-line rule, as a share of incidents
SYMBOL = {"Strong": "✓", "Partial": "●", "Weak": "▲", "Not measured": "○"}
RULES = f"""- **Strong**: beats its baseline with precision and recall of at least {GOOD:.0%}, on at least {SMALL} positives.
- **Partial**: beats its baseline, but misses one of those bars.
- **Weak**: does not beat its baseline, or the result is unreliable.
- **Not measured**: there is no ground truth to score against.
- Root cause: Weak below a {ROOT_WEAK:.0%} gain over the one-line rule, Strong from {ROOT_STRONG:.0%}."""


def vm_caveat(labelled: int) -> str:
    start = f"Only {labelled} VMs are labelled" if labelled < SMALL else f"{labelled} VMs are labelled"
    end = ("so this is a promising signal, not an accuracy claim." if labelled < SMALL
           else "so confirm it on incidents that did not suggest the method.")
    return f"{start}, and the timing pattern was noticed by looking at labelled VMs, {end}"


def _row(name: str, rating: str, reason: str) -> dict[str, str]:
    return {"capability": name, "rating": rating, "reason": reason}


def _grade(precision: Optional[float], recall: Optional[float], positives: int) -> str:
    strong = (precision or 0) >= GOOD and (recall or 0) >= GOOD and positives >= SMALL
    return "Strong" if strong else "Partial"


def detection(metrics: dict, analysis: dict) -> dict[str, str]:
    ev = metrics["evaluation"]
    if "vm" in ev:
        vm = ev["vm"]
        life, window = vm["methods"]["lifecycle timing"], vm["methods"]["window detector"]
        reason = (f"VM timing catches {life['tp']} of {vm['positive']} listed VMs with "
                  f"{life['fp']} false alarms; counting messages catches {window['tp']}")
        if (life["f1"] or 0) <= life["baselines"]["flag_everything"]["f1"]:
            return _row("Detection", "Weak", reason)
        return _row("Detection", _grade(life["precision"], life["recall"], vm["positive"]), reason)
    if ev.get("mode") != "labeled":
        return _row("Detection", "Not measured", "this dataset has no labels")
    test, base = ev["test"], ev["baselines"]["flag_everything"]["f1"]
    beats = (test["f1"] or 0) > base
    reason = (f"held-out F1 {test['f1']:.2f} {'beats' if beats else 'does not beat'} "
              f"flag-everything {base:.2f}; precision {test['precision'] or 0:.2f}, "
              f"recall {test['recall'] or 0:.2f}")
    rating = _grade(test["precision"], test["recall"], ev["windows"]["test_positive"])
    return _row("Detection", rating if beats else "Weak", reason)


def _vm_alarm(name: str, risk: dict) -> dict[str, str]:
    slow = risk["predicting_slow_build"]
    positives = slow["tp"] + slow["fn"]
    lead = risk["median_lead_s"]
    reason = (f"{slow['tp']} of {slow['tp'] + slow['fp']} in-progress alarms were slow builds, "
              f"median {lead or 0:.1f} s early; {positives} slow builds in held-out data")
    if not lead or (slow["precision"] or 0) <= risk["base_rate_slow"] + CHANCE_MARGIN:
        return _row(name, "Weak", reason)
    return _row(name, _grade(slow["precision"], slow["recall"], positives), reason)


def early_warning(metrics: dict, analysis: dict) -> dict[str, str]:
    if risk := analysis.get("vm_risk"):
        return _vm_alarm("Early warning", risk)
    early = metrics["evaluation"].get("early_warning")
    if not early:
        return _row("Early warning", "Not measured", "no labelled events to warn about")
    warned, runs = early["runs_with_prior_warning"], early["positive_runs"]
    reason = (f"trend test raised {early['trend_warnings_in_test']} warning(s) in held-out data; "
              f"{warned} of {runs} alert runs were warned in advance")
    share = warned / runs if runs else 0.0
    rating = "Strong" if share >= GOOD else "Partial" if share >= 0.3 else "Weak"
    return _row("Early warning", rating, reason)


def calibration(analysis: dict) -> Optional[dict[str, Any]]:
    """Facts about the chosen model's calibration, when the run recorded them."""
    pred = analysis.get("prediction")
    if not pred:
        return None
    chosen = pred["models"][pred["chosen"]]
    if chosen.get("calibration_slope") is None:
        return None
    return {"slope": chosen["calibration_slope"], "calibrated": chosen["test_pr_auc"],
            "uncalibrated": chosen["uncalibrated_test_pr_auc"], "chance": pred["base_rate_test"],
            "at_floor": chosen.get("calibration_at_floor", False)}


def calibration_caution(analysis: dict) -> Optional[str]:
    facts = calibration(analysis)
    if facts is None:
        return ("Calibration was not recorded by this run; the probabilities are unchecked."
                if analysis.get("prediction") else None)
    if facts["slope"] <= 0:
        return (f"Calibration defect: the slope is {facts['slope']:+.3f}, so calibration reverses "
                "the model's ranking.")
    if not facts["at_floor"]:
        return None
    return ("On validation data the model's score carried no usable signal, so calibrated "
            "probabilities are nearly flat. The ranking is the model's own: do not read the "
            "percentages as differences in risk.")


def prediction(metrics: dict, analysis: dict) -> dict[str, str]:
    pred = analysis.get("prediction")
    if not pred:
        if risk := analysis.get("vm_risk"):
            return _vm_alarm("Prediction", risk)
        return _row("Prediction", "Not measured", "no model for this dataset")
    chosen = pred["models"][pred["chosen"]]
    auc, chance, gain = chosen["test_pr_auc"], pred["base_rate_test"], pred["gain_over_chance"]
    reason = (f"test PR-AUC {auc:.3f} against chance {chance:.3f} (gain {gain['gain']:+.3f}, 90% "
              f"interval {gain['low']:+.3f} to {gain['high']:+.3f}; validation "
              f"{pred['validation_gain']:+.3f})")
    if not pred["beats_chance"]:
        return _row("Prediction", "Weak", f"no reliable skill: {reason}")
    rule = pred["models"].get("rolling error threshold (baseline)", {}).get("test_pr_auc", chance)
    if auc <= rule + CHANCE_MARGIN:
        return _row("Prediction", "Partial", f"{reason}; a simple error rule gets {rule:.3f}")
    return _row("Prediction", "Strong" if auc >= GOOD else "Partial", reason)


def _forecast_parts(data: dict) -> tuple[str, dict, dict]:
    methods = data["methods"]
    trend = min((m for m in methods if "baseline" not in m),
                key=lambda m: methods[m]["validation_mae"])
    return trend, methods[trend], methods["last value (baseline)"]


def forecast_rating(data: dict) -> str:
    _, trend, last = _forecast_parts(data)
    if trend["test_mae"] >= last["test_mae"]:
        return "Weak"
    precision = trend["time_to_failure"]["precision"] or 0
    return "Strong" if precision >= GOOD else "Partial" if precision >= 0.3 else "Weak"


def forecast_verdict(data: dict) -> str:
    return {"Weak": "This does not work well enough to schedule action on.",
            "Partial": "Treat the time estimate as a rough hint only.",
            "Strong": "Time estimates were mostly right on test data."}[forecast_rating(data)]


def forecasting(metrics: dict, analysis: dict) -> dict[str, str]:
    data = analysis.get("forecast")
    if not data:
        return _row("Forecasting", "Not measured", "not run for this dataset")
    name, trend, last = _forecast_parts(data)
    ttf = trend["time_to_failure"]
    better = trend["test_mae"] < last["test_mae"]
    reason = (f"{name} error {trend['test_mae']:.2f} is {'lower' if better else 'higher'} than "
              f"last-value {last['test_mae']:.2f}; {ttf['correct_within_tolerance']} of "
              f"{ttf['estimates']} time estimates right")
    return _row("Forecasting", forecast_rating(data), reason)


def root_cause(metrics: dict, analysis: dict) -> dict[str, str]:
    validation = analysis.get("rootcause", {})
    held = validation.get("windows_test") or validation.get("windows")
    if held and held["with_alerts"]:
        n, top, rule = held["with_alerts"], held["top1"], held["most_errors_baseline"]
        gain = (top - rule) / n
        rating = "Weak" if gain < ROOT_WEAK else "Strong" if gain >= ROOT_STRONG else "Partial"
        scope = "held-out" if validation.get("windows_test") else "all (training included)"
        return _row("Root cause", rating, f"top-1 right in {top} of {n} {scope} incidents; the "
                    f"most-errors rule gets {rule}")
    if vms := validation.get("vms"):
        steps = ", ".join(f"{k} ({v})" for k, v in vms["slowest_step_counts"].items())
        return _row("Root cause", "Not measured", f"slowest step of listed VMs: {steps}; no "
                    "label says what caused it")
    return _row("Root cause", "Not measured", "nothing to score against")


def query_capability(check: Optional[dict]) -> dict[str, str]:
    if not check:
        return _row("Query", "Not measured", "no query check was exported")
    reason = (f"{check['with_citations']} of {check['questions']} example questions cite log "
              "lines; answer correctness is not measured")
    return _row("Query", "Weak" if not check["with_citations"] else "Not measured", reason)


def capabilities(metrics: dict, analysis: dict, check: Optional[dict]) -> list[dict[str, str]]:
    rows = [f(metrics, analysis) for f in
            (detection, early_warning, prediction, forecasting, root_cause)]
    return rows + [query_capability(check)]


def reliability(metrics: dict, analysis: dict) -> dict[str, str]:
    row = prediction(metrics, analysis)
    return {"badge": f"{SYMBOL[row['rating']]} Reliability: {row['rating']}", **row}


def stack_trace_caution(quality: Optional[dict]) -> Optional[str]:
    if not quality or not quality["error_events"]:
        return None
    share = quality["error_events_in_stack_traces"] / quality["error_events"]
    if share <= 0.5:
        return None
    return (f"{quality['error_events_in_stack_traces']} of {quality['error_events']} ERROR/FATAL "
            f"events are lines of just {quality['stack_traces']} stack traces, so error counts "
            "here mostly measure traceback length.")


def rootcause_caution(validation: dict) -> Optional[str]:
    fit, test = validation.get("windows_fit"), validation.get("windows_test")
    if not fit or not fit["with_alerts"]:
        return None
    return (f"The all-incident figures include {fit['with_alerts']} incidents from the training "
            f"period. Held-out only: top-1 {test['top1']} of {test['with_alerts']}, most-errors "
            f"rule {test['most_errors_baseline']}.")


def early_example(metrics: dict, warnings: list[dict], predictions: list[dict]) -> Optional[str]:
    """One concrete early signal with its file:line, preferring a labelled VM alarm."""
    for p in predictions:
        if p.get("labelled") and p["evidence"]:
            return (f"Early signal example: {p['why'][0]['text']} at `{p['evidence'][-1]['ref']}`; "
                    f"afterwards, {p['outcome']}.")
    for w in warnings:
        lines = w.get("evidence", {}).get("lines")
        if not lines or not w.get("in_test", True):
            continue
        followed = ("a labelled alert followed within the warning horizon"
                    if w.get("next_positive") is not None else "no labelled alert followed")
        return (f"Early signal example: rising {', '.join(w['metrics'])} on "
                f"{w['evidence']['window']['start']} at `{lines[-1]['source_file']}:"
                f"{lines[-1]['line_no']}`; {followed}.")
    return None


def findings(metrics: dict, analysis: dict, check: Optional[dict], warnings: list[dict],
             predictions: list[dict], quality: Optional[dict]) -> list[str]:
    """Four to six sentences: scope, best, weakest, an example and the main caveat."""
    rows = capabilities(metrics, analysis, check)
    parse = metrics["parse"]
    out = [f"{parse['lines_processed']:,} of {parse['lines_total']:,} lines were analysed with a "
           f"parse rate of {parse['parse_rate']:.1%}, giving {metrics['anomalies']['total']:,} "
           "anomaly episodes."]
    order = {"Strong": 0, "Partial": 1, "Weak": 2}
    rated = [r for r in rows if r["rating"] in order]
    if rated:
        best = min(rated, key=lambda r: order[r["rating"]])
        worst = [r for r in rated if r["rating"] == "Weak"]
        lead = "Best result" if best["rating"] != "Weak" else "Nothing rates above Weak; first"
        out.append(f"{lead}: {best['capability'].lower()} ({best['rating'].lower()}): "
                   f"{best['reason']}.")
        if worst:
            names = ", ".join(r["capability"].lower() for r in worst)
            out.append(f"Weakest: {names}. For {worst[-1]['capability'].lower()}, "
                       f"{worst[-1]['reason']}.")
    example = early_example(metrics, warnings, predictions)
    if example:
        out.append(example)
    caveat = (calibration_caution(analysis) or stack_trace_caution(quality)
              or (vm_caveat(metrics["evaluation"]["vm"]["positive"])
                  if "vm" in metrics["evaluation"] else None))
    if caveat:
        out.append(caveat)
    return out[:6]


def doc_section(markdown: str, number: str) -> str:
    """The body of a `## 7.` or `### 5.2` section of docs/ARCHITECTURE.md."""
    heading = re.search(rf"^(#+) {re.escape(number)}[. ].*$", markdown, re.MULTILINE)
    if not heading:
        return ""
    rest = markdown[heading.end():]
    end = re.search(rf"^#{{1,{len(heading.group(1))}}} ", rest, re.MULTILINE)
    return rest[:end.start() if end else None].strip()
