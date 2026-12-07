"""Static PNG charts for the reports. Skipped quietly when matplotlib is missing."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:  # pragma: no cover - depends on environment
    plt = None

BLUE, ORANGE = "#257de0", "#f47230"
CRITICAL, WARNING = "#dc3c3d", "#fbb315"
INK, MUTED, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"


def _axes(title: str, height: float = 3.0):
    fig, ax = plt.subplots(figsize=(10, height), dpi=110)
    ax.set_title(title, loc="left", color=INK, fontsize=11)
    ax.tick_params(colors=MUTED, labelsize=8, length=0)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    return fig, ax


def _save(fig, folder: Path, name: str) -> str:
    folder.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(folder / name)
    plt.close(fig)
    return f"charts/{name}"


def _x(table: pd.DataFrame, unit: str):
    if unit == "lines":
        return table["start"].str.replace(r"\D", "", regex=True).astype(np.int64).to_numpy()
    return pd.to_datetime(table["start"]).to_numpy()


def render(folder: Path, table: pd.DataFrame, unit: str, anomalies: list[dict[str, Any]],
           warnings: list[dict[str, Any]], top_templates: list[dict[str, Any]],
           levels: dict[str, int]) -> dict[str, str]:
    if plt is None:
        return {}
    x = _x(table, unit)
    charts: dict[str, str] = {}

    fig, ax = _axes("Events per window")
    ax.plot(x, table["volume"], color=BLUE, linewidth=1.2)
    charts["Events over time"] = _save(fig, folder, "events.png")

    fig, ax = _axes("Share of ERROR/FATAL and failure-keyword events per window")
    ax.plot(x, table["error_rate"], color=BLUE, linewidth=1.2, label="error rate")
    ax.plot(x, table["key_rate"], color=ORANGE, linewidth=1.2, label="failure-keyword rate")
    for i, ep in enumerate(anomalies):
        ax.axvspan(x[ep["start"]], x[min(ep["end"] + 1, len(x) - 1)], color=CRITICAL,
                   alpha=0.12, linewidth=0, label="anomaly (shaded)" if i == 0 else None)
    if anomalies:
        peaks = [ep["start"] + int(np.argmax(table["error_rate"].to_numpy()
                 [ep["start"]:ep["end"] + 1])) for ep in anomalies]
        ax.scatter(x[peaks], table["error_rate"].to_numpy()[peaks], marker="X", s=55,
                   color=CRITICAL, zorder=3, label="anomaly peak")
    if warnings:
        marks = [w["raised"] for w in warnings]
        ax.scatter(x[marks], np.zeros(len(marks)), marker="^", s=55, color=WARNING,
                   edgecolors=INK, linewidths=0.5, zorder=3, label="early warning")
    ax.legend(fontsize=8, frameon=False, ncol=5, loc="upper left")
    charts["Error rate with anomaly markers"] = _save(fig, folder, "error_rate.png")

    fig, ax = _axes("Share of templates in the window never seen before")
    ax.plot(x, table["new_template_rate"], color=BLUE, linewidth=1.2)
    charts["New-template rate"] = _save(fig, folder, "new_templates.png")

    if table["latency_p95"].notna().any():
        fig, ax = _axes("Latency per window (ms)")
        ax.plot(x, table["latency_p50"], color=BLUE, linewidth=1.2, label="p50")
        ax.plot(x, table["latency_p95"], color=ORANGE, linewidth=1.2, label="p95")
        ax.legend(fontsize=8, frameon=False)
        charts["Latency"] = _save(fig, folder, "latency.png")

    if top_templates:
        rows = top_templates[:10][::-1]
        fig, ax = _axes("Most frequent templates", height=4.0)
        labels = [f"T{r['template_id']}  {r['template'][:60]}".replace("$", r"\$") for r in rows]
        bars = ax.barh(labels, [r["count"] for r in rows], color=BLUE, height=0.6)
        ax.bar_label(bars, fmt="{:,.0f}", padding=3, fontsize=8, color=MUTED)
        ax.grid(False)
        ax.set_xticks([])
        charts["Top templates"] = _save(fig, folder, "templates.png")

    if levels:
        order = [lv for lv in ("DEBUG", "INFO", "WARN", "ERROR", "FATAL", "UNKNOWN")
                 if levels.get(lv)]
        fig, ax = _axes("Events by level", height=2.8)
        bars = ax.bar(order, [levels[lv] for lv in order], color=BLUE, width=0.55)
        ax.bar_label(bars, fmt="{:,.0f}", padding=2, fontsize=8, color=MUTED)
        ax.grid(False)
        ax.set_yticks([])
        charts["Level distribution"] = _save(fig, folder, "levels.png")
    return charts
