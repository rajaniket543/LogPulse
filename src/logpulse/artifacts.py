"""Reading and writing the artifacts the agents exchange."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

import numpy as np
import pandas as pd

from .io import EVENT_SUFFIX
from .metrics import Grid


def load_json(path: Path, default: Any = None) -> Any:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def _plain(value: Any) -> Any:
    if isinstance(value, np.generic):
        return value.item()
    return str(value)


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, default=_plain), encoding="utf-8")


def events_path(processed: Path) -> Path:
    return processed / f"events{EVENT_SUFFIX}"


def load_windows(processed: Path) -> pd.DataFrame:
    return pd.read_csv(processed / "windows.csv")


def load_grid(summary: dict[str, Any], windows: pd.DataFrame) -> Grid:
    g = summary["grid"]
    t0 = (pd.Timestamp(windows["start"].iloc[0]) - pd.Timestamp(0)).total_seconds()
    return Grid(float(t0), float(g["width"]), int(g["n"]), g["unit"])


def summary_of(reports: Path) -> Optional[dict[str, Any]]:
    return load_json(reports / "summary.json")


def ref(source_file: str, line_no: int) -> str:
    return f"{source_file}:{int(line_no)}"
