"""Read-only data access shared by the Streamlit and static viewers.

Reads only data/processed and reports; writes nothing.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Optional

import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

# LOGPULSE_BUNDLE points at a demo bundle (same layout, no raw logs); default is the repository
ROOT = Path(os.environ.get("LOGPULSE_BUNDLE") or Path(__file__).resolve().parents[1]).resolve()
REPORTS, PROCESSED = ROOT / "reports", ROOT / "data" / "processed"
FILTER_COLUMNS = {"levels": "level", "components": "component", "files": "source_file",
                  "text": "message", "event_type": "event_types", "template_id": "template_id",
                  "labelled": "label"}


def datasets() -> list[str]:
    names = sorted(p.parent.name for p in REPORTS.glob("*/summary.json")
                   if not p.parent.name.startswith(("_", "synthetic")))
    first = ["OpenStack", "BGL"]  # full datasets lead; the others are 2,000-line samples
    return [n for n in first if n in names] + [n for n in names if n not in first]


def events_file(name: str) -> tuple[Path, bool]:
    """(path, is_sample): the full event table, or the bundle's sample of it."""
    full = PROCESSED / name / "events.parquet"
    if full.is_file():
        return full, False
    return PROCESSED / name / "events_sample.parquet", True


def part(name: str, file: str) -> Any:
    path = PROCESSED / name / file
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def report_part(name: str, file: str) -> Any:
    path = REPORTS / name / file
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def parquet(name: str, file: str) -> Optional[pd.DataFrame]:
    path = PROCESSED / name / file
    return pd.read_parquet(path) if path.is_file() else None


def summary(name: str) -> dict[str, Any]:
    return json.loads((REPORTS / name / "summary.json").read_text(encoding="utf-8"))


def windows(name: str) -> pd.DataFrame:
    frame = pd.read_csv(PROCESSED / name / "windows.csv")
    frame.index = pd.to_datetime(frame["start"])
    return frame


def vm_table(name: str) -> Optional[pd.DataFrame]:
    path = PROCESSED / name / "vm_lifecycle.csv"
    return pd.read_csv(path) if path.is_file() else None


def _mask(table: pa.Table, filters: dict[str, Any]):
    mask = None
    for key, value in filters.items():
        if not value:
            continue
        column = table[FILTER_COLUMNS[key]]
        if key in ("levels", "components", "files"):
            condition = pc.is_in(column, value_set=pa.array(list(value), type=pa.string()))
        elif key == "text":
            condition = pc.match_substring(column, value, ignore_case=True)
        elif key == "event_type":
            condition = pc.match_substring(column, value)
        elif key == "template_id":
            condition = pc.equal(column, int(value))
        else:
            condition = pc.equal(column, 1)
        mask = condition if mask is None else pc.and_kleene(mask, condition)
    return None if mask is None else pc.fill_null(mask, False)


def match_counts(path: str, filters: dict[str, Any]) -> list[int]:
    """Matching rows per row group, reading only the filtered columns."""
    source = pq.ParquetFile(path)
    needed = [FILTER_COLUMNS[k] for k, v in filters.items() if v]
    if not needed:
        return [source.metadata.row_group(i).num_rows for i in range(source.num_row_groups)]
    return [pc.sum(_mask(source.read_row_group(i, columns=needed), filters)).as_py() or 0
            for i in range(source.num_row_groups)]


def page_rows(path: str, filters: dict[str, Any], counts: list[int], page: int,
              size: int) -> pd.DataFrame:
    """One page of matches; only the row groups that contain it are read in full."""
    source = pq.ParquetFile(path)
    skip, found, total = (page - 1) * size, [], 0
    for group, count in enumerate(counts):
        if skip >= count:
            skip -= count
            continue
        table = source.read_row_group(group)
        mask = _mask(table, filters)
        if mask is not None:
            table = table.filter(mask)
        part = table.slice(skip, size - total)
        skip = 0
        found.append(part.to_pandas())
        total += part.num_rows
        if total >= size:
            break
    return pd.concat(found, ignore_index=True) if found else pd.DataFrame()


def held_out_table(ev: dict[str, Any]) -> pd.DataFrame:
    rows = {"LogPulse": ev["test"], **ev["baselines"]}
    return pd.DataFrame(rows).T[["precision", "recall", "f1", "false_alarm_rate"]].astype(float)


def vm_metrics(vm: dict[str, Any]) -> pd.DataFrame:
    columns = ["tp", "fp", "fn", "tn", "precision", "recall", "f1",
               "false_positives_abnormal_log", "normal_vms_abnormal_log",
               "false_positives_heldout_normal", "normal_vms_heldout_normal"]
    return pd.DataFrame(vm["methods"]).T[columns]


def k_table(ev: dict[str, Any]) -> pd.DataFrame:
    rows = []
    for r in ev.get("k_comparison", []):
        early = r["early_warning"]
        rows.append({"k": r["k"], "used": r["k"] == ev["params"]["consecutive_k"],
                     "z": r["z_threshold"], "min events": r["min_events"],
                     "precision": round(r["precision"], 3), "recall": round(r["recall"], 3),
                     "F1": round(r["f1"], 3), "false-alarm rate": round(r["false_alarm_rate"], 3),
                     "spikes suppressed": r["spikes_suppressed"],
                     "trend warnings": early["trend_warnings_in_test"],
                     "alert runs warned": early["runs_with_prior_warning"],
                     "warnings followed": early["warnings_followed"]})
    return pd.DataFrame(rows)


def checkpoint_markdown() -> str:
    path = REPORTS / "day1_summary.md"
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    start = text.find("## Checkpoint")
    return text[start:] if start >= 0 else "Run the pipeline to create the checkpoint."


def candidate_lines(name: str) -> list[str]:
    path = REPORTS / "candidate_signals.md"
    if not path.is_file():
        return []
    return [ln for ln in path.read_text(encoding="utf-8").splitlines()
            if ln.startswith(f"- **{name}")]
