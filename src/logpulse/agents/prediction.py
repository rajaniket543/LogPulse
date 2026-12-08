"""Failure Prediction Agent."""
from __future__ import annotations

import joblib
import numpy as np
import pandas as pd

from .. import forecast, health, predict, recommend, risk, vmrisk
from ..artifacts import load_json, save_json
from ..evaluate_labeled import split_masks
from ..insights import vm_caveat
from ..state import AnalysisState, ExplanationResult, PredictionResult
from . import explain
from .base import Agent


class Predictor:
    """One way of predicting risk. A new dataset plugs in by matching `applies`."""

    name = ""

    def applies(self, state: AnalysisState) -> bool:
        raise NotImplementedError

    def run(self, agent: "PredictionAgent", state: AnalysisState, table: pd.DataFrame) -> list:
        """Fill table['risk'], write this predictor's artifacts and return the predictions."""
        raise NotImplementedError


class VMPredictor(Predictor):
    name = "vm_progress"

    def applies(self, state):
        return "vms" in state.workspace

    def run(self, agent, state, table):
        agent._vms(state, table, len(state.workspace["windows"]))
        return explain.vm_predictions(state)


class WindowPredictor(Predictor):
    name = "window_model"

    def applies(self, state):
        return state.detection.kind == "window_labels"

    def run(self, agent, state, table):
        agent._windows(state, table, state.workspace["windows"],
                       state.workspace["parts"]["components"])
        return explain.window_predictions(state)


class PatternPredictor(Predictor):
    """Unlabelled data: no probability, only which risk patterns are active."""

    name = "patterns_only"

    def applies(self, state):
        return True

    def run(self, agent, state, table):
        table["risk"] = health.heuristic_risk(table)
        table["risk_kind"] = "heuristic"
        state.prediction = PredictionResult("patterns_only", 0, {})
        agent.log(state, "no model: risk patterns only", "no labels and no VM lifecycles to learn from")
        return explain.pattern_predictions(state)


PREDICTORS = [VMPredictor(), WindowPredictor(), PatternPredictor()]


class PredictionAgent(Agent):
    name = "Failure Prediction Agent"
    role = "Predict incidents ahead of time, grade them High, Medium or Low and explain why."
    tools = {"train": predict.train, "component_risk": predict.component_risk,
             "forecast": forecast.run, "vm_progress": vmrisk.run,
             "health_table": health.health_table, "patterns": risk.active}
    inputs = ["windows.csv", "agg_components.parquet", "correlations.json", "rootcause.json"]

    def work(self, state: AnalysisState) -> None:
        windows, parts = state.workspace["windows"], state.workspace["parts"]
        components = parts["components"]
        n = len(windows)
        names = list(components.groupby("component")["events"].sum().nlargest(8).index)
        fit = split_masks(windows)[0] if state.detection.labeled else np.ones(n, dtype=bool)
        table = health.health_table(components, n, fit, names)
        values = risk.signals(windows)
        state.workspace.update(pattern_values=values, pattern_limits=risk.limits(values, fit))
        predictor = next(p for p in PREDICTORS if p.applies(state))
        predictions = predictor.run(self, state, table)
        table.to_parquet(state.processed / "health.parquet", index=False)
        self._annotate(state, predictions)
        cited, unverified = explain.check_citations(state, predictions)
        save_json(state.processed / "predictions.json",
                  {"predictor": predictor.name, "predictions": predictions,
                   "actions_note": recommend.LABEL,
                   "pattern_limits": state.workspace["pattern_limits"]})
        state.explanation = ExplanationResult(len(predictions), cited, unverified, False)
        levels = {k: sum(p["level"] == k for p in predictions) for k in risk.LEVELS}
        self.log(state, f"{len(predictions)} predictions ({levels}); {cited - unverified} of "
                        f"{cited} citations match their events",
                 "levels use thresholds from validation or training data only",
                 "explain.check_citations", levels)

    def _annotate(self, state: AnalysisState, predictions: list) -> None:
        """Probability, level, active patterns and correlated incidents for every prediction."""
        values, bounds = state.workspace["pattern_values"], state.workspace["pattern_limits"]
        candidates = (load_json(state.processed / "correlations.json") or {}).get("candidates", [])
        for p in predictions:
            window = p["window"]
            patterns = risk.active(values, bounds, window)
            if p["kind"] == "slow VM build":
                patterns.insert(0, {"pattern": "stalled_lifecycle",
                                    "label": risk.PATTERNS["stalled_lifecycle"],
                                    "value": p["stalled_after_s"], "limit": p["stalled_limit_s"]})
                related = [c["id"] for c in candidates if p["instance"] in c["instances"]]
            else:
                end = pd.Timestamp(p["time"])
                start = end - pd.Timedelta(seconds=6 * state.workspace["grid"].width)
                related = [c["id"] for c in candidates
                           if pd.Timestamp(c["first"]) < end and pd.Timestamp(c["last"]) >= start]
            p["patterns"] = patterns
            p["correlated"] = related[:5]

    def _windows(self, state: AnalysisState, table: pd.DataFrame, windows: pd.DataFrame,
                 components: pd.DataFrame) -> None:
        result = predict.train(windows, components)
        metrics = result["metrics"]
        self.log(state, f"chose {metrics['chosen']} for: {metrics['target']}",
                 "best PR-AUC on the validation 20%; labels are the target only, never features",
                 "predict.train", {k: v["validation_pr_auc"] for k, v in metrics["models"].items()})
        chosen = metrics["models"][metrics["chosen"]]
        baseline = metrics["models"]["rolling error threshold (baseline)"]
        self.log(state, f"test PR-AUC {chosen['test_pr_auc']:.3f} against "
                        f"{baseline['test_pr_auc']:.3f} for the error-threshold baseline and "
                        f"{metrics['base_rate_test']:.3f} for chance",
                 "scored once on the last 20% of the timeline", "predict.train")
        metrics["sensitivity"] = []
        for horizon in (1, predict.HORIZON, 12):
            m = metrics if horizon == predict.HORIZON else predict.train(
                windows, components, horizon)["metrics"]
            metrics["sensitivity"].append({
                "horizon": horizon, "base_rate": m["base_rate_test"], "chosen": m["chosen"],
                "test_pr_auc": m["models"][m["chosen"]]["test_pr_auc"]})
        per_component = predict.component_risk(components, len(windows))
        metrics["component_model"] = per_component["metrics"]
        table_risk = table.merge(per_component["risk"], on=["window", "component"], how="left")
        table["risk"] = np.round(table_risk["risk"].fillna(0).to_numpy(), 3)
        table["risk_kind"] = "calibrated probability"
        split = np.full(len(windows), "gap", dtype=object)
        for name, mask in result["split"].items():
            split[mask] = name
        pd.DataFrame({"window": np.arange(len(windows)), "start": windows["start"],
                      "risk": result["risk"], "alarm": result["alarm"],
                      "outcome": result["target"], "split": split,
                      "errors": windows["errors"], "raw": result["raw"]}).to_parquet(
            state.processed / "risk_windows.parquet", index=False)
        save_json(state.processed / "prediction.json", metrics)

        fc = forecast.run(windows["errors"])
        save_json(state.processed / "forecast.json", fc)
        method = fc["methods"][fc["chosen"]]
        trend = min((m for m in fc["methods"] if "baseline" not in m),
                    key=lambda m: fc["methods"][m]["validation_mae"])
        ttf = fc["methods"][trend]["time_to_failure"]
        self.log(state, f"forecast: lowest error is {fc['chosen']} (test MAE "
                        f"{method['test_mae']:.3f}); best trend method {trend} got "
                        f"{ttf['correct_within_tolerance']} of {ttf['estimates']} time-to-threshold "
                        f"estimates right within {ttf['tolerance_windows']} windows",
                 "method chosen on validation MAE, scored by rolling-origin backtest",
                 "forecast.run")
        part = result["split"]
        levels = risk.level_report(result["target"], result["risk"], part["validation"],
                                   part["test"], result["positive"],
                                   windows["errors"].to_numpy())
        levels["kind"] = "calibrated probability"
        save_json(state.processed / "levels.json", levels)
        state.workspace["level_thresholds"] = levels["thresholds"]
        joblib.dump({k: result[k] for k in ("model", "burst_level", "top")},
                    state.processed / "model.joblib")
        state.workspace["window_result"] = result
        state.prediction = PredictionResult("window_model", int(result["alarm"].sum()), {
            "pr_auc": chosen["test_pr_auc"], "base_rate": metrics["base_rate_test"]})

    def _vms(self, state: AnalysisState, table: pd.DataFrame, n: int) -> None:
        ws = state.workspace
        result = vmrisk.run(ws["vms"], ws["fit_ids"], ws["labelled"])
        model = vmrisk.learn([ws["vms"][i] for i in ws["fit_ids"]])
        fit_rows = [{"started_s": vmrisk.marker_seconds(ws["vms"][i], vmrisk.STARTED),
                     "build_s": ws["vms"][i].durations().get("build")}
                    for i in ws["fit_ids"] if "start" in ws["vms"][i].marks]
        states = risk.vm_state_probabilities(model, fit_rows)
        for row in result["rows"]:
            if row["alarm"]:
                row["probability"] = round(states["states"][row["rule"]]["probability"], 3)
                row["level"] = risk.vm_level(row["probability"], states["base_rate"])
        truth = np.array([r["exceeded"] for r in result["rows"]], dtype=bool)
        level = np.array([r.get("level", "Low") for r in result["rows"]])
        rows_ = [{"method": "LogPulse in-progress", "level": label,
                  **risk.scores(truth, np.isin(level, wanted))}
                 for label, wanted in (("High", ["High"]), ("High or Medium", ["High", "Medium"]))]
        rows_.append({"method": "base rate (flag every VM)", "level": "always",
                      **risk.scores(truth, np.ones(len(truth), dtype=bool))})
        save_json(state.processed / "levels.json", {
            "kind": "share of training VMs in the same state that exceeded the limit",
            "states": states["states"], "base_rate": float(truth.mean()), "rows": rows_,
            "thresholds": {"High": 0.5, "Medium": 3 * states["base_rate"]}})
        grid = ws["grid"]
        windows = grid.index(np.array([r["claim_time"] for r in result["rows"]]))
        flagged = np.bincount(windows, weights=[r["alarm"] for r in result["rows"]], minlength=n)
        total = np.bincount(windows, minlength=n)
        span = health.LOOKBACK
        share = (pd.Series(flagged).rolling(span, min_periods=1).sum()
                 / pd.Series(total).rolling(span, min_periods=1).sum().clip(lower=1)).to_numpy()
        table["risk"] = health.heuristic_risk(table, share)
        table["risk_kind"] = "heuristic"
        for row, window in zip(result["rows"], windows):
            row["window"] = int(window)
        save_json(state.processed / "vm_risk.json", result)
        against = result["against_labels"]
        slow = result["predicting_slow_build"]
        lead = result["median_lead_s"]
        self.log(state, f"in-progress alarm: {slow['tp']} of {slow['tp'] + slow['fp']} alarms "
                        "ended over the limit, median lead "
                        f"{'n/a' if lead is None else f'{lead:.1f} s'}",
                 "limits and survival curve learned from normal fit VMs only", "vmrisk.run")
        listed = len(ws["labelled"])
        self.log(state, f"against the {listed} listed VMs: TP {against['tp']}, FP {against['fp']}, "
                        f"FN {against['fn']}", vm_caveat(listed), "vmrisk.run")
        state.prediction = PredictionResult("vm_progress", slow["tp"] + slow["fp"], against)
