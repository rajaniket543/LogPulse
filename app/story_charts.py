"""Chart builders. One colour per concept on every page:

orange = what LogPulse flags or predicts, blue = ground truth (labels, actual values),
grey = normal data and baselines, shaded band = held-out (test) data.
Categories also differ by dash, marker or hatch, so colour is never the only cue.
"""
from __future__ import annotations

from typing import Any, Optional

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

ORANGE, BLUE, GREY = "#E69F00", "#3A8FD1", "#8a8a8a"
BAND = "rgba(128,128,128,0.16)"
MAX_POINTS = 5000


def style(figure: go.Figure, title: str, x: str = "", y: str = "", height: int = 420,
          big: bool = False, legend: Optional[bool] = None) -> go.Figure:
    title_size, text_size = (22, 17) if big else (18, 14)
    figure.update_layout(
        title={"text": title, "font": {"size": title_size}, "x": 0, "xanchor": "left"},
        height=height + (60 if big else 0), font={"size": text_size},
        margin={"l": 10, "r": 10, "t": 80 if legend else 55, "b": 10},
        legend={"orientation": "h", "y": 1.02, "yanchor": "bottom", "x": 0,
                "font": {"size": text_size}})
    if legend is not None:
        figure.update_layout(showlegend=legend)
    for name, text, update in (("x", x, figure.update_xaxes), ("y", y, figure.update_yaxes)):
        if text:
            update(title={"text": text, "font": {"size": text_size}}, automargin=True)
        update(tickfont={"size": text_size - 1 if big else 13}, automargin=True)
    return figure


def held_out_bands(figure: go.Figure, times: pd.Series, held: np.ndarray) -> go.Figure:
    """Shade each contiguous held-out stretch."""
    edges = np.flatnonzero(np.diff(np.concatenate([[False], held, [False]]).astype(int)))
    for i, (a, b) in enumerate(zip(edges[::2], edges[1::2])):
        label = {"annotation_text": "held-out", "annotation_position": "top left"} if i == 0 else {}
        figure.add_vrect(x0=times.iloc[a], x1=times.iloc[min(b, len(times) - 1)], fillcolor=BAND,
                         line_width=0, layer="below", **label)
    return figure


def bucket(windows: pd.DataFrame, columns: list[str], limit: int, how: str = "sum") -> pd.DataFrame:
    """At most `limit` points; each bucket keeps its first start time."""
    step = max(1, int(np.ceil(len(windows) / limit)))
    grouped = windows.groupby(np.arange(len(windows)) // step)
    out = getattr(grouped[columns], how)()
    out["start"] = grouped["start"].first()
    out.attrs["step"] = step
    return out


def bars(categories: list, series: list[dict[str, Any]], horizontal: bool = False,
         mode: str = "group", text: bool = False) -> go.Figure:
    """series: {name, values, color, pattern}."""
    figure = go.Figure()
    for s in series:
        values = list(s["values"])
        figure.add_trace(go.Bar(
            name=s["name"], orientation="h" if horizontal else "v",
            x=values if horizontal else categories, y=categories if horizontal else values,
            marker={"color": s.get("color", GREY), "pattern": {"shape": s.get("pattern", "")}},
            text=[_number(v) for v in values] if text else None,
            textposition="outside" if text else None, cliponaxis=False))
    figure.update_layout(barmode=mode)
    if horizontal:
        figure.update_yaxes(autorange="reversed")
    return figure


def _number(value: Any) -> str:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return "n/a"
    return f"{value:.2f}" if isinstance(value, float) and value <= 1 else f"{value:,.0f}"


def confusion(tp: int, fp: int, fn: int, tn: int) -> go.Figure:
    z = [[tp, fn], [fp, tn]]
    words = [["caught", "missed"], ["false alarm", "correctly quiet"]]
    share = [[v / max(1, sum(row)) for v in row] for row in z]
    figure = go.Figure(go.Heatmap(
        z=share, x=["flagged", "not flagged"], y=["really anomalous", "really normal"],
        colorscale=[[0, "#f2f2f2"], [1, "#3A8FD1"]], showscale=False, zmin=0, zmax=1,
        text=[[f"{words[i][j]}<br>{z[i][j]:,}" for j in range(2)] for i in range(2)],
        texttemplate="%{text}", textfont={"size": 16}, hoverinfo="text"))
    figure.update_yaxes(autorange="reversed")
    return figure


def small_multiples(titles: list[str], cols: int = 2) -> go.Figure:
    rows = int(np.ceil(len(titles) / cols))
    return make_subplots(rows=rows, cols=cols, subplot_titles=titles, vertical_spacing=0.28 / rows * 2,
                         horizontal_spacing=0.09)
