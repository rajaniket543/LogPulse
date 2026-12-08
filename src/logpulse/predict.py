"""Leakage-free failure prediction on windowed data.

Target at the end of window t: a labelled alert run STARTS in windows t+1 .. t+H.
Features use windows <= t only and never the label or anything derived from it.
Split by time: train 60%, validation 20% (model choice, calibration, threshold), test 20%.
The last H windows of train and validation are dropped so targets cannot cross a boundary.
"""
from __future__ import annotations

from typing import Any, Optional

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

HORIZON = 6
# Operating point: best validation F1 with the alarm on at most this share of the time.
# Without a budget, F1 is maximised by alarming always, which is useless.
ALARM_BUDGET = 0.3
MIN_SLOPE = 1e-3
COUNTS = ["volume", "errors", "fatals", "warns", "key_events", "restarts", "timeouts", "retries",
          "connection_failures", "resource_pressure", "new_templates", "unique_templates"]
FORBIDDEN = ("label", "alert", "fit_")
BASELINE_FEATURE = "errors_sum6"


def features(windows: pd.DataFrame, components: pd.DataFrame, burst_level: float,
             top: list[str]) -> pd.DataFrame:
    """Causal features per window. `burst_level` and `top` must come from training data."""
    out = pd.DataFrame(index=windows.index)
    log = np.log1p(windows[COUNTS].astype(float))
    for name in COUNTS:
        out[name] = log[name]
    out["error_rate"] = windows["error_rate"]
    out["warn_rate"] = windows["warn_rate"]
    raw = windows[["volume", "errors", "warns", "new_templates", "key_events"]].astype(float)
    for span in (3, 6, 24):
        rolled = raw.rolling(span, min_periods=1).sum()
        for name in raw:
            out[f"{name}_sum{span}"] = np.log1p(rolled[name])
    x = np.arange(12) - 5.5
    for name in ("errors", "key_events"):
        series = np.log1p(windows[name].astype(float))
        out[f"{name}_slope12"] = series.rolling(12).apply(
            lambda y: float(np.dot(x, y) / np.dot(x, x)), raw=True).fillna(0.0)
    burst = (windows["errors"] > burst_level).astype(float)
    out["bursts_last24"] = burst.rolling(24, min_periods=1).sum()
    order = np.arange(len(windows))
    last = np.maximum.accumulate(np.where(burst > 0, order, -10_000))
    out["windows_since_burst"] = np.log1p(np.minimum(order - last, 1000))
    for name in top:
        mine = components[components["component"] == name].set_index("window")
        errors = mine["errors"].reindex(order, fill_value=0)
        out[f"{name}_errors_sum6"] = np.log1p(errors.rolling(6, min_periods=1).sum()).to_numpy()
        out[f"{name}_events"] = np.log1p(mine["events"].reindex(order, fill_value=0)).to_numpy()
    leaked = [c for c in out if any(word in c for word in FORBIDDEN)]
    if leaked:
        raise ValueError(f"label-derived feature: {leaked}")
    return out.astype(float)


def onsets(positive: np.ndarray) -> np.ndarray:
    return positive & ~np.concatenate([[False], positive[:-1]])


def target(positive: np.ndarray, horizon: int) -> np.ndarray:
    start = onsets(positive).astype(int)
    cumulative = np.concatenate([[0], np.cumsum(start)])
    n = len(start)
    ends = np.minimum(np.arange(n) + 1 + horizon, n)
    return (cumulative[ends] - cumulative[np.arange(n) + 1]) > 0


def splits(n: int, horizon: int) -> dict[str, np.ndarray]:
    a, b = int(n * 0.6), int(n * 0.8)
    index = np.arange(n)
    return {"train": index < a - horizon, "validation": (index >= a) & (index < b - horizon),
            "test": (index >= b) & (index < n - horizon)}


def binary_scores(truth: np.ndarray, alarm: np.ndarray) -> dict[str, Any]:
    tp, fp = int((truth & alarm).sum()), int((~truth & alarm).sum())
    fn, tn = int((truth & ~alarm).sum()), int((~truth & ~alarm).sum())
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
            "false_alarm_rate": fp / (fp + tn) if fp + tn else None,
            "alarm_rate": float(alarm.mean()) if len(alarm) else None}


def best_threshold(truth: np.ndarray, score: np.ndarray,
                   budget: float = ALARM_BUDGET) -> float:
    candidates = np.unique(np.quantile(score, np.linspace(0, 0.995, 200)))
    allowed = [t for t in candidates if (score >= t).mean() <= budget]
    candidates = np.array(allowed) if allowed else candidates[-1:]
    f1 = [binary_scores(truth, score >= t)["f1"] or 0.0 for t in candidates]
    return float(candidates[int(np.argmax(f1))])


def lead_times(positive: np.ndarray, alarm: np.ndarray, mask: np.ndarray,
               horizon: int) -> dict[str, Any]:
    """For each alert run starting in the test part: earliest alarm in the H windows before."""
    starts = np.flatnonzero(onsets(positive) & mask)
    leads = []
    for s in starts:
        before = np.flatnonzero(alarm[max(0, s - horizon):s])
        if len(before):
            leads.append(int(min(horizon, s) - before[0]))
    rate = float(alarm[mask].mean()) if mask.any() else 0.0
    return {"alert_runs": int(len(starts)), "warned": len(leads),
            "distribution": {str(h): leads.count(h) for h in range(1, horizon + 1)},
            "median_lead": float(np.median(leads)) if leads else None,
            "expected_warned_if_random": round(len(starts) * (1 - (1 - rate) ** horizon), 1)}


def bootstrap_gain(truth: np.ndarray, score: np.ndarray, block: int = 48, draws: int = 500,
                   seed: int = 7) -> dict[str, float]:
    """PR-AUC minus base rate with a 90% interval from resampled blocks of consecutive windows
    (neighbouring windows are not independent)."""
    rng = np.random.default_rng(seed)
    n = len(truth)
    block = max(1, min(block, n // 4))
    values = []
    for _ in range(draws):
        starts = rng.integers(0, n - block + 1, size=int(np.ceil(n / block)))
        index = np.concatenate([np.arange(s, s + block) for s in starts])[:n]
        if 0 < truth[index].sum() < n:
            values.append(average_precision_score(truth[index], score[index]) - truth[index].mean())
    low, high = np.quantile(values, [0.05, 0.95]) if values else (0.0, 0.0)
    point = average_precision_score(truth, score) - truth.mean() if 0 < truth.sum() < n else 0.0
    return {"gain": float(point), "low": float(low), "high": float(high), "block_windows": block}


def calibration_bins(truth: np.ndarray, probability: np.ndarray, bins: int = 5) -> list[dict]:
    edges = np.linspace(0, 1, bins + 1)
    out = []
    for lo, hi in zip(edges, edges[1:]):
        inside = (probability >= lo) & (probability < hi if hi < 1 else probability <= 1)
        if inside.any():
            out.append({"range": f"{lo:.1f}-{hi:.1f}", "n": int(inside.sum()),
                        "mean_risk": float(probability[inside].mean()),
                        "observed": float(truth[inside].mean())})
    return out


class RiskModel:
    """A fitted classifier plus a sigmoid calibration learned on validation data."""

    def __init__(self, name: str, estimator: Any, columns: list[str]) -> None:
        self.name, self.estimator, self.columns = name, estimator, columns
        self.calibrator: Optional[tuple[float, float]] = None
        self.slope_at_floor = False

    def raw(self, frame: pd.DataFrame) -> np.ndarray:
        p = np.clip(self.estimator.predict_proba(frame[self.columns])[:, 1], 1e-6, 1 - 1e-6)
        return np.log(p / (1 - p))

    def calibrate(self, frame: pd.DataFrame, truth: np.ndarray) -> None:
        """Platt scaling with a slope that can never be negative, fit on validation only."""
        if not 0 < truth.sum() < len(truth):
            return
        score = self.raw(frame)
        free = LogisticRegression().fit(score[:, None], truth)
        slope = float(free.coef_[0, 0])
        self.slope_at_floor = slope <= MIN_SLOPE
        if self.slope_at_floor:
            # validation shows no usable signal: keep the model's order, flatten the probability
            slope = MIN_SLOPE
            base = float(truth.mean())
            intercept = float(np.log(base / (1 - base)) - slope * score.mean())
        else:
            intercept = float(free.intercept_[0])
        self.calibrator = (slope, intercept)

    def slope(self) -> Optional[float]:
        """Calibration slope; at or below zero it reverses the model's ranking."""
        return None if self.calibrator is None else self.calibrator[0]

    def risk(self, frame: pd.DataFrame) -> np.ndarray:
        score = self.raw(frame)
        if self.calibrator is None:
            return 1 / (1 + np.exp(-score))
        slope, intercept = self.calibrator
        return 1 / (1 + np.exp(-(slope * score + intercept)))


def contributions(model: RiskModel, row: pd.DataFrame, usual: pd.Series,
                  top: int = 4) -> list[dict[str, Any]]:
    """Occlusion: how much the risk drops when one feature is set to its training median."""
    base = float(model.risk(row)[0])
    swapped = pd.concat([row] * len(model.columns), ignore_index=True)
    for i, name in enumerate(model.columns):
        swapped.loc[i, name] = usual[name]
    effect = base - model.risk(swapped)
    order = np.argsort(-effect)[:top]
    return [{"feature": model.columns[i], "effect": round(float(effect[i]), 3),
             "value": _readable(model.columns[i], float(row.iloc[0][model.columns[i]])),
             "usual": _readable(model.columns[i], float(usual[model.columns[i]]))}
            for i in order if effect[i] > 0.001]


def _readable(name: str, value: float) -> float:
    """Undo log1p so explanations show counts."""
    logged = not name.endswith(("_rate", "_slope12")) and name != "bursts_last24"
    return round(float(np.expm1(value)) if logged else value, 3)


def train(windows: pd.DataFrame, components: pd.DataFrame, horizon: int = HORIZON,
          seed: int = 7) -> dict[str, Any]:
    """Fit baseline, logistic regression and boosting; choose on validation; score on test."""
    n = len(windows)
    positive = windows["label_events"].to_numpy() > 0
    y = target(positive, horizon)
    part = splits(n, horizon)
    train_rows = part["train"]
    burst_level = float(np.percentile(windows.loc[train_rows, "errors"], 90))
    train_components = components[train_rows[components["window"].to_numpy()]]
    top = list(train_components.groupby("component")["events"].sum().nlargest(5).index)
    x = features(windows, components, burst_level, top)
    columns = list(x.columns)

    models = [
        RiskModel("logistic regression", make_pipeline(
            StandardScaler(), LogisticRegression(C=0.1, max_iter=5000)), columns),
        RiskModel("gradient boosting", HistGradientBoostingClassifier(
            max_depth=3, learning_rate=0.05, max_iter=150, min_samples_leaf=40,
            random_state=seed), columns),
    ]
    val, test = part["validation"], part["test"]
    report: dict[str, Any] = {}
    for model in models:
        model.estimator.fit(x[train_rows], y[train_rows])
        model.calibrate(x[val], y[val])
        risk = model.risk(x)
        threshold = best_threshold(y[val], risk[val])
        report[model.name] = {
            "validation_pr_auc": float(average_precision_score(y[val], risk[val])),
            "test_pr_auc": float(average_precision_score(y[test], risk[test])),
            "threshold": threshold, "test": binary_scores(y[test], risk[test] >= threshold),
            "brier": float(brier_score_loss(y[test], risk[test])),
            "calibration_slope": model.slope(),
            "calibration_at_floor": model.slope_at_floor,
            "uncalibrated_test_pr_auc": float(average_precision_score(y[test], model.raw(x)[test])),
            "uncalibrated_validation_pr_auc": float(average_precision_score(y[val], model.raw(x)[val]))}
    baseline = x[BASELINE_FEATURE].to_numpy()
    threshold = best_threshold(y[val], baseline[val])
    report["rolling error threshold (baseline)"] = {
        "validation_pr_auc": float(average_precision_score(y[val], baseline[val])),
        "test_pr_auc": float(average_precision_score(y[test], baseline[test])),
        "threshold": float(np.expm1(threshold)),
        "test": binary_scores(y[test], baseline[test] >= threshold), "brier": None}

    chosen = max(models, key=lambda m: report[m.name]["validation_pr_auc"])
    importance = permutation_importance(chosen.estimator, x[val], y[val], n_repeats=5,
                                        random_state=seed, scoring="average_precision")
    order_ = np.argsort(-importance.importances_mean)[:10]
    risk = chosen.risk(x)
    alarm = risk >= report[chosen.name]["threshold"]
    base_rate = float(y[test].mean())
    gain = bootstrap_gain(y[test], risk[test], seed=seed)
    val_gain = report[chosen.name]["validation_pr_auc"] - float(y[val].mean())
    beats = gain["low"] > 0 and val_gain > 0
    quiet = test & ~positive
    rate = float(alarm[test].mean())
    return {
        "model": chosen, "burst_level": burst_level, "top": top, "raw": chosen.raw(x), "x": x, "usual": x[train_rows].median(), "risk": risk, "alarm": alarm,
        "target": y, "split": part, "positive": positive,
        "metrics": {
            "target": f"a labelled alert run starts within the next {horizon} windows",
            "horizon": horizon, "chosen": chosen.name, "features": len(columns),
            "alarm_budget": ALARM_BUDGET,
            "importance_validation": [
                {"feature": columns[i], "pr_auc_drop": float(importance.importances_mean[i])}
                for i in order_],
            "skill": "above chance on validation and test" if beats
            else "not shown: no reliable gain over the base rate",
            "beats_chance": bool(beats), "gain_over_chance": gain,
            "validation_gain": float(val_gain), "base_rate_validation": float(y[val].mean()),
            "windows": {k: int(v.sum()) for k, v in part.items()},
            "positives": {k: int(y[v].sum()) for k, v in part.items()},
            "base_rate_test": base_rate, "models": report,
            "baselines": {
                "flag everything": {"precision": base_rate, "recall": 1.0,
                                    "f1": 2 * base_rate / (1 + base_rate) if base_rate else None,
                                    "false_alarm_rate": 1.0, "pr_auc": base_rate},
                "random, same alarm rate": {
                    "precision": base_rate, "recall": rate,
                    "f1": 2 * base_rate * rate / (base_rate + rate) if base_rate + rate else None,
                    "false_alarm_rate": rate, "pr_auc": base_rate}},
            "lead_time": lead_times(positive, alarm, test, horizon),
            "calibration": calibration_bins(y[test], risk[test]),
            "quiet_windows_only": {
                "n": int(quiet.sum()), "base_rate": float(y[quiet].mean()),
                "pr_auc": float(average_precision_score(y[quiet], risk[quiet]))
                if 0 < y[quiet].sum() else None},
        },
    }


def component_risk(components: pd.DataFrame, n: int, horizon: int = HORIZON) -> dict[str, Any]:
    """One pooled model: does an alert start in this component within H windows?"""
    names = list(components.groupby("component")["events"].sum().nlargest(8).index)
    part = splits(n, horizon)
    frames, truths = [], []
    order = np.arange(n)
    for name in names:
        mine = components[components["component"] == name].set_index("window")
        counts = mine[["events", "errors", "warning", "timeout", "restart"]].reindex(
            order, fill_value=0).astype(float)
        x = pd.DataFrame(index=order)
        for column in counts:
            x[column] = np.log1p(counts[column])
            for span in (6, 24):
                x[f"{column}_sum{span}"] = np.log1p(counts[column].rolling(span, min_periods=1).sum())
        for other in names:
            x[f"is_{other}"] = float(other == name)
        frames.append(x)
        truths.append(target(mine["alerts"].reindex(order, fill_value=0).to_numpy() > 0, horizon))
    x_all = pd.concat(frames, ignore_index=True)
    y_all = np.concatenate(truths)
    masks = {k: np.tile(v, len(names)) for k, v in part.items()}
    model = RiskModel("pooled logistic regression", make_pipeline(
        StandardScaler(), LogisticRegression(C=0.1, max_iter=5000)), list(x_all.columns))
    model.estimator.fit(x_all[masks["train"]], y_all[masks["train"]])
    model.calibrate(x_all[masks["validation"]], y_all[masks["validation"]])
    risk = model.risk(x_all)
    test = masks["test"]
    prior = np.concatenate([np.full(n, t[part["train"]].mean()) for t in truths])
    return {
        "risk": pd.DataFrame({"window": np.tile(order, len(names)),
                              "component": np.repeat(names, n), "risk": risk}),
        "metrics": {"components": names, "test_rows": int(test.sum()),
                    "calibration_slope": model.slope(),
                    "positives": int(y_all[test].sum()),
                    "pr_auc": float(average_precision_score(y_all[test], risk[test])),
                    "base_rate": float(y_all[test].mean()),
                    # knowing only which component this is
                    "prior_only_pr_auc": float(average_precision_score(y_all[test], prior[test]))}}
