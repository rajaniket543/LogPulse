from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from logpulse import anomaly, evaluate_labeled as evaluate
from logpulse.config import Config
from logpulse.metrics import Grid, choose_line_window, choose_window

CFG = Config()


@pytest.mark.parametrize("span", [900, 3600, 86400, 7 * 86400, 215 * 86400, 5 * 365 * 86400])
def test_window_sizing_stays_in_range(span):
    count = span / choose_window(span, CFG)
    assert CFG.min_windows <= count <= CFG.max_windows


def test_window_sizing_edge_cases():
    assert choose_window(30, CFG) == 1
    assert choose_line_window(500, CFG) == 10
    assert choose_line_window(1_000_000, CFG) == 1000


def make_table(n=200, **spikes):
    """Flat baseline; keyword args map metric -> {window: value}."""
    table = pd.DataFrame({"window": range(n), "volume": 100, "errors": 0, "fatals": 0,
                          "warns": 0, "key_events": 0, "restarts": 0, "unique_templates": 5,
                          "new_templates": 0, "latency_n": 0, "label_events": 0,
                          "labeled_events": 100, "timeouts": 0, "retries": 0,
                          "connection_failures": 0, "slow_requests": 0,
                          "resource_pressure": 0})
    table["latency_p95"] = np.nan
    table["latency_ratio_p95"] = np.nan
    for metric, values in spikes.items():
        for window, value in values.items():
            table.loc[window, metric] = value
    for rate, count in (("error_rate", "errors"), ("warn_rate", "warns"),
                        ("key_rate", "key_events")):
        table[rate] = table[count] / table["volume"]
    return table


def kinds(table):
    return [(e["start"], e["end"], e["kind"]) for e in anomaly.detect(table, CFG)["episodes"]]


def test_single_signal_single_window_is_a_transient_spike():
    assert kinds(make_table(errors={100: 40})) == [(100, 100, "transient_spike")]
    assert kinds(make_table(volume={100: 900})) == [(100, 100, "transient_spike")]


def test_two_signals_make_an_anomaly():
    assert kinds(make_table(errors={100: 40}, volume={100: 900})) == [(100, 100, "anomaly")]


def test_k_consecutive_windows_make_an_anomaly():
    assert kinds(make_table(errors={100: 40, 101: 40, 102: 40})) == [(100, 102, "anomaly")]
    assert kinds(make_table(errors={100: 40, 101: 40}))[0][2] == "transient_spike"


def test_flat_series_is_quiet():
    detection = anomaly.detect(make_table(), CFG)
    assert detection["episodes"] == []
    assert anomaly.early_warnings(make_table(), detection, CFG) == []


def test_rising_trend_warns_before_the_anomaly():
    ramp = {100 + i: i for i in range(15)}
    ramp.update({115 + i: 60 for i in range(5)})
    table = make_table(errors=ramp)
    detection = anomaly.detect(table, Config(z_threshold=13, ewma_k=13))
    warnings = anomaly.early_warnings(table, detection, CFG)
    first = warnings[0]
    assert 100 <= first["raised"] < first["next_anomaly_start"]
    assert first["lead_windows"] > 0
    assert "errors" in first["metrics"]


def test_mann_kendall():
    assert anomaly.mann_kendall(np.arange(12.0))[1] < 0.001
    assert anomaly.mann_kendall(np.ones(12))[1] == 1.0
    assert anomaly.mann_kendall(np.arange(12.0)[::-1])[1] == 1.0


def labelled_table():
    errors = {w: 40 for w in (50, 51, 52, 53, 170, 171, 172, 173)}
    table = make_table(errors=errors)
    table["label_events"] = table["errors"]
    table["fit_events"] = np.where(table.index < 120, table["volume"], 0)
    return table


def run(table):
    grid = Grid(0.0, 60.0, 200, "seconds")
    cfg, train_f1 = evaluate.tune(table, CFG)
    fit, _ = evaluate.split_masks(table)
    detection = anomaly.detect(table, cfg, fit)
    warnings = anomaly.early_warnings(table, detection, cfg)
    return evaluate.evaluate(table, grid, detection, warnings, cfg, train_f1)


def test_temporal_split_has_no_leakage():
    clean = run(labelled_table())
    assert clean["tuned"] and clean["windows"] == {"fit": 120, "test": 80, "test_positive": 4}
    assert clean["test"]["f1"] == 1.0
    assert clean["baselines"]["flag_everything"]["f1"] == pytest.approx(2 * 0.05 / 1.05)
    assert clean["baselines"]["random_same_rate"]["precision"] == 0.05
    assert clean["incidents"] == {"positive_runs": 1, "detected": 1, "median_delay_windows": 0.0}

    # wildly different test data must not change anything chosen on the fit part
    changed = labelled_table()
    changed.loc[130:, ["errors", "volume", "label_events", "fit_events"]] = [90, 5000, 0, 0]
    other = run(changed)
    assert other["params"] == clean["params"] and other["train_f1"] == clean["train_f1"]
    fit = evaluate.split_masks(changed)[0]
    assert anomaly.baseline(changed, fit) == anomaly.baseline(labelled_table(), fit)


def test_isolated_alerts_can_be_tuned_for():
    table = labelled_table()
    table["errors"] = 0
    table.loc[[20, 40, 60, 80, 150], "errors"] = 1
    table["error_rate"] = table["errors"] / table["volume"]
    table["label_events"] = table["errors"]
    # only possible with k=1; the default grid keeps the spike rule (k of 2 or 3)
    assert evaluate.tune(table, CFG)[0].consecutive_k in (2, 3)
    chosen, _ = evaluate.tune(table, CFG, (1,))
    assert chosen.min_events == 1
    rows = evaluate.compare_k(table, CFG)
    assert [r["k"] for r in rows] == [1, 2, 3]
    assert rows[0]["recall"] == 1.0 and rows[1]["recall"] == 0.0
    assert rows[1]["suppressed_windows_that_were_positive"] == 1


def test_scores():
    truth = np.array([True, True, False, False])
    pred = np.array([True, False, True, False])
    result = evaluate.scores(truth, pred)
    assert (result["precision"], result["recall"], result["f1"]) == (0.5, 0.5, 0.5)
    assert result["false_alarm_rate"] == 0.5
    assert evaluate.scores(np.zeros(3, bool), np.zeros(3, bool))["f1"] is None
