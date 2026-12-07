"""Every dashboard page on SYNTHETIC outputs of both dataset shapes, plus bundle mode."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
import streamlit as st  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402

from logpulse.agents.supervisor import run_analysis  # noqa: E402
from logpulse.report import write_day1  # noqa: E402
from logpulse.state import AnalysisState  # noqa: E402
from logpulse.synthetic import write_demo, write_openstack_vms  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
SECTIONS = ["Summary", "Data and Exploration", "Key Events and Metrics", "Anomaly Detection",
            "Early Warning", "OpenStack VM Timing", "Evaluation", "Root Cause",
            "Predictions and Explanations", "Agent Trace and Limits"]
LIVE = ["Command Center", "Incident View", "Advisor"]
PAGES = LIVE + SECTIONS + ["Overview", "Replay", "Day 1 Details"]
DATASETS = ["BGL", "OpenStack", "Apache"]  # window labels, VM labels, unlabelled


@pytest.fixture(scope="module")
def home(tmp_path_factory):
    root = tmp_path_factory.mktemp("home")
    write_demo(root / "raw")
    write_openstack_vms(root / "raw")
    (root / "raw" / "Apache").mkdir(parents=True)
    shutil.copy(REPO / "tests" / "fixtures" / "synthetic_apache.log",
                root / "raw" / "Apache" / "synthetic_Apache.log")
    for name in DATASETS:
        run_analysis(AnalysisState(name, str(root / "raw"), str(root / "data" / "processed"),
                                   str(root / "reports")))
    write_day1(root / "reports", [])
    (root / "docs").mkdir()
    shutil.copy(REPO / "docs" / "ARCHITECTURE.md", root / "docs")
    for folder in ("app", "scripts", ".streamlit"):
        shutil.copytree(REPO / folder, root / folder)
    return root


def open_page(root, dataset, page, monkeypatch):
    monkeypatch.setenv("LOGPULSE_BUNDLE", str(root))
    for name in ("viewer_data", "day1_viewer", "charts_ui", "story", "story_view",
                 "story_charts", "day2"):
        sys.modules.pop(name, None)
    st.cache_data.clear()
    app = AppTest.from_file(str(root / "app" / "app.py"), default_timeout=60)
    app.query_params["dataset"] = dataset
    app.query_params["page"] = page
    return app.run()


@pytest.mark.parametrize("dataset", DATASETS)
@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders(home, dataset, page, monkeypatch):
    app = open_page(home, dataset, page, monkeypatch)
    assert not app.exception, [e.value for e in app.exception]
    assert not app.error
    assert app.title[0].value == f"LogPulse · {dataset} · {page}"
    assert not [i.value for i in app.info if i.value.startswith("Run ")]


def read(root, dataset, name):
    return json.loads((root / "reports" / dataset / name).read_text())


def titles(app):
    return [json.loads(c.proto.spec)["layout"]["title"]["text"] for c in app.get("plotly_chart")]


def ratings(app):
    return " ".join(h.proto.body for h in app.get("html") if "Confidence" in h.proto.body)


@pytest.mark.parametrize("dataset", ["BGL", "OpenStack"])
def test_headline_numbers_equal_the_json_files(home, dataset, monkeypatch):
    app = open_page(home, dataset, "Summary", monkeypatch)
    shown = {m.label: m.value for m in app.metric}
    metrics, analysis = read(home, dataset, "metrics.json"), read(home, dataset, "analysis.json")
    assert shown[f"{dataset} · Lines processed"] == f"{metrics['parse']['lines_processed']:,}"
    assert shown[f"{dataset} · Parse rate"] == f"{metrics['parse']['parse_rate']:.2%}"
    assert shown[f"{dataset} · Templates"] == f"{metrics['templates']['templates']:,}"
    assert shown[f"{dataset} · Anomalies found"] == f"{metrics['anomalies']['total']:,}"
    assert shown[f"{dataset} · Early warnings"] == f"{metrics['trend_warnings']:,}"
    assert shown[f"{dataset} · Held-out F1"] == f"{metrics['evaluation']['test']['f1']:.3f}"
    if "vm" in metrics["evaluation"]:
        vm = metrics["evaluation"]["vm"]
        life = vm["methods"]["lifecycle timing"]
        assert shown[f"{dataset} · Listed VMs caught"] == f"{life['tp']} of {vm['positive']}"
    app = open_page(home, dataset, "Predictions and Explanations", monkeypatch)
    made = analysis["predictions"]
    assert f"{made['correct']} of {made['count']} alarms" in titles(app)[0]


def test_sensitivity_control_updates_the_metrics(home, monkeypatch):
    app = open_page(home, "BGL", "Anomaly Detection", monkeypatch)
    recorded = read(home, "BGL", "metrics.json")["evaluation"]
    params = recorded["params"]
    label = f"at z={params['z_threshold']:g}, k={params['consecutive_k']}"
    shown = {m.label: m.value for m in app.metric}
    assert shown[f"F1 {label}"] == f"{recorded['test']['f1']:.3f}"  # same as the recorded run
    before = [m.value for m in app.metric]
    app.select_slider(key="BGL-3-z").set_value(0.5)  # low z lets ordinary noise through
    app.select_slider(key="BGL-3-k").set_value(1).run()
    assert not app.exception
    assert any(m.label == "F1 at z=0.5, k=1" for m in app.metric)
    assert [m.value for m in app.metric] != before


def test_stepper_moves_between_sections(home, monkeypatch):
    app = open_page(home, "BGL", "Summary", monkeypatch)
    app.button(key="next-top").click().run()
    assert app.title[0].value == f"LogPulse · BGL · {SECTIONS[1]}"
    app.button(key="back-top").click().run()
    assert app.title[0].value == "LogPulse · BGL · Summary"


def test_verdicts_follow_the_numbers(home, monkeypatch, tmp_path):
    """The same pages, with different numbers in a copy of the artifacts."""
    copy = tmp_path / "copy"
    shutil.copytree(home, copy)
    analysis = read(copy, "BGL", "analysis.json")
    metrics = read(copy, "BGL", "metrics.json")
    pred = analysis["prediction"]
    chosen = pred["models"][pred["chosen"]]

    def render(auc, flat, detector_f1):
        chosen.update(test_pr_auc=auc, calibration_slope=1.0, calibration_at_floor=flat)
        pred.update(beats_chance=auc > 0.5, validation_gain=0.1 if auc > 0.5 else -0.1,
                    gain_over_chance={"gain": auc - 0.4, "low": auc - 0.5, "high": auc - 0.3})
        pred["base_rate_test"] = 0.4
        pred["models"]["rolling error threshold (baseline)"]["test_pr_auc"] = 0.45
        metrics["evaluation"]["test"]["f1"] = detector_f1
        metrics["evaluation"]["baselines"]["flag_everything"]["f1"] = 0.3
        (copy / "reports" / "BGL" / "analysis.json").write_text(json.dumps(analysis))
        (copy / "reports" / "BGL" / "metrics.json").write_text(json.dumps(metrics))
        app = open_page(copy, "BGL", "Summary", monkeypatch)
        assert not app.exception
        return ratings(app), " ".join(titles(app)), " ".join(m.value for m in app.markdown)

    table, headline, text = render(0.9, False, 0.8)
    assert "LogPulse beats the baselines" in headline and "no usable signal" not in text
    assert "test PR-AUC 0.900" in table and "no reliable skill" not in table
    table, headline, text = render(0.38, False, 0.1)
    assert "does not beat the baselines" in headline and "no reliable skill" in table
    table, headline, text = render(0.9, True, 0.8)
    assert "no usable signal" in text


def test_advisor_chat_keeps_context_and_replay_steps(home, monkeypatch):
    app = open_page(home, "OpenStack", "Advisor", monkeypatch)
    app.chat_input[0].set_value("Show evidence for P2").run()
    app.chat_input[0].set_value("What should I do?").run()
    assert not app.exception and len(app.chat_message) == 4
    assert any("For P2" in m.value for m in app.markdown)
    app = open_page(home, "OpenStack", "Command Center", monkeypatch)
    for _ in range(3):
        app.button(key="OpenStack-replay-step").click().run()
    assert not app.exception
    assert any(m.label == "Time since first warning" for m in app.metric)
    app = open_page(home, "BGL", "Replay", monkeypatch)
    app.slider(key="BGL-slider").set_value(3).run()
    assert not app.exception


def test_incident_view_shows_why_what_next_and_lines(home, monkeypatch):
    app = open_page(home, "OpenStack", "Incident View", monkeypatch)
    text = " ".join(m.value for m in app.markdown) + " ".join(h.value for h in app.subheader)
    for part in ("1. Why", "2. Correlated events", "3. Root-cause evidence", "4. What to do",
                 "5. Raw lines", "Verify first", "Do not assume"):
        assert part in text, part
    assert any(".log:" in c.value for c in app.code)


def test_bundle_runs_every_section_and_exports(home, monkeypatch, tmp_path):
    for folder in ("scripts", "app", "reports", "data", "docs"):
        shutil.copytree(home / folder, tmp_path / folder)
    done = subprocess.run([sys.executable, str(tmp_path / "scripts" / "make_bundle.py")],
                          capture_output=True, text=True, env={"PATH": "/usr/bin:/bin"})
    assert done.returncode == 0, done.stdout + done.stderr
    bundle = tmp_path / "demo" / "bundle"
    assert not list(bundle.rglob("events.parquet")) and not list(bundle.rglob("*.log"))
    assert sum(p.stat().st_size for p in bundle.rglob("*") if p.is_file()) < 50e6
    shutil.copytree(home / "app", bundle / "app")
    for dataset in DATASETS:
        for page in LIVE + SECTIONS + ["Day 1 Details"]:
            app = open_page(bundle, dataset, page, monkeypatch)
            assert not app.exception, (dataset, page, [e.value for e in app.exception])
            assert not [i.value for i in app.info if i.value.startswith("Run ")]
    env = {"PATH": "/usr/bin:/bin", "LOGPULSE_BUNDLE": str(bundle)}
    script = str(bundle / "app" / "build_static.py")
    for arguments in ([], ["--summary", "BGL"]):
        done = subprocess.run([sys.executable, script, *arguments], capture_output=True,
                              text=True, env=env)
        assert done.returncode == 0, done.stdout + done.stderr
    page = (bundle / "reports" / "day1_viewer.html").read_text()
    for number, title in enumerate(SECTIONS, 1):
        assert f"{number}. {title}" in page
    assert "Command Center" in page and "Incident View" in page
    assert "<script src=" not in page  # self-contained
    assert "Confidence" in (bundle / "reports" / "summary_BGL.html").read_text()
