"""Plotly figures and tiles for the dashboard. Colours: Okabe-Ito (colour-blind safe)."""
from __future__ import annotations

import html

import networkx as nx
import numpy as np
import pandas as pd
import plotly.graph_objects as go

BLUE, ORANGE, SKY, GREEN, VERMILLION, PURPLE, GREY = (
    "#0072B2", "#E69F00", "#56B4E9", "#009E73", "#D55E00", "#CC79A7", "#8a8a8a")
NODE_STYLE = {"anomaly": (VERMILLION, "x"), "component": (BLUE, "square"),
              "entity": (GREEN, "circle"), "request": (PURPLE, "diamond"),
              "event": (ORANGE, "circle")}
MAX_COLUMNS = 200


def level(health: int, risk: float) -> tuple[str, str, str]:
    """(symbol, word, colour): never colour alone."""
    if health < 60 or risk >= 0.6:
        return "▲", "high", VERMILLION
    if health < 85 or risk >= 0.3:
        return "●", "watch", ORANGE
    return "✓", "ok", BLUE


def tiles(rows: pd.DataFrame, risk_kind: str) -> str:
    cards = []
    for r in rows.itertuples():
        symbol, word, colour = level(int(r.health), float(r.risk))
        cards.append(
            f'<div style="border:1px solid #8884;border-left:8px solid {colour};border-radius:6px;'
            f'padding:8px 12px;min-width:170px;flex:1 1 170px">'
            f'<div style="font-weight:600;overflow-wrap:anywhere">{html.escape(r.component)}</div>'
            f'<div style="font-size:1.6em">{int(r.health)}<span style="font-size:.55em"> /100 health'
            f'</span></div><div>risk {float(r.risk):.0%} &nbsp; {symbol} {word}</div></div>')
    note = f'<div style="opacity:.7;font-size:.85em">Risk shown is a {html.escape(risk_kind)}.</div>'
    return f'<div style="display:flex;flex-wrap:wrap;gap:8px">{"".join(cards)}</div>{note}'


def heatmap(table: pd.DataFrame, starts: pd.Series, value: str = "risk") -> go.Figure:
    """Component x time, downsampled to at most MAX_COLUMNS buckets (maximum per bucket)."""
    step = max(1, int(np.ceil(len(starts) / MAX_COLUMNS)))
    frame = table.assign(bucket=table["window"] // step)
    grid = frame.pivot_table(index="component", columns="bucket", values=value, aggfunc="max")
    times = [starts.iloc[int(b) * step] for b in grid.columns]
    figure = go.Figure(go.Heatmap(
        z=grid.to_numpy(), x=times, y=list(grid.index), colorscale="Cividis", zmin=0, zmax=1,
        colorbar={"title": value}, hovertemplate="%{y}<br>%{x}<br>" + value + " %{z:.0%}<extra></extra>"))
    figure.update_layout(height=60 + 34 * len(grid.index), margin={"l": 0, "r": 0, "t": 10, "b": 0},
                         xaxis={"type": "category", "nticks": 8})
    return figure


def lines(x, series: dict[str, tuple], height: int = 260, shapes: list | None = None) -> go.Figure:
    """series: name -> (values, colour, dash)."""
    figure = go.Figure()
    for name, (values, colour, dash) in series.items():
        figure.add_trace(go.Scatter(x=list(x), y=list(values), name=name, mode="lines",
                                    line={"color": colour, "width": 1.6, "dash": dash}))
    figure.update_layout(height=height, margin={"l": 0, "r": 0, "t": 10, "b": 0},
                         legend={"orientation": "h", "y": 1.15}, shapes=shapes or [])
    return figure


def downsample(frame: pd.DataFrame, columns: list[str], limit: int = 800) -> pd.DataFrame:
    """Maximum per bucket, so short bursts stay visible."""
    step = max(1, int(np.ceil(len(frame) / limit)))
    grouped = frame.groupby(np.arange(len(frame)) // step)
    out = grouped[columns].max()
    out["start"] = grouped["start"].first()
    return out


def network(graph: dict) -> go.Figure:
    """Deterministic layout; each node carries its id so a click can show its evidence."""
    g = nx.Graph()
    g.add_nodes_from(n["id"] for n in graph["nodes"])
    g.add_edges_from((e["source"], e["target"]) for e in graph["edges"])
    position = nx.spring_layout(g, seed=3, k=1.4 / max(1, np.sqrt(len(g))))
    figure = go.Figure()
    for relation, dash in (("precedes", "solid"), ("same-entity", "dot"),
                           ("same-request", "dash"), ("co-occurs", "longdash")):
        xs, ys = [], []
        for e in graph["edges"]:
            if e["relation"] == relation:
                a, b = position[e["source"]], position[e["target"]]
                xs += [a[0], b[0], None]
                ys += [a[1], b[1], None]
        if xs:
            figure.add_trace(go.Scatter(x=xs, y=ys, mode="lines", name=relation, hoverinfo="skip",
                                        line={"color": GREY, "width": 1.2, "dash": dash}))
    for kind, (colour, symbol) in NODE_STYLE.items():
        nodes = [n for n in graph["nodes"] if n["type"] == kind]
        if not nodes:
            continue
        figure.add_trace(go.Scatter(
            x=[position[n["id"]][0] for n in nodes], y=[position[n["id"]][1] for n in nodes],
            mode="markers+text", name=kind, customdata=[n["id"] for n in nodes],
            text=[n["label"][:28] for n in nodes], textposition="top center",
            hovertext=[n["label"] for n in nodes], hoverinfo="text",
            marker={"size": 18, "color": colour, "symbol": symbol}))
    figure.update_layout(height=520, margin={"l": 0, "r": 0, "t": 10, "b": 0},
                         xaxis={"visible": False}, yaxis={"visible": False},
                         legend={"orientation": "h"})
    return figure
