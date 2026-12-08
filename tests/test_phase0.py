"""Calibration, citation check, stack traces, health baseline and the cache key. SYNTHETIC."""
from __future__ import annotations

import numpy as np
import pandas as pd

from logpulse import health, predict
from logpulse.agents.explain import verify
from logpulse.agents.ingestion import (DetectionAgent, EnrichmentAgent, IngestionAgent,
                                       cached_summary)
from logpulse.config import Config
from logpulse.parse import run_parse
from logpulse.discover import discover, profile
from logpulse.io import iter_events
from logpulse.state import AnalysisState
from logpulse.synthetic import write_demo


class Fixed:
    """An estimator whose probability is the first column."""

    def predict_proba(self, frame):
        p = frame.iloc[:, 0].to_numpy()
        return np.column_stack([1 - p, p])


def calibrated(scores, truth):
    model = predict.RiskModel("fixed", Fixed(), ["p"])
    frame = pd.DataFrame({"p": scores})
    model.calibrate(frame, truth)
    return model, model.risk(frame)


def test_calibration_never_reverses_the_ranking():
    scores = np.linspace(0.05, 0.95, 200)
    rng = np.random.default_rng(0)
    for truth in (rng.random(200) < scores, rng.random(200) > scores):  # good and inverted
        model, risk = calibrated(scores, truth)
        assert model.slope() > 0
        assert np.all(np.diff(risk) >= 0)
    assert model.slope_at_floor and abs(risk.mean() - truth.mean()) < 0.01


def test_citation_check_compares_the_text():
    known = {"a.log:1": "disk full on node 3 | at frame"}
    assert verify([{"ref": "a.log:1", "text": "2024 ERROR disk  full on node 3"}], known) == []
    assert verify([{"ref": "a.log:1", "text": "2024 ERROR all is well"}], known) == ["a.log:1"]
    assert verify([{"ref": "a.log:2", "text": "disk full on node 3"}], known) == ["a.log:2"]


HEAD = "nova-compute.log.1 2017-05-16 03:19:45.356 2931 {} "
CONTEXT = "[req-addc1839-2ed5-4778-b57e-5854eb7b8b09 - - - - -] "


def test_a_stack_trace_is_one_event(tmp_path):
    lines = [HEAD.format("ERROR oslo_service.periodic_task") + CONTEXT + "Error during a task"]
    for text in ("Traceback (most recent call last):", '  File "x.py", line 1, in run',
                 "    task(self)", "ValueError: bad disk", "Exit code: 1"):
        lines.append(HEAD.format("ERROR oslo_service.periodic_task") + text)
    lines.append(HEAD.format("INFO nova.compute.manager") + "unrelated line")
    folder = tmp_path / "raw" / "OpenStack"
    folder.mkdir(parents=True)
    (folder / "openstack_x.log").write_text("\n".join(lines) + "\n")
    ds = discover(tmp_path / "raw")["OpenStack"]
    stats = run_parse(ds, profile(ds, quiet=True), Config(), tmp_path / "e.parquet")
    events = next(iter_events(tmp_path / "e.parquet"))
    assert stats["events"] == 2 and stats["continuation_lines"] == 5
    assert events["message"][0].startswith("Error during a task | Traceback")
    assert events["request_id"][0].startswith("req-addc1839")


def test_health_baseline_ignores_non_fit_windows():
    components = pd.DataFrame({"window": np.arange(20), "component": "A", "events": 10,
                               "errors": [0] * 10 + [9] * 10})
    fit = np.arange(20) < 10
    quiet = health.health_table(components, 20, fit, ["A"])
    louder = components.assign(errors=[0] * 10 + [900] * 10)
    again = health.health_table(louder, 20, fit, ["A"])
    pd.testing.assert_series_equal(quiet["health"].iloc[:10], again["health"].iloc[:10])


def test_cache_is_invalidated_by_a_code_or_config_change(tmp_path, monkeypatch):
    write_demo(tmp_path / "raw")
    state = AnalysisState("BGL", str(tmp_path / "raw"), str(tmp_path / "p"), str(tmp_path / "r"))
    IngestionAgent().run(state)
    EnrichmentAgent().run(state)
    DetectionAgent().run(state)
    assert cached_summary(state) is not None
    state.chunk_rows = 1234  # configuration
    assert cached_summary(state) is None
    state.chunk_rows = 50_000
    monkeypatch.setattr("logpulse.agent._code_version", lambda: "different")
    assert cached_summary(state) is None
