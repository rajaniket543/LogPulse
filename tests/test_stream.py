"""Streaming never looks ahead; chunked parsing equals parsing in one piece. SYNTHETIC."""
from __future__ import annotations

import copy

import pandas as pd
import pytest

from logpulse.agents.supervisor import run_analysis
from logpulse.config import Config
from logpulse.discover import discover, profile
from logpulse.io import iter_events
from logpulse.parse import run_parse
from logpulse.state import AnalysisState
from logpulse.stream import engine_for, events_of
from logpulse.synthetic import write_demo, write_openstack_vms


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("stream")
    write_demo(root / "raw")
    write_openstack_vms(root / "raw")
    for name in ("BGL", "OpenStack"):
        run_analysis(AnalysisState(name, str(root / "raw"), str(root / "processed"),
                                   str(root / "reports")))
    return root


def play(built, name, events):
    engine, _ = engine_for(built / "reports", built / "processed", name)
    for event in events:
        engine.push(dict(event))
    return engine


@pytest.mark.parametrize("name", ["BGL", "OpenStack"])
def test_a_future_event_never_changes_an_earlier_decision(built, name):
    _, path = engine_for(built / "reports", built / "processed", name)
    events = list(events_of(path))
    cut = len(events) // 2
    cut_time = events[cut]["ts"]
    changed = copy.deepcopy(events)
    for event in changed[cut:]:  # a wildly different future
        event.update(level="FATAL", message="disk full: kernel panic [instance: x]",
                     template_id=10_000_000 + event["line_no"], event_types="error")
    first = play(built, name, events[:cut])
    second = play(built, name, changed)
    before = [x for x in second.feed if pd.Timestamp(x["time"]) <= pd.Timestamp(first.feed[-1]["time"])] \
        if first.feed else []
    assert before == first.feed
    earlier = [c for c in second.cards if pd.Timestamp(c["time"]).timestamp() < cut_time]
    assert [c["rule"] for c in earlier] == [c["rule"] for c in first.cards][:len(earlier)]


def test_replay_warns_and_advises_on_slow_vms(built):
    _, path = engine_for(built / "reports", built / "processed", "OpenStack")
    engine = play(built, "OpenStack", events_of(path))
    engine.finish()
    kinds = [x["type"] for x in engine.feed]
    assert "vm_alarm" in kinds and engine.cards and engine.since_first_warning() > 0
    assert all(c["evidence"] for c in engine.cards)


@pytest.mark.parametrize("name", ["BGL", "OpenStack"])
def test_chunked_parse_equals_parsing_in_one_piece(built, tmp_path, name):
    ds = discover(built / "raw")[name]
    info = profile(ds, quiet=True)
    whole = run_parse(ds, info, Config(max_lines=0, chunk_rows=10_000_000), tmp_path / "a.parquet")
    pieces = run_parse(ds, info, Config(max_lines=0, chunk_rows=97), tmp_path / "b.parquet")
    assert whole["events"] == pieces["events"]
    left = pd.concat(iter_events(tmp_path / "a.parquet"), ignore_index=True)
    right = pd.concat(iter_events(tmp_path / "b.parquet"), ignore_index=True)
    pd.testing.assert_frame_equal(left, right)
