"""`make demo-bundle`: the slim set of artifacts the dashboard needs, without raw logs."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "demo" / "bundle"
LIMIT_MB = 50
SAMPLE = 4000
REPORT_FILES = ["summary.json", "metrics.json", "analysis.json", "agent_trace.json",
                "agent_trace.md", "report.md"]
PROCESSED_FILES = ["windows.csv", "templates.csv", "health.parquet", "risk_windows.parquet",
                   "rootcause.json", "predictions.json", "prediction.json", "forecast.json",
                   "vm_risk.json", "vm_lifecycle.csv", "vm_lifecycle.json", "anomalies.json",
                   "early_warnings.json", "agg_components.parquet", "window_scores.parquet",
                   "detector.json", "latency.json", "vm_steps.json", "data_quality.json",
                   "query_check.json", "services.json", "correlations.json", "timelines.parquet",
                   "recommendations.json", "levels.json", "command_center.json", "stream_slice.parquet",
                   "stream_meta.json", "model.joblib"]

sys.path.insert(0, str(ROOT / "app"))
import viewer_data as data  # noqa: E402


def copy(source: Path, target: Path) -> None:
    if source.is_file():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)


def sample_events(source: Path, target: Path) -> int:
    """First lines, the first error lines and the first labelled lines."""
    parts = []
    for filters in ({}, {"levels": ["ERROR", "FATAL"]}, {"labelled": True}):
        counts = data.match_counts(str(source), filters)
        parts.append(data.page_rows(str(source), filters, counts, 1, SAMPLE))
    frame = pd.concat(parts, ignore_index=True).drop_duplicates(["source_file", "line_no"])
    target.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(target, index=False)
    return len(frame)


def main() -> None:
    names = data.datasets()
    if not names:
        raise SystemExit("No reports. Run: python -m logpulse analyze --dataset all")
    shutil.rmtree(OUT, ignore_errors=True)
    for name in names:
        reports, processed = ROOT / "reports" / name, ROOT / "data" / "processed" / name
        if not (processed / "health.parquet").is_file():
            raise SystemExit(f"{name} is not analysed. Run: python -m logpulse analyze --dataset {name}")
        for file in REPORT_FILES:
            copy(reports / file, OUT / "reports" / name / file)
        shutil.copytree(reports / "charts", OUT / "reports" / name / "charts", dirs_exist_ok=True)
        for file in PROCESSED_FILES:
            copy(processed / file, OUT / "data" / "processed" / name / file)
        events = processed / "events.parquet"
        rows = sample_events(events, OUT / "data" / "processed" / name / "events_sample.parquet")
        total = pq.ParquetFile(events).metadata.num_rows
        print(f"{name}: event sample {rows:,} of {total:,} rows")
    for file in ("day1_summary.md", "candidate_signals.md"):
        copy(ROOT / "reports" / file, OUT / "reports" / file)
    copy(ROOT / "docs" / "ARCHITECTURE.md", OUT / "docs" / "ARCHITECTURE.md")
    size = sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file()) / 1e6
    print(f"wrote {OUT.relative_to(ROOT)}: {size:.1f} MB")
    if size > LIMIT_MB:
        raise SystemExit(f"bundle exceeds {LIMIT_MB} MB")


if __name__ == "__main__":
    main()
