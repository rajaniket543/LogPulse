"""Every dashboard page on SYNTHETIC outputs of both dataset shapes, plus bundle mode."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from logpulse.agents.supervisor import run_analysis  # noqa: E402
from logpulse.report import write_day1  # noqa: E402
from logpulse.state import AnalysisState  # noqa: E402
from logpulse.synthetic import write_demo, write_openstack_vms  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
PAGES = ["Overview", "Replay", "Predictions", "Root Cause", "Ask", "Agent Trace", "Day 1 Details"]


@pytest.fixture(scope="module")
def home(tmp_path_factory):
    root = tmp_path_factory.mktemp("home")
    write_demo(root / "raw")
    write_openstack_vms(root / "raw")
    for name in ("BGL", "OpenStack"):
        run_analysis(AnalysisState(name, str(root / "raw"), str(root / "data" / "processed"),
                                   str(root / "reports")))
    write_day1(root / "reports", [])
    for folder in ("app", "scripts", ".streamlit"):
        shutil.copytree(REPO / folder, root / folder)
    return root


def open_page(root, dataset, page, monkeypatch):
    monkeypatch.setenv("LOGPULSE_BUNDLE", str(root))
    for name in ("viewer_data", "day1_viewer", "charts_ui"):
        sys.modules.pop(name, None)
    app = AppTest.from_file(str(root / "app" / "app.py"), default_timeout=60)
    app.query_params["dataset"] = dataset
    app.query_params["page"] = page
    return app.run()


@pytest.mark.parametrize("dataset", ["BGL", "OpenStack"])
@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders(home, dataset, page, monkeypatch):
    app = open_page(home, dataset, page, monkeypatch)
    assert not app.exception, [e.value for e in app.exception]
    assert not app.error
    assert app.title[0].value == f"LogPulse · {dataset} · {page}"
    assert not [i.value for i in app.info if i.value.startswith("Run ")]


@pytest.mark.parametrize("dataset", ["BGL", "OpenStack"])
def test_numbers_on_screen_equal_metrics_json(home, dataset, monkeypatch):
    app = open_page(home, dataset, "Overview", monkeypatch)
    shown = {m.label: m.value for m in app.metric}
    metrics = json.loads((home / "reports" / dataset / "metrics.json").read_text())
    analysis = json.loads((home / "reports" / dataset / "analysis.json").read_text())
    assert shown["Lines processed"] == f"{metrics['parse']['lines_processed']:,}"
    assert shown["Anomalies"] == f"{metrics['anomalies']['total']:,}"
    assert shown["Predictions"] == f"{analysis['predictions']['count']:,}"
    if dataset == "BGL":
        assert shown["Detection F1 (held-out)"] == f"{metrics['evaluation']['test']['f1']:.3f}"


def test_chat_and_replay_interact(home, monkeypatch):
    app = open_page(home, "BGL", "Ask", monkeypatch)
    app.chat_input[0].set_value("what happens next").run()
    assert not app.exception and len(app.chat_message) == 2
    app = open_page(home, "BGL", "Replay", monkeypatch)
    app.slider(key="BGL-slider").set_value(3).run()
    assert not app.exception


def test_bundle_runs_without_raw_logs_or_full_events(home, monkeypatch, tmp_path):
    shutil.copytree(home / "scripts", tmp_path / "scripts")
    shutil.copytree(home / "app", tmp_path / "app")
    shutil.copytree(home / "reports", tmp_path / "reports")
    shutil.copytree(home / "data", tmp_path / "data")
    done = subprocess.run([sys.executable, str(tmp_path / "scripts" / "make_bundle.py")],
                          capture_output=True, text=True, env={"PATH": "/usr/bin:/bin"})
    assert done.returncode == 0, done.stdout + done.stderr
    bundle = tmp_path / "demo" / "bundle"
    assert not list(bundle.rglob("events.parquet")) and not list(bundle.rglob("*.log"))
    shutil.copytree(home / "app", bundle / "app")
    for page in ("Overview", "Day 1 Details", "Root Cause"):
        app = open_page(bundle, "BGL", page, monkeypatch)
        assert not app.exception, [e.value for e in app.exception]
