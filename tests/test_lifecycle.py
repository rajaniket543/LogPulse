"""Lifecycle timing on two REAL OpenStack VM timelines copied from Loghub (public data):
96abccce (normal1) and 544fd51c (listed in anomaly_labels.txt)."""
from __future__ import annotations

from pathlib import Path

import pytest

from logpulse import lifecycle
from logpulse.formats import BY_NAME, ParseContext
from logpulse.metrics import Grid
from logpulse.vm_scoring import score

FIXTURE = Path(__file__).parent / "fixtures" / "real_openstack_vm_timelines.log"
NORMAL = "96abccce-8d1f-4e07-b6d1-4b2ab87e23b4"
LISTED = "544fd51c-4edc-4780-baae-ba1d80a0acfc"
# p99 limits learned from the normal fit VMs of the full dataset
LIMITS = {p: {"limit": v} for p, v in
          {"build": 22.31, "running": 8.39, "delete": 1.74, "total": 31.64}.items()}


@pytest.fixture(scope="module")
def vms():
    rows = []
    for number, line in enumerate(FIXTURE.read_text().splitlines(), 1):
        record = BY_NAME["openstack"].parse(line, ParseContext())
        rows.append(("openstack_x.log", number, record.ts, record.message))
    return lifecycle.collect(rows)


def test_normal_vm_is_within_limits(vms):
    durations = vms[NORMAL].durations()
    assert durations["build"] == pytest.approx(20.70, abs=0.01)
    assert durations["delete"] == pytest.approx(1.63, abs=0.01)
    assert durations["total"] == pytest.approx(29.99, abs=0.01)
    assert lifecycle.exceeded(vms[NORMAL], LIMITS) == {}


def test_listed_vm_is_slow_to_build(vms):
    over = lifecycle.exceeded(vms[LISTED], LIMITS)
    assert set(over) == {"build", "total"}
    assert over["build"] == (42.8, 22.31)
    events = lifecycle.timeline(vms[LISTED].lines)
    assert events[0]["after_s"] == 0 and events[0]["message"].startswith("Attempting claim")
    assert any("build instance" in e["message"] for e in events)


def test_missing_phase_is_not_flagged(vms):
    partial = lifecycle.VM("x", "f", 0.0, 0.0)
    partial.add(1, 100.0, "Attempting claim: memory")
    assert partial.durations() == {} and lifecycle.exceeded(partial, LIMITS) == {}


def test_limits_come_only_from_the_vms_given(vms):
    limits = lifecycle.learn_limits([vms[NORMAL]], 99.0)
    assert limits["build"]["limit"] == vms[NORMAL].durations()["build"]
    assert set(lifecycle.exceeded(vms[LISTED], limits)) >= {"build", "total"}


def test_vm_level_scoring(vms):
    rows = [{"instance": i, "source_file": "openstack_abnormal.log", "fit": False,
             "first": vm.first, "last": vm.last, "measured": True,
             "flagged": bool(lifecycle.exceeded(vm, LIMITS))} for i, vm in vms.items()]
    grid = Grid(min(r["first"] for r in rows), 60.0, 100_000, "seconds")
    result = score(rows, {LISTED}, [], grid)
    assert (result["vms"], result["positive"]) == (2, 1)
    assert result["methods"]["lifecycle timing"]["tp"] == 1
    assert result["methods"]["lifecycle timing"]["fp"] == 0
    assert result["methods"]["window detector"]["fn"] == 1
