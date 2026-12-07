"""At-risk prediction while an OpenStack VM is still building.

Learned from NORMAL fit VMs only:
  * limit_build  = p99 of claim -> built
  * limit_start  = p99 of claim -> "VM Started" (a marker in the middle of the build)
  * survival     = share of normal builds still running after t seconds

While a build is in progress, P(exceeds limit | still running at t) = S(limit) / S(t).
An alarm is raised the first moment either (a) "VM Started" has not appeared by limit_start, or
(b) that probability reaches 0.5. Labels are used only to score the result.
"""
from __future__ import annotations

from typing import Any, Optional

import numpy as np

from .lifecycle import VM

STARTED = "VM Started"
ALARM_PROBABILITY = 0.5


def marker_seconds(vm: VM, text: str) -> Optional[float]:
    claim = vm.marks.get("start")
    if claim is None:
        return None
    hits = [ts - claim for _, ts, message in vm.lines if text in message and ts >= claim]
    return min(hits) if hits else None


def learn(vms: list[VM], percentile: float = 99.0) -> dict[str, Any]:
    builds = sorted(vm.durations()["build"] for vm in vms if "build" in vm.durations())
    starts = [s for vm in vms if (s := marker_seconds(vm, STARTED)) is not None]
    limit = float(np.percentile(builds, percentile))
    over = int((np.asarray(builds) > limit).sum())
    # first elapsed time at which P(exceeds | still running) reaches the alarm level
    crossing = next((float(t) for i, t in enumerate(builds)
                     if t < limit and over / max(1, len(builds) - i - 1) >= ALARM_PROBABILITY), limit)
    return {"builds": np.asarray(builds), "n": len(builds), "crossing": crossing,
            "limit_build": limit,
            "median_build": float(np.median(builds)),
            "limit_start": float(np.percentile(starts, percentile)),
            "median_start": float(np.median(starts))}


def survival(model: dict[str, Any], seconds: float) -> float:
    builds = model["builds"]
    return (len(builds) - np.searchsorted(builds, seconds, side="right")) / len(builds)


def probability(model: dict[str, Any], elapsed: float) -> float:
    """P(build exceeds the limit | still not built after `elapsed` seconds)."""
    if elapsed >= model["limit_build"]:
        return 1.0
    now = survival(model, elapsed)
    return float(min(1.0, survival(model, model["limit_build"]) / now)) if now else 1.0


def alarm(model: dict[str, Any], built: Optional[float],
          started: Optional[float]) -> Optional[dict[str, Any]]:
    """First moment the rules fire, given what is visible up to that moment."""
    options = []
    if (started is None or started > model["limit_start"]) and (
            built is None or built > model["limit_start"]):
        options.append((model["limit_start"], "no 'VM Started' event yet"))
    if built is None or built > model["crossing"]:
        options.append((model["crossing"], "build still running"))
    if not options:
        return None
    at, rule = min(options)
    return {"at": round(float(at), 2), "rule": rule}


def run(vms: dict[str, VM], fit: set[str], labelled: set[str]) -> dict[str, Any]:
    model = learn([vms[i] for i in fit])
    rows = []
    for instance, vm in vms.items():
        if instance in fit or "start" not in vm.marks:
            continue
        built = vm.durations().get("build")
        started = marker_seconds(vm, STARTED)
        fired = alarm(model, built, started)
        exceeded = built is not None and built > model["limit_build"]
        row = {"instance": instance, "source_file": vm.source_file,
               "claim_line": int(min(n for n, _, m in vm.lines if "Attempting claim" in m)),
               "claim_time": vm.marks["start"], "started_s": started, "build_s": built,
               "alarm": fired is not None, "exceeded": bool(exceeded),
               "labelled": instance in labelled}
        if fired:
            row.update(alarm_at_s=fired["at"], rule=fired["rule"],
                       probability=round(probability(model, fired["at"]), 3),
                       lead_s=None if built is None else round(built - fired["at"], 2))
        rows.append(row)

    def count(a: str, b: str) -> dict[str, Any]:
        tp = sum(r[a] and r[b] for r in rows)
        fp = sum(r[a] and not r[b] for r in rows)
        fn = sum(not r[a] and r[b] for r in rows)
        tn = len(rows) - tp - fp - fn
        return {"tp": tp, "fp": fp, "fn": fn, "tn": tn,
                "precision": tp / (tp + fp) if tp + fp else None,
                "recall": tp / (tp + fn) if tp + fn else None}

    leads = [r["lead_s"] for r in rows if r["alarm"] and r["exceeded"] and r["lead_s"] is not None]
    return {
        "model": {k: v for k, v in model.items() if k != "builds"},
        "held_out_vms": len(rows),
        "predicting_slow_build": count("alarm", "exceeded"),
        "against_labels": count("alarm", "labelled"),
        "median_lead_s": float(np.median(leads)) if leads else None,
        "base_rate_slow": sum(r["exceeded"] for r in rows) / len(rows) if rows else None,
        "rows": rows,
    }
