"""Failure Prediction Agent."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .. import forecast, health, predict, vmrisk
from ..artifacts import save_json
from ..evaluate_labeled import split_masks
from ..insights import vm_caveat
from ..state import AnalysisState, PredictionResult
from .base import Agent


class PredictionAgent(Agent):
    name = "Failure Prediction Agent"
    role = "Estimate risk ahead of time, forecast the leading indicator and score both honestly."
    tools = {"train": predict.train, "component_risk": predict.component_risk,
             "forecast": forecast.run, "vm_progress": vmrisk.run,
             "health_table": health.health_table}

    def work(self, state: AnalysisState) -> None:
        windows, parts = state.workspace["windows"], state.workspace["parts"]
        components = parts["components"]
        n = len(windows)
        names = list(components.groupby("component")["events"].sum().nlargest(8).index)
        fit = split_masks(windows)[0]
        table = health.health_table(components, n, fit, names)
        if "vms" in state.workspace:
            self._vms(state, table, n)
        elif state.detection.kind == "window_labels":
            self._windows(state, table, windows, components)
        else:
            table["risk"] = health.heuristic_risk(table)
            table["risk_kind"] = "heuristic"
            state.prediction = PredictionResult("none", 0, {})
            self.log(state, "no prediction model", "no labels and no VM lifecycles to learn from")
        table.to_parquet(state.processed / "health.parquet", index=False)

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
                      "risk": np.round(result["risk"], 4), "alarm": result["alarm"],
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
        state.workspace["window_result"] = result
        state.prediction = PredictionResult("window_model", int(result["alarm"].sum()), {
            "pr_auc": chosen["test_pr_auc"], "base_rate": metrics["base_rate_test"]})

    def _vms(self, state: AnalysisState, table: pd.DataFrame, n: int) -> None:
        ws = state.workspace
        result = vmrisk.run(ws["vms"], ws["fit_ids"], ws["labelled"])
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
