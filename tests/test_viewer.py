"""Headless run of the viewer on a SYNTHETIC pipeline output (never reads data/raw)."""
from __future__ import annotations

import shutil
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
    (tmp_path / "app").mkdir()
    copy = shutil.copy(APP, tmp_path / "app")  # the app resolves paths from its own location
    app = AppTest.from_file(str(copy), default_timeout=60).run()
    assert not app.exception
    assert [t.label for t in app.tabs][:2] == ["Ingest and Explore", "Structured Logs"]
    assert len(app.tabs) == 7
    app.text_input[0].set_value("timeout").run()
    assert not app.exception and app.dataframe
