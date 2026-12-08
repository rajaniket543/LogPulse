"""Verdict rules, re-flagging and the ban on hard-coded results. SYNTHETIC inputs only."""
from __future__ import annotations

import copy
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from logpulse import anomaly, insights, reflag
from logpulse.config import Config

REPO = Path(__file__).resolve().parents[1]


def test_reflagging_reproduces_the_detector():
    rng = np.random.default_rng(1)
    n = 600
    table = pd.DataFrame({name: rng.poisson(3, n).astype(float) for name in anomaly.METRICS})
    table.loc[100:104, ["errors", "restarts"]] = 80
    table.loc[300, "errors"] = 90
    for name in ("error_rate", "warn_rate", "key_rate"):
        table[name] = rng.random(n) * 0.1
    table["latency_ratio_p95"] = rng.random(n)
    table["latency_n"], table["fatals"], table["unique_templates"] = 5, 0, 4
    fit = np.arange(n) < 360
    scores, _ = reflag.window_scores(table, Config(), fit)
    for z, k in ((1.5, 2), (3.5, 3), (8.0, 1)):
        cfg = Config(z_threshold=z, consecutive_k=k)
        expected = [(e["start"], e["end"], e["kind"])
                    for e in anomaly.detect(table, cfg, fit)["episodes"]]
        found = [(e["start"], e["end"], e["kind"])
                 for e in reflag.episodes(scores, z, k, cfg.min_signals)]
        assert found == expected


def early(warned, runs):
    return {"evaluation": {"early_warning": {"runs_with_prior_warning": warned,
                                             "positive_runs": runs,
                                             "trend_warnings_in_test": 3}}}


@pytest.mark.parametrize("warned,rating", [(0, "Weak"), (40, "Partial"), (90, "Strong")])
def test_early_warning_rating(warned, rating):
    assert insights.early_warning(early(warned, 100), {})["rating"] == rating


def forecast(trend_mae, right):
    method = {"validation_mae": 1.0, "test_mae": trend_mae, "time_to_failure": {
        "precision": right / 10, "correct_within_tolerance": right, "estimates": 10}}
    last = {**method, "test_mae": 2.0}
    return {"methods": {"last value (baseline)": last, "damped Holt": method}}


def test_forecast_wording_changes_with_the_error():
    bad, good = forecast(3.0, 9), forecast(1.0, 9)
    assert insights.forecast_rating(bad) == "Weak" and "does not work" in insights.forecast_verdict(bad)
    assert insights.forecast_rating(good) == "Strong" and "mostly right" in insights.forecast_verdict(good)
    reason = insights.forecasting({}, {"forecast": good})["reason"]
    assert "lower than" in reason


def test_root_cause_rating_uses_held_out_incidents():
    base = {"with_alerts": 100, "top1": 90, "most_errors_baseline": 89}
    analysis = {"rootcause": {"windows": {**base, "most_errors_baseline": 10}, "windows_test": base,
                              "windows_fit": base}}
    assert insights.root_cause({}, analysis)["rating"] == "Weak"
    better = copy.deepcopy(analysis)
    better["rootcause"]["windows_test"]["most_errors_baseline"] = 50
    assert insights.root_cause({}, better)["rating"] == "Strong"
    assert "training" in insights.rootcause_caution(analysis["rootcause"])


def test_cautions_appear_only_when_the_numbers_call_for_them():
    quality = {"error_events": 100, "error_events_in_stack_traces": 90, "stack_traces": 3}
    assert "3 stack traces" in insights.stack_trace_caution(quality)
    assert insights.stack_trace_caution({**quality, "error_events_in_stack_traces": 5}) is None
    assert "Only 4 VMs" in insights.vm_caveat(4)
    assert "Only" not in insights.vm_caveat(400)


def test_document_sections_are_found():
    text = (REPO / "docs" / "ARCHITECTURE.md").read_text()
    assert "7.1" in insights.doc_section(text, "7")
    assert "test_" in insights.doc_section(text, "5.2")


FORBIDDEN = [r"\b4 VMs\b", r"\b4 listed\b", r"\b4 labelled\b", r"\bof 4\b",
             r"Detection works", r"does not work well on this data", r"It does not work",
             r"no demonstrated skill", r"does not beat chance", r"barely beats a one-line",
             r"adds little", r"about as good as picking"]


def test_no_hard_coded_counts_or_verdicts():
    files = [*(REPO / "app").glob("*.py"), *(REPO / "src").rglob("*.py"),
             *(REPO / "scripts").glob("*.py")]
    found = [f"{path.relative_to(REPO)}: {pattern}" for path in files for pattern in FORBIDDEN
             if re.search(pattern, path.read_text(encoding="utf-8"))]
    assert not found


def test_a_click_opens_the_matching_episode():
    import sys

    pytest.importorskip("plotly")
    sys.path.insert(0, str(REPO / "app"))
    try:
        from story import clicked_episode
    finally:  # app modules remember their data folder: leave none behind for other tests
        sys.path.remove(str(REPO / "app"))
        for name in ("story", "story_charts", "viewer_data", "charts_ui"):
            sys.modules.pop(name, None)

    assert clicked_episode([7], 10) == 7 and clicked_episode([[3]], 10) == 3
    assert clicked_episode([-1], 10) == 0 and clicked_episode([None], 10) == 0
    assert clicked_episode([], 10) == 0
