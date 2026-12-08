"""Each agent alone and the whole graph, on SYNTHETIC data of both dataset shapes."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from logpulse import evidence_graph, forecast, predict, recommend, vmrisk
from logpulse.agents.advisor import AdvisorAgent
from logpulse.agents.correlation import CorrelationAgent
from logpulse.agents.ingestion import DetectionAgent, EnrichmentAgent, IngestionAgent
from logpulse.agents.prediction import PredictionAgent
from logpulse.agents.recommendation import RecommendationAgent
from logpulse.agents.rootcause import RootCauseAgent
from logpulse.agents.supervisor import AGENTS, route, run_analysis
from logpulse.state import AnalysisState
from logpulse.synthetic import write_demo, write_openstack_vms


def make_state(root, dataset, **kwargs):
    return AnalysisState(dataset, str(root / "raw"), str(root / "processed"),
                         str(root / "reports"), **kwargs)


@pytest.fixture(scope="module")
def bgl_root(tmp_path_factory):
    root = tmp_path_factory.mktemp("bgl")
    write_demo(root / "raw")
    return root


@pytest.fixture(scope="module")
def os_root(tmp_path_factory):
    root = tmp_path_factory.mktemp("openstack")
    write_openstack_vms(root / "raw")
    return root


def test_eight_agents_with_roles_and_tools():
    assert len({cls.name for cls in AGENTS.values()}) == 8
    for cls in AGENTS.values():
        assert cls.name and cls.role and cls.tools


def test_each_agent_alone_in_order(bgl_root):
    state = make_state(bgl_root, "BGL", question="what's with your logs?")
    expected = [("ingestion", IngestionAgent), ("enrichment", EnrichmentAgent),
                ("detection", DetectionAgent), ("rootcause", RootCauseAgent),
                ("correlation", CorrelationAgent), ("prediction", PredictionAgent),
                ("recommendation", RecommendationAgent), ("query", AdvisorAgent)]
    for field, cls in expected:
        assert route(state) == field  # the supervisor would pick exactly this one
        before = len(state.trace)
        cls().run(state)
        assert getattr(state, field) is not None
        assert any(s.agent == cls.name and s.reason for s in state.trace[before:])
    assert route(state) == "end"
    assert state.ingestion.parse_rate == 1.0 and state.detection.labeled
    assert state.rootcause.incidents > 0
    assert state.prediction.kind == "window_model"
    assert state.explanation.unverified == 0 and state.query.citations


def test_graph_end_to_end_window_dataset(bgl_root):
    state = run_analysis(make_state(bgl_root, "BGL"))
    assert state.ingestion.reused  # second run uses the cached Day 1 artifacts
    out = bgl_root / "processed" / "BGL"
    for name in ("rootcause.json", "prediction.json", "forecast.json", "predictions.json",
                 "health.parquet", "risk_windows.parquet"):
        assert (out / name).is_file(), name
    predictions = json.loads((out / "predictions.json").read_text())["predictions"]
    for p in predictions:
        assert p["why"] and p["actions"] and p["reliability"] and p["outcome"]
    trace = json.loads((bgl_root / "reports" / "BGL" / "agent_trace.json").read_text())
    assert {s["agent"] for s in trace} >= {"Supervisor", "Failure Prediction Agent"}
    assert (bgl_root / "reports" / "BGL" / "analysis.json").is_file()


def test_graph_end_to_end_openstack_shape(os_root):
    state = run_analysis(make_state(os_root, "OpenStack"))
    assert state.detection.kind == "vm_labels" and state.prediction.kind == "vm_progress"
    out = os_root / "processed" / "OpenStack"
    risk = json.loads((out / "vm_risk.json").read_text())
    assert risk["against_labels"]["tp"] == 2 and risk["against_labels"]["fn"] == 0
    assert risk["median_lead_s"] > 0
    causes = json.loads((out / "rootcause.json").read_text())["vm_incidents"]
    listed = [i for i in causes if i["labelled"]]
    assert all(i["ranking"][0]["step"] == "image to hypervisor start" for i in listed)
    assert any(n["type"] == "request" for n in listed[0]["graph"]["nodes"])
    predictions = json.loads((out / "predictions.json").read_text())["predictions"]
    assert predictions and state.explanation.unverified == 0


def frame(n=400, seed=0):
    rng = np.random.default_rng(seed)
    windows = pd.DataFrame({name: rng.poisson(3, n) for name in predict.COUNTS})
    windows["error_rate"] = windows["errors"] / (windows["volume"] + 1)
    windows["warn_rate"] = windows["warns"] / (windows["volume"] + 1)
    windows["label_events"] = (rng.random(n) < 0.1).astype(int)
    components = pd.DataFrame({"window": np.arange(n), "component": "KERNEL",
                               "events": rng.poisson(5, n), "errors": rng.poisson(1, n)})
    return windows, components


def test_features_use_neither_labels_nor_the_future():
    windows, components = frame()
    first = predict.features(windows, components, 5.0, ["KERNEL"])
    relabelled = windows.assign(label_events=1 - windows["label_events"])
    pd.testing.assert_frame_equal(first, predict.features(relabelled, components, 5.0, ["KERNEL"]))
    changed = windows.copy()
    changed.loc[200:, predict.COUNTS] = 999
    later = predict.features(changed, components, 5.0, ["KERNEL"])
    pd.testing.assert_frame_equal(first.iloc[:200], later.iloc[:200])
    assert not [c for c in first if "label" in c or "alert" in c]


def test_target_and_split():
    positive = np.array([0, 0, 1, 1, 0, 0, 1, 0], dtype=bool)
    assert predict.onsets(positive).tolist() == [False, False, True, False, False, False, True, False]
    assert predict.target(positive, 2).tolist() == [True, True, False, False, True, True, False, False]
    part = predict.splits(100, 6)
    assert np.flatnonzero(part["train"]).max() == 53
    assert np.flatnonzero(part["validation"]).min() == 60
    assert np.flatnonzero(part["test"]).min() == 80


def test_alarm_budget_forbids_always_on():
    truth = np.ones(100, dtype=bool)
    score = np.linspace(0, 1, 100)
    threshold = predict.best_threshold(truth, score)
    assert (score >= threshold).mean() <= predict.ALARM_BUDGET


def test_ranking_ignores_the_future():
    rows = pd.DataFrame({"window": [5, 6, 9], "component": ["A", "B", "C"],
                         "errors": [10, 2, 500], "events": [10, 2, 500],
                         "bad_ts": [100.0, 200.0, 300.0], "ts": [100.0, 200.0, 300.0]})
    ranked = evidence_graph.rank(rows, 6, {})
    assert [r["component"] for r in ranked] == ["A", "B"]  # C happens after the anomaly


def test_vm_alarm_uses_only_what_is_visible():
    fitted = {"builds": np.linspace(18, 22, 200), "crossing": 21.9, "limit_build": 21.96,
              "limit_start": 14.6, "median_start": 13.0, "median_build": 20.0}
    assert vmrisk.alarm(fitted, 20.0, 13.0) is None
    late = vmrisk.alarm(fitted, 42.0, 35.0)
    assert late["at"] == 14.6 and late["rule"].startswith("no 'VM Started'")
    assert vmrisk.probability(fitted, 30.0) == 1.0


def test_forecast_follows_a_ramp_and_scores_itself():
    series = np.arange(30.0)
    assert forecast.linear(series, 3).tolist() == pytest.approx([30, 31, 32])
    result = forecast.run(pd.Series(np.tile([0, 0, 1, 2, 4, 8, 16, 30, 4, 0], 60)))
    assert set(result["methods"]) == set(forecast.METHODS)
    assert 0 <= result["interval_80_coverage"] <= 1


def test_llm_text_must_be_grounded():
    facts = "Risk 43% at BGL.log:10"
    assert recommend.grounded("The risk is 43% (BGL.log:10).", facts, {"BGL.log:10"})
    assert not recommend.grounded("The risk is 90%.", facts, {"BGL.log:10"})
    assert not recommend.grounded("See BGL.log:11.", facts, {"BGL.log:10"})
    assert recommend.polish(facts, set(), use_llm=False) == (facts, False)
    assert "Lustre" in recommend.actions(["Lustre mount FAILED"])[0]
