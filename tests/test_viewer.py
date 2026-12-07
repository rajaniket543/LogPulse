"""Headless run of the viewer on a SYNTHETIC pipeline output (never reads data/raw)."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from logpulse.agent import run_dataset  # noqa: E402
from logpulse.config import Config  # noqa: E402
from logpulse.report import write_day1  # noqa: E402
from logpulse.synthetic import write_demo  # noqa: E402

APP = Path(__file__).resolve().parents[1] / "app" / "day1_viewer.py"


def test_viewer_renders_every_tab(tmp_path):
    write_demo(tmp_path / "raw")
    cfg = Config(raw_dir=str(tmp_path / "raw"), processed_dir=str(tmp_path / "data/processed"),
                 reports_dir=str(tmp_path / "reports"))
    run_dataset("BGL", cfg)
    write_day1(tmp_path / "reports", [])
    shutil.copytree(APP.parent, tmp_path / "app")  # paths resolve from the app's location
    app = AppTest.from_file(str(tmp_path / "app" / APP.name), default_timeout=60).run()
    assert not app.exception
    assert [t.label for t in app.tabs][:2] == ["Ingest and Explore", "Structured Logs"]
    assert len(app.tabs) == 7  # no per-VM tab for BGL
    app.text_input(key="BGL-text").set_value("timeout").run()
    assert not app.exception and app.dataframe
    assert any("matching rows" in c.value for c in app.caption)
    app.number_input[1].set_value(2).run()
    assert not app.exception

    done = subprocess.run([sys.executable, str(tmp_path / "app" / "build_static.py")],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    page = (tmp_path / "reports" / "day1_viewer.html").read_text()
    assert "Structured Logs" in page and "data:image/png;base64," in page
