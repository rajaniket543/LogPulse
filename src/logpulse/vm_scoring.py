"""VM-level scoring for instance-labelled data (the primary OpenStack result).

Population: VMs that start in held-out data (the abnormal log plus the held-out normal slice).
Positive: the VM is listed in anomaly_labels.txt.
Flagged by the window detector: an anomaly episode overlaps the VM's first..last log line.
Flagged by lifecycle timing: any lifecycle phase exceeds its limit.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from .evaluate_labeled import baselines, predictions, scores
from .metrics import Grid


def score(rows: list[dict[str, Any]], labelled: set[str], episodes: list[dict[str, Any]],
          grid: Grid) -> dict[str, Any]:
    window_pred = predictions(grid.n, episodes)
    first = grid.index(np.array([r["first"] for r in rows]))
    last = grid.index(np.array([r["last"] for r in rows]))
    for row, a, b in zip(rows, first, last):
        row["labelled"] = row["instance"] in labelled
        row["window_flagged"] = bool(window_pred[a:b + 1].any())
    frame = pd.DataFrame(rows)
    test = frame[~frame["fit"]]
    truth = test["labelled"].to_numpy(dtype=bool)
    abnormal = test["source_file"].str.contains("abnormal").to_numpy(dtype=bool)
    methods = {
        "window detector": test["window_flagged"].to_numpy(dtype=bool),
        "lifecycle timing": test["flagged"].to_numpy(dtype=bool),
    }
    out: dict[str, Any] = {
        "vms": int(len(test)), "positive": int(truth.sum()),
        "listed_but_not_in_test": sorted(labelled - set(test["instance"])),
        "unmeasured": int((~test["measured"]).sum()),
        "methods": {},
    }
    for name, pred in methods.items():
        result = scores(truth, pred)
        result["false_positives_abnormal_log"] = int((pred & ~truth & abnormal).sum())
        result["normal_vms_abnormal_log"] = int((~truth & abnormal).sum())
        result["false_positives_heldout_normal"] = int((pred & ~abnormal).sum())
        result["normal_vms_heldout_normal"] = int((~abnormal).sum())
        result["baselines"] = baselines(truth, pred)
        out["methods"][name] = result
    fit = frame[frame["fit"]]
    out["fit_vms"] = int(len(fit))
    out["fit_flagged_by_lifecycle"] = int(fit["flagged"].sum())
    return out
