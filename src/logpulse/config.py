"""All run options and detection thresholds in one place."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any


@dataclass
class Config:
    # paths
    raw_dir: str = "data/raw"
    processed_dir: str = "data/processed"
    reports_dir: str = "reports"
    # ingestion
    max_lines: int = 1_000_000
    sample_every: int = 1
    time_slice: str | None = None
    assume_year: int | None = None
    large_file_gb: float = 3.0
    chunk_rows: int = 50_000
    # templates
    template_train_lines: int = 300_000
    # event types and parsing self-check
    slow_request_ms: float | None = None  # None: dataset p95
    min_parse_rate: float = 0.9
    # sparse data gets fewer, wider windows (never below min_windows)
    events_per_window: int = 20
    # windows
    window_seconds: float | None = None  # None: dataset default, else chosen automatically
    # OpenStack VM lifecycle limits: percentile of normal durations, fixed before evaluation
    lifecycle_percentile: float = 99.0
    # held-out normal data for normal/abnormal file splits
    normal_fit_fraction: float = 0.8
    min_windows: int = 300
    max_windows: int = 3000
    target_windows: int = 1000
    # anomaly detection
    z_threshold: float = 3.5
    ewma_alpha: float = 0.1
    ewma_k: float = 4.0
    iforest_contamination: float = 0.02
    min_signals: int = 2
    consecutive_k: int = 3
    min_events: int = 3
    warmup_fraction: float = 0.05
    # early warnings
    trend_len: int = 12
    trend_p: float = 0.01
    trend_min_rise: float = 2.0
    warning_horizon: int = 50
    # evaluation
    train_fraction: float = 0.6
    label_min_fraction: float = 0.0
    # synthetic injection
    inject_burst_factor: float = 1.0
    inject_burst_min: int = 30
    inject_ramp_windows: int = 24
    # misc
    seed: int = 7
    use_llm: bool = False
    force: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# Chosen before evaluation: OpenStack labels are VM lifecycles of about a minute; hourly
# windows keep BlueGene/L alert bursts visible. Horizon is in windows.
DATASET_DEFAULTS: dict[str, dict[str, float]] = {
    "OpenStack": {"window_seconds": 60, "warning_horizon": 10},
    "BGL": {"window_seconds": 3600, "warning_horizon": 12},
}


def load_config(path: str | None = None, overrides: dict[str, Any] | None = None) -> Config:
    """Build a Config from an optional JSON file plus explicit overrides."""
    data: dict[str, Any] = {}
    if path:
        data.update(json.loads(Path(path).read_text()))
    data.update({k: v for k, v in (overrides or {}).items() if v is not None})
    known = {f.name for f in fields(Config)}
    unknown = sorted(set(data) - known)
    if unknown:
        raise ValueError(f"unknown config keys: {', '.join(unknown)}")
    return Config(**data)
