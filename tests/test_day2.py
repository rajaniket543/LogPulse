"""Correlation, patterns and levels, recommendation traceability and the advisor. SYNTHETIC."""
from __future__ import annotations

import json
import re

import numpy as np
import pandas as pd
import pytest

from logpulse import advisor, correlate, enrich, recommend, risk
from logpulse.agents.supervisor import run_analysis
from logpulse.state import AnalysisState
from logpulse.synthetic import write_demo, write_openstack_vms


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("day2")
    write_demo(root / "raw")
    write_openstack_vms(root / "raw")
    for name in ("BGL", "OpenStack"):
        run_analysis(AnalysisState(name, str(root / "raw"), str(root / "processed"),
                                   str(root / "reports")))
    return root


def load(root, name, file):
    return json.loads((root / "processed" / name / file).read_text())


def test_grouping_by_ids_and_time():
    frame = pd.DataFrame({"time": [0.0, 1.0, 2.0, 500.0, 501.0],
                          "job_id": ["7", None, "7", "7", None],
                          "node": ["a", "b", "b", "a", "c"]})
    groups = correlate.Groups(frame["time"].to_numpy())
    correlate.link_by_keys(frame, groups, ["job_id", "node"])
    label = groups.labels()
    assert label[0] == label[2] == label[1]  # same job, and node b links the second event
    assert label[3] == label[0]              # job seen again within its 600 s gap
    assert label[4] != label[0]              # nothing shared
    assert len(set(correlate.time_only(frame["time"].to_numpy()))) == 2


def test_a_group_cannot_grow_without_limit():
    times = np.array([0.0, correlate.MAX_SPAN + 1])
    assert not correlate.Groups(times).union(0, 1)


def test_dependency_edges_come_from_shared_keys():
    seen = pd.DataFrame({"request_id": ["r1", "r1", "r2", "r2", "r3"],
                         "service": ["api", "compute", "api", "compute", "api"],
                         "ts": [1, 2, 5, 6, 9]})
    edges = enrich.dependency_edges(seen, "request_id", "same request")
    assert edges == [{"source": "api", "target": "compute", "kind": "same request", "shared": 2,
                      "order_agreement": 1.0}]


def test_correlation_artifacts_group_the_slow_vms(built):
    data = load(built, "OpenStack", "correlations.json")
    assert data["evaluation"]["logpulse"]["purity"] > data["evaluation"]["time_only_baseline"]["purity"]
    table = pd.read_parquet(built / "processed" / "OpenStack" / "timelines.parquet")
    for c in data["candidates"][:5]:
        rows = table[table["candidate"] == c["id"]]
        assert len(rows) and (rows["delta_s"] >= 0).all() and rows["text"].str.len().gt(0).all()


def test_patterns_never_look_ahead():
    rng = np.random.default_rng(0)
    n = 200
    windows = pd.DataFrame({k: rng.poisson(2, n) for k in
                            ("errors", "resource_pressure", "retries", "timeouts", "new_templates")})
    windows["latency_ratio_p95"] = rng.random(n)
    changed = windows.copy()
    changed.loc[120:] = changed.loc[120:] * 50
    pd.testing.assert_frame_equal(risk.signals(windows).iloc[:120], risk.signals(changed).iloc[:120])


def test_levels_use_validation_thresholds():
    score = np.linspace(0, 1, 100)
    thresholds = risk.level_thresholds(score)
    assert risk.level_of(1.0, thresholds) == "High" and risk.level_of(0.0, thresholds) == "Low"
    assert abs(np.mean(score >= thresholds["High"]) - risk.HIGH_BUDGET) <= 0.02


@pytest.mark.parametrize("name", ["BGL", "OpenStack"])
def test_every_recommendation_traces_to_a_risk_and_evidence(built, name):
    predictions = {p["id"]: p for p in load(built, name, "predictions.json")["predictions"]}
    found = load(built, name, "recommendations.json")["recommendations"]
    assert predictions and found
    rules = {r["id"] for r in recommend.load_rules()}
    for r in found:
        p = predictions[r["prediction"]]
        assert r["rule"] in rules and r["why_fired"] and r["steps"]
        assert r["evidence"] and set(r["evidence"]) <= {e["ref"] for e in p["evidence"]}
        assert r["confidence"] in ("low", "medium", "high") and r["verify_first"]
    for p in predictions.values():
        assert p["level"] in risk.LEVELS and "patterns" in p and "correlated" in p


def test_a_rule_without_its_evidence_does_not_fire():
    rule = next(r for r in recommend.load_rules() if r["id"] == "os-build-stalled-spawn")
    lines = ["Attempting claim"]
    assert recommend.match(rule, "OpenStack", {"stalled_lifecycle"}, "", lines)
    assert recommend.match(rule, "OpenStack", set(), "", lines) is None
    assert recommend.match(rule, "OpenStack", {"stalled_lifecycle"}, "", []) is None
    assert recommend.match(rule, "BGL", {"stalled_lifecycle"}, "", lines) is None


def test_feedback_is_stored_locally(tmp_path):
    recommend.record_feedback(tmp_path, "BGL", "bgl-lustre", "P1", True)
    recommend.record_feedback(tmp_path, "BGL", "bgl-lustre", "P1", False)
    rows = [json.loads(x) for x in (tmp_path / "feedback.jsonl").read_text().splitlines()]
    assert [r["useful"] for r in rows] == [True, False]


QUESTIONS = ["What is wrong with my logs?", "Why is CPU high?", "What should I do?",
             "Which service is riskiest right now?", "What happened before the failure?",
             "Show evidence for the top risk", "What is the root cause?", "search for claim"]


def store(built):
    return advisor.Store(built / "reports", built / "processed")


@pytest.mark.parametrize("dataset", ["BGL", "OpenStack"])
def test_advisor_numbers_all_come_from_tools(built, dataset):
    context = None
    for question in QUESTIONS:
        a = advisor.ask(question, dataset, store(built), context)
        context = a["context"]
        known = json.dumps(a["tool_results"], default=str).replace(",", "")
        for number in re.findall(r"\d+(?:\.\d+)?", a["answer"].replace(",", "")):
            assert number in known, (question, number)
        assert a["grounded"] and a["trace"][0]["step"] == "route"


def test_advisor_is_honest_about_cpu_and_unsupported_questions(built):
    cpu = advisor.ask("Why is CPU high?", "OpenStack", store(built))
    assert "no CPU measurements" in cpu["answer"] and "host metrics" in cpu["answer"]
    other = advisor.ask("What is the monthly cost?", "OpenStack", store(built))
    assert other["intent"] == "unsupported" and not other["citations"]


def test_advisor_keeps_context_between_questions(built):
    first = advisor.ask("Show evidence for P2", "OpenStack", store(built))
    follow = advisor.ask("What should I do?", "OpenStack", store(built), first["context"])
    assert first["context"]["prediction"] == "P2" and "For P2" in follow["answer"]


def test_llm_path_with_a_mocked_client(built):
    def good(prompt):
        return "riskiest" if prompt.startswith("Classify") else "Here is where the risk is."

    def inventing(prompt):
        return "riskiest" if prompt.startswith("Classify") else "The risk is 99.7 percent."

    def broken(prompt):
        raise OSError("no network")

    ok = advisor.ask("hmm?", "BGL", store(built), client=good)
    assert ok["intent"] == "riskiest" and ok["answer"] == "Here is where the risk is."
    bad = advisor.ask("hmm?", "BGL", store(built), client=inventing)
    assert "99.7" not in bad["answer"] and "rejected" in bad["trace"][-2]["detail"]
    down = advisor.ask("which service is at risk", "BGL", store(built), client=broken)
    assert down["routed_by"].startswith("keyword") and down["grounded"]


def test_llm_settings_from_the_environment(monkeypatch):
    from logpulse import llm

    for key in ("LLM_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "LLM_PROVIDER",
                "LLM_MODEL", "LLM_BASE_URL"):
        monkeypatch.delenv(key, raising=False)
    assert llm.settings() is None
    monkeypatch.setenv("LLM_API_KEY", "sk-ant-test")
    assert llm.settings()["provider"] == "anthropic"
    monkeypatch.setenv("LLM_API_KEY", "other")
    monkeypatch.setenv("LLM_BASE_URL", "http://localhost:9/")
    assert llm.settings() == {"key": "other", "provider": "openai", "model": "gpt-4o-mini",
                              "base": "http://localhost:9"}


def test_the_graph_answers_a_question_after_analysing(built):
    state = run_analysis(AnalysisState("BGL", str(built / "raw"), str(built / "processed"),
                                       str(built / "reports"), question="What should I do?"))
    assert state.query.answer
    assert any(s.agent == "Advisor Agent" for s in state.trace)


def test_command_center_moment_is_held_out_and_its_lines_are_recent(tmp_path):
    from logpulse import exports

    starts = pd.date_range("2026-01-01", periods=20, freq="h")
    pd.DataFrame({"start": starts, "volume": 1, "fit_events": [1] * 10 + [0] * 10}).to_csv(
        tmp_path / "windows.csv", index=False)
    # the riskiest window of all (3) is in training and must not be chosen
    pd.DataFrame({"window": [3, 12, 19], "component": "api", "events": 1, "errors": 0,
                  "health": 100, "risk": [0.99, 0.5, 0.1], "risk_kind": "x"}).to_parquet(
        tmp_path / "health.parquet", index=False)
    pd.DataFrame({"ts": [starts[2], starts[12]], "level": ["FATAL", "INFO"], "component": "api",
                  "source_file": "a.log", "line_no": [1, 2], "message": ["old", "recent"]}
                 ).to_parquet(tmp_path / "events.parquet", index=False)
    exports.command_moments({"grid": {"width": 3600}, "split": {"kind": "time"}}, tmp_path)
    risk = json.loads((tmp_path / "command_center.json").read_text())["moments"]["risk"]
    assert risk["window"] == 12
    assert [line for lines in risk["lines"].values() for line in lines] == ["a.log:2  INFO recent"]


def test_top_risk_ignores_ground_truth():
    base = {"level": "High", "probability": 0.5, "time": "2026-01-01"}
    items = [{**base, "id": "P1", "labelled": True},
             {**base, "id": "P2", "probability": 0.6, "labelled": False},
             {**base, "id": "P3", "level": "Medium", "probability": 0.9}]
    assert [p["id"] for p in advisor.ranked(items)] == ["P2", "P1", "P3"]
    assert advisor.top_prediction(items)["id"] == "P2"
