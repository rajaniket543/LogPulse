"""The ten story sections, written once against a view (Streamlit or static HTML).

Every number and verdict comes from the loaded artifacts.
"""
from __future__ import annotations

from collections import Counter
from typing import Any, Callable

import numpy as np
import pandas as pd
import plotly.graph_objects as go

import charts_ui
import story_charts as sc
import viewer_data as data
from logpulse import insights, reflag, report
from logpulse.evaluate_labeled import split_masks, test_period

Z_CHOICES = [0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 5.0, 6.0, 8.0, 10.0]
TYPES = [("errors", "error", sc.ORANGE, ""), ("warns", "warning", sc.BLUE, ""),
         ("restarts", "restart", sc.GREY, ""), ("timeouts", "timeout", sc.ORANGE, "/"),
         ("retries", "retry", sc.BLUE, "/"), ("connection_failures", "connection failure", sc.GREY, "/"),
         ("slow_requests", "slow request", sc.ORANGE, "x"),
         ("resource_pressure", "resource pressure (keyword)", sc.BLUE, "x")]
PROXY_NOTE = ("CPU, memory and disk are not measured. 'Resource pressure' counts keywords in log "
              "text, as a proxy.")
DIAGRAM = """digraph {
  rankdir=LR; node [shape=box, style="rounded,filled", fillcolor="#e8f1f8", fontsize=11];
  S [label="Supervisor", fillcolor="#fbe9c4"];
  I [label="Ingestion and\\nParsing"]; D [label="Anomaly\\nDetection"];
  R [label="Correlation and\\nRoot Cause"]; P [label="Failure\\nPrediction"];
  E [label="Recommendation\\nand Explanation"]; Q [label="Query"];
  I -> D -> R -> P -> E -> Q;
  S -> I [style=dashed]; S -> D [style=dashed]; S -> R [style=dashed];
  S -> P [style=dashed]; S -> E [style=dashed]; S -> Q [style=dashed];
}"""


def load(name: str) -> dict[str, Any]:
    """All artifacts of one dataset; missing ones are None."""
    path = data.PROCESSED / name
    out: dict[str, Any] = {"name": name, "summary": data.report_part(name, "summary.json"),
                           "metrics": data.report_part(name, "metrics.json"),
                           "analysis": data.report_part(name, "analysis.json"),
                           "trace": data.report_part(name, "agent_trace.json")}
    for key in ("anomalies", "early_warnings", "detector", "latency", "vm_risk", "vm_lifecycle",
                "vm_steps", "prediction", "forecast", "rootcause", "predictions", "data_quality",
                "query_check"):
        out[key] = data.part(name, f"{key}.json")
    for key in ("window_scores", "risk_windows", "agg_components"):
        out[key] = data.parquet(name, f"{key}.parquet")
    out["windows"] = pd.read_csv(path / "windows.csv", parse_dates=["start"])
    out["templates"] = pd.read_csv(path / "templates.csv", keep_default_na=False)
    out["vms"] = data.vm_table(name)
    doc = data.ROOT / "docs" / "ARCHITECTURE.md"
    out["architecture"] = doc.read_text(encoding="utf-8") if doc.is_file() else ""
    return out


def ready(d: dict) -> bool:
    return d["analysis"] is not None and d["detector"] is not None


def held_mask(d: dict) -> np.ndarray:
    if d["summary"]["split"]["kind"] == "all":
        return np.zeros(len(d["windows"]), dtype=bool)
    return test_period(d["windows"])


def split_note(d: dict) -> str:
    return f"Split: {d['summary']['split']['description']}."


def fmt(value: Any, digits: int = 3) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


# ---------------------------------------------------------------- 1 summary

def headline_tiles(d: dict) -> list[tuple[str, str, str]]:
    m, name = d["metrics"], d["name"]
    ev = m["evaluation"]
    tiles = [
        (f"{name} · Lines processed", f"{m['parse']['lines_processed']:,}",
         f"of {m['parse']['lines_total']:,}"),
        (f"{name} · Parse rate", f"{m['parse']['parse_rate']:.2%}", ""),
        (f"{name} · Time range", m["time_range"][0][:10], f"to {m['time_range'][1][:10]}"),
        (f"{name} · Templates", f"{m['templates']['templates']:,}", m["templates"]["engine"]),
        (f"{name} · Anomalies found", f"{m['anomalies']['total']:,}",
         f"{m['transient_spikes']:,} transient spikes"),
    ]
    if ev.get("mode") == "labeled":
        tiles.append((f"{name} · Held-out F1", fmt(ev["test"]["f1"]),
                      f"flag-everything {fmt(ev['baselines']['flag_everything']['f1'])}"))
    if "vm" in ev:
        life = ev["vm"]["methods"]["lifecycle timing"]
        tiles.append((f"{name} · Listed VMs caught", f"{life['tp']} of {ev['vm']['positive']}",
                      f"{life['fp']} false alarms"))
    risk = d["analysis"].get("vm_risk")
    alarms = f"{risk['predicting_slow_build']['tp'] + risk['predicting_slow_build']['fp']} " \
             "in-progress VM alarms" if risk else "trend warnings only"
    tiles.append((f"{name} · Early warnings", f"{m['trend_warnings']:,}", alarms))
    return tiles


def result_chart(d: dict, big: bool) -> tuple[go.Figure, str, str, str] | None:
    """The headline comparison of one dataset with its baseline."""
    ev = d["metrics"]["evaluation"]
    if "vm" in ev:
        life = ev["vm"]["methods"]["lifecycle timing"]
        window = ev["vm"]["methods"]["window detector"]
        names = ["VM timing", "counting messages", "flag every VM"]
        values = [life["f1"] or 0, window["f1"] or 0, life["baselines"]["flag_everything"]["f1"]]
        unit, how = "F1 on held-out VMs", f"{ev['vm']['vms']} held-out VMs, {ev['vm']['positive']} listed."
    elif ev.get("mode") == "labeled":
        names = ["LogPulse", "flag everything", "random, same rate"]
        values = [ev["test"]["f1"] or 0, ev["baselines"]["flag_everything"]["f1"],
                  ev["baselines"]["random_same_rate"]["f1"] or 0]
        unit = "F1 on held-out windows"
        how = f"{ev['windows']['test']:,} held-out windows, {ev['windows']['test_positive']:,} positive."
    else:
        return None
    verb = "beats" if values[0] > max(values[1:]) else "does not beat"
    figure = sc.bars(names, [{"name": "F1", "values": values, "color": sc.GREY}], text=True)
    figure.data[0].marker.color = [sc.ORANGE, sc.GREY, sc.GREY]
    figure.data[0].marker.pattern.shape = ["", "/", "x"]
    sc.style(figure, f"{d['name']}: {names[0]} {verb} the baselines", y=unit, height=340, big=big,
             legend=False)
    return (figure, f"F1 {values[0]:.2f} against {values[1]:.2f} for {names[1]}.", how,
            "metrics.json")


def summary_section(view: Any, d: dict, datasets: list[dict]) -> None:
    ordered = [d] + [x for x in datasets if x["name"] != d["name"]]
    for item in ordered:
        view.heading(f"{item['name']}: headline")
        view.tiles(headline_tiles(item))
        view.text("**What we found**\n\n" + "\n".join(f"- {s}" for s in insights.findings(
            item["metrics"], item["analysis"], item["query_check"], item["early_warnings"] or [],
            (item["predictions"] or {}).get("predictions", []), item["data_quality"])))
        view.text("**Confidence by capability**")
        view.ratings(insights.capabilities(item["metrics"], item["analysis"], item["query_check"]))
        if chart := result_chart(item, view.big):
            view.chart(*chart, key=f"{item['name']}-headline")
    with view.expander("How the ratings are decided"):
        view.text(insights.RULES)


# ---------------------------------------------------------------- 2 data

def data_section(view: Any, d: dict, datasets: list[dict]) -> None:
    s, m, name = d["summary"], d["metrics"], d["name"]
    files = pd.DataFrame(s["profile"]["files"])
    biggest = files.loc[files["lines"].idxmax()]
    figure = sc.bars(files["file"].tolist(), [{"name": "lines", "values": files["lines"]}],
                     horizontal=True, text=True)
    sc.style(figure, f"{name}: {biggest['file']} holds {biggest['lines'] / files['lines'].sum():.0%} "
             "of the lines", x="lines", height=140 + 50 * len(files), big=view.big, legend=False)
    view.chart(figure, f"{files['lines'].sum():,} lines in {len(files)} file(s).",
               "Newline count per file.", "summary.json", "lines-per-file")

    names = [x["name"] for x in datasets]
    totals = [max(1, sum(x["metrics"]["levels"].values())) for x in datasets]
    series = []
    for label, levels, colour, pattern in (("INFO and other", ("INFO", "DEBUG", "UNKNOWN"), sc.GREY, ""),
                                           ("WARN", ("WARN",), sc.BLUE, "/"),
                                           ("ERROR and FATAL", ("ERROR", "FATAL"), sc.ORANGE, "x")):
        series.append({"name": label, "color": colour, "pattern": pattern, "values": [
            100 * sum(x["metrics"]["levels"].get(v, 0) for v in levels) / t
            for x, t in zip(datasets, totals)]})
    figure = sc.bars(names, series, horizontal=True, mode="stack")
    share = series[2]["values"][names.index(name)]
    sc.style(figure, f"{name}: {share:.2f}% of events are ERROR or FATAL", x="share of events (%)",
             height=260, big=view.big, legend=True)
    view.chart(figure, "Datasets differ widely in how loud they are.",
               "Level field of every parsed event.", "metrics.json", "levels")
    if caution := insights.stack_trace_caution(d["data_quality"]):
        view.caution(caution)

    w = d["windows"]
    series_ = sc.bucket(w, ["volume"], sc.MAX_POINTS)
    figure = go.Figure(go.Scatter(x=series_["start"], y=series_["volume"], mode="lines",
                                  line={"color": sc.GREY, "width": 1}, name="events"))
    sc.held_out_bands(figure, w["start"], held_mask(d))
    peak = w.loc[w["volume"].idxmax()]
    sc.style(figure, f"{name}: volume peaks at {peak['volume']:,} events in one window", x="time",
             y=f"events per {series_.attrs['step']} x {s['grid']['window']}", big=view.big,
             legend=False)
    view.chart(figure, "The shaded part was never used for learning.", split_note(d),
               "windows.csv", "volume")

    top = list(m["components"].items())[:15]
    figure = sc.bars([k for k, _ in top], [{"name": "events", "values": [v for _, v in top]}],
                     horizontal=True)
    sc.style(figure, f"{name}: {top[0][0]} writes the most events", x="events",
             height=140 + 26 * len(top), big=view.big, legend=False)
    view.chart(figure, f"{m['n_components']:,} components in total.",
               "Event counts over all data, training and held-out.", "metrics.json", "components")

    t = d["templates"].head(15)
    labels = [f"T{r.template_id} {r.template[:55]}" for r in t.itertuples()]
    figure = sc.bars(labels, [{"name": "events", "values": t["count"]}], horizontal=True)
    covered = t["count"].sum() / max(1, d["templates"]["count"].sum())
    sc.style(figure, f"{name}: 15 templates cover {covered:.0%} of events", x="events",
             height=160 + 27 * len(t), big=view.big, legend=False)
    view.chart(figure, f"{len(d['templates']):,} templates in total.",
               f"Message templates mined with {m['templates']['engine']}.", "templates.csv",
               "templates")

    clean = m["parse"]["cleaning"]
    keys = {"cleaned_control": "control characters removed", "cleaned_whitespace": "spacing fixed",
            "removed_empty": "empty lines dropped", "removed_banner": "banner lines dropped"}
    values = [clean[k] for k in keys] + [m["parse"]["unparsed"]]
    figure = sc.bars([*keys.values(), "unparsed lines"], [{"name": "lines", "values": values}],
                     horizontal=True, text=True)
    sc.style(figure, f"{name}: parse rate {m['parse']['parse_rate']:.2%}", x="lines", height=300,
             big=view.big, legend=False)
    view.chart(figure, f"{sum(values):,} of {m['parse']['lines_total']:,} lines needed attention.",
               "Counts kept by the parser.", "metrics.json", "cleaning")

    view.heading("Files")
    view.table(files[["file", "bytes", "lines", "format", "format_score"]], key="files")


# ---------------------------------------------------------------- 3 key events

def _event_types(view: Any, d: dict, present: list) -> None:
    w, name, s = d["windows"], d["name"], d["summary"]
    grouped = sc.bucket(w, [t[0] for t in present], 400)
    figure = go.Figure()
    for column, label, colour, pattern in present:
        figure.add_trace(go.Bar(x=grouped["start"], y=grouped[column], name=label,
                                marker={"color": colour, "pattern": {"shape": pattern},
                                        "line": {"width": 0}}))
    figure.update_layout(barmode="stack", bargap=0)
    sc.held_out_bands(figure, w["start"], held_mask(d))
    main = max(present, key=lambda t: w[t[0]].sum())[1]
    sc.style(figure, f"{name}: '{main}' dominates the key events", x="time",
             y=f"events per {grouped.attrs['step']} x {s['grid']['window']}", big=view.big, legend=True)
    absent = [t[1] for t in TYPES if t not in present]
    view.chart(figure, f"Types with no events here: {', '.join(absent) or 'none'}.",
               "Keyword and level rules per line; one line can have several types.",
               "windows.csv", "event-types")


def events_section(view: Any, d: dict, datasets: list[dict]) -> None:
    w, name, s = d["windows"], d["name"], d["summary"]
    view.note(PROXY_NOTE)
    present = [t for t in TYPES if w[t[0]].sum() > 0]
    if present:
        _event_types(view, d, present)
    else:
        view.text("No line in this dataset matches any key-event rule.")
    if caution := insights.stack_trace_caution(d["data_quality"]):
        view.caution(caution)

    median, scale = d["detector"]["baseline"]["error_rate"]
    rate = sc.bucket(w, ["error_rate"], sc.MAX_POINTS, "max")
    figure = go.Figure()
    figure.add_hrect(y0=max(0, median - scale), y1=median + scale, fillcolor="rgba(58,143,209,0.2)",
                     line_width=0)
    figure.add_hline(y=median, line={"color": sc.BLUE, "dash": "dash"})
    figure.add_trace(go.Scatter(x=rate["start"], y=rate["error_rate"], mode="lines",
                                line={"color": sc.GREY, "width": 1}, name="error rate"))
    sc.held_out_bands(figure, w["start"], held_mask(d))
    active = w[w["volume"] > 0]
    above = float((active["error_rate"] > median + scale).mean())
    sc.style(figure, f"{name}: error rate is above its normal band in {above:.0%} of busy windows",
             x="time", y="errors / events in window", big=view.big, legend=False)
    view.chart(figure, "Dashed line: learned median; blue band: plus or minus the robust spread.",
               "Median and 1.4826 x MAD (with a floor) of training windows only.",
               "windows.csv, detector.json", "error-rate")

    new = sc.bucket(w, ["new_template_rate"], sc.MAX_POINTS, "max")
    figure = go.Figure(go.Scatter(x=new["start"], y=new["new_template_rate"], mode="markers",
                                  marker={"color": sc.ORANGE, "size": 5}, name="new template share"))
    sc.held_out_bands(figure, w["start"], held_mask(d))
    held = held_mask(d)
    sc.style(figure, f"{name}: {int(w.loc[held, 'new_templates'].sum()):,} new message types "
             "appear in held-out data", x="time", y="new templates / templates in window",
             height=340, big=view.big, legend=False)
    figure.update_yaxes(range=[0, float(new["new_template_rate"].max()) * 1.1 or 1])
    view.chart(figure, "A burst of new message types can mean the system is doing something unusual.",
               "A template is new at its first appearance (OpenStack: not seen in training files).",
               "windows.csv", "new-templates")

    if d["latency"]:
        items = d["latency"]["endpoints"][:6]
        edges = np.array(d["latency"]["edges_ms"])
        centres = np.sqrt(edges[:-1] * edges[1:])
        figure = sc.small_multiples([e["name"][:42] for e in items])
        for i, e in enumerate(items):
            row, col = divmod(i, 2)
            for part, colour, label in (("fit", sc.GREY, "training"), ("held_out", sc.ORANGE, "held-out")):
                figure.add_trace(go.Scatter(
                    x=centres, y=e[part], mode="lines", name=label, legendgroup=label,
                    showlegend=i == 0, line={"color": colour, "shape": "hvh",
                                             "dash": "solid" if part == "fit" else "dot"}),
                    row=row + 1, col=col + 1)
            figure.add_vline(x=e["p95_ms"], line={"color": sc.BLUE, "dash": "dash"},
                             row=row + 1, col=col + 1)
        figure.update_xaxes(type="log")
        slowest = max(items, key=lambda e: e["p95_ms"])
        sc.style(figure, f"{name}: slowest endpoint p95 is {slowest['p95_ms']:,.0f} ms",
                 height=240 * int(np.ceil(len(items) / 2)), big=view.big, legend=True)
        figure.update_layout(margin={"t": 120}, legend={"y": 1.05},
                             title={"y": 1, "yref": "container", "yanchor": "top",
                                    "pad": {"t": 10}})
        figure.update_xaxes(title_text="latency (ms, log scale)")
        figure.update_yaxes(title_text="requests")
        view.chart(figure, "Dashed blue line: that endpoint's p95 on training data.",
                   "A request slower than its endpoint's p95 counts as a slow request.",
                   "latency.json", "latency")

    comp = d["agg_components"]
    top = comp.groupby("component")["errors"].sum().nlargest(10)
    top = top[top > 0]
    if len(top):
        step = max(1, int(np.ceil(len(w) / 200)))
        grid = (comp[comp["component"].isin(top.index)]
                .assign(bucket=lambda f: f["window"] // step)
                .pivot_table(index="component", columns="bucket", values="errors", aggfunc="sum")
                .reindex(index=top.index, columns=range(int(np.ceil(len(w) / step))))
                .fillna(0))
        times = [str(w["start"].iloc[min(b * step, len(w) - 1)])[:16] for b in grid.columns]
        figure = go.Figure(go.Heatmap(
            z=np.log10(grid.to_numpy() + 1), x=times, y=list(grid.index), colorscale="Cividis",
            customdata=grid.to_numpy(), colorbar={"title": "errors<br>(log10)"},
            hovertemplate="%{y}<br>%{x}<br>%{customdata:,.0f} errors<extra></extra>"))
        figure.update_xaxes(type="category", nticks=8)
        figure.update_yaxes(autorange="reversed")
        sc.style(figure, f"{name}: {top.index[0]} produces {top.iloc[0] / comp['errors'].sum():.0%} "
                 "of all errors", x="time", y="component or service", height=max(280, 140 + 34 * len(top)),
                 big=view.big)
        view.chart(figure, "Bright cells are error bursts. Training and held-out periods are both shown.",
                   "Errors per component per time bucket, log colour scale.",
                   "agg_components.parquet", "error-heatmap")


# ---------------------------------------------------------------- 4 anomalies

def clicked_episode(clicked: list, count: int) -> int:
    """The episode behind the clicked marker; the first one when it has no stored evidence."""
    for value in clicked:
        if isinstance(value, (list, tuple)):
            value = value[0] if value else None
        if value is not None and 0 <= int(value) < count:
            return int(value)
    return 0

def anomaly_section(view: Any, d: dict, datasets: list[dict]) -> None:
    w, name, s = d["windows"], d["name"], d["summary"]
    episodes = d["anomalies"] or []
    real = [e for e in episodes if e["kind"] == "anomaly"]
    spikes = [e for e in episodes if e["kind"] != "anomaly"]
    drivers = Counter(e["driver"] for e in (real or spikes))
    signal = drivers.most_common(1)[0][0] if drivers else "errors"
    log = w[signal].max() > 50 * max(1.0, float(w[signal].median()))
    positive = w[signal] > 0 if log else True
    quiet = ((w["volume"] > 0) & positive).to_numpy(copy=True)
    for e in real:
        quiet[e["start"]:e["end"] + 1] = False
    normal = sc.bucket(w[quiet].reset_index(drop=True), [signal], sc.MAX_POINTS, "max")
    figure = go.Figure(go.Scatter(x=normal["start"], y=normal[signal], mode="markers",
                                  name="normal window", marker={"color": sc.GREY, "size": 3}))
    inside = np.zeros(len(w), dtype=bool)
    for e in real:
        inside[e["start"]:e["end"] + 1] = True
    shown = sorted((e for e in real or spikes if e.get("evidence")), key=lambda e: -e["max_z"])
    episode = np.full(len(w), -1)
    for number, e in enumerate(shown):
        episode[e["start"]:e["end"] + 1] = number
    figure.add_trace(go.Scatter(x=w["start"][inside], y=w[signal][inside], mode="markers",
                                name="anomaly window", customdata=episode[inside],
                                marker={"color": sc.ORANGE, "size": 6}))
    peaks = [e["start"] for e in spikes]
    figure.add_trace(go.Scatter(x=w["start"].iloc[peaks], y=w[signal].iloc[peaks], mode="markers",
                                name="transient spike", customdata=episode[peaks], marker={"symbol": "diamond-open", "size": 7,
                                                                "color": sc.GREY}))
    labelled = s["parse"]["label_kind"] != "none"
    if labelled:
        truth = (w["label_events"] > 0).to_numpy()
        figure.add_trace(go.Scatter(x=w["start"][truth], y=np.full(truth.sum(), 0.5 if log else 0),
                                    mode="markers", name="labelled alert",
                                    marker={"symbol": "line-ns-open", "size": 12, "color": sc.BLUE}))
    if shown:
        ids = list(range(len(shown)))
        figure.add_trace(go.Scatter(
            x=[w["start"].iloc[e["start"]] for e in shown],
            y=[w[signal].iloc[e["start"]] for e in shown], customdata=ids, mode="markers",
            name="click for evidence", marker={"symbol": "circle-open", "size": 11,
                                               "color": sc.ORANGE}))
    if log:
        figure.update_yaxes(type="log")
    sc.held_out_bands(figure, w["start"], held_mask(d))
    sc.style(figure, f"{name}: {len(real):,} anomalies and {len(spikes):,} one-off spikes",
             x="time", y=f"{signal} per window" + (" (log)" if log else ""), height=470,
             big=view.big, legend=True)
    clicked = view.chart(figure, "Orange windows are anomalies; blue ticks are real labelled alerts.",
                         f"'{signal}' is the signal that most often drives episodes. {split_note(d)}",
                         "windows.csv, anomalies.json", "timeline", selectable=True)
    view.caution("Scores credit a whole episode, including its first windows before it was long "
                 "enough to count. Live detection would lag.")

    if shown:
        view.heading("Evidence drawer")
        labels = [f"{e['evidence']['window']['start']}  {e['category']}  ({e['severity']}, "
                  f"{e['kind'].replace('_', ' ')})" for e in shown]
        default = clicked_episode(clicked, len(shown))
        choice = view.select("Episode (click a circle on the chart, or pick here)", labels,
                             f"episode-{default}", default)
        ev = shown[choice]["evidence"]
        view.text(f"**Window:** {ev['window']['start']} to {ev['window']['end']} · **driven by** "
                  f"{shown[choice]['driver']}")
        view.table(pd.DataFrame([{"metric": k, "usual (baseline)": v["baseline"],
                                  "observed max": v["observed_max"]}
                                 for k, v in ev["metrics"].items()
                                 if v["observed_max"] > v["baseline"]]), key="drawer-metrics")
        view.table(pd.DataFrame(ev["top_templates"]), key="drawer-templates")
        view.code("\n".join(f"{ln['source_file']}:{ln['line_no']}  {ln['text']}"
                            for ln in ev["lines"][:3]))
        view.note(f"Evidence is stored for the {len([e for e in real if e.get('evidence')]):,} "
                  f"strongest of {len(real):,} anomalies. Source: anomalies.json")

    order = ["critical", "high", "medium", "low"]
    counts = Counter(e["severity"] for e in real)
    if real:
        figure = sc.bars(order, [{"name": "episodes", "values": [counts[k] for k in order],
                                  "color": sc.ORANGE}], text=True)
        top = counts.most_common(1)[0][0]
        sc.style(figure, f"{name}: most anomalies are rated {top}", x="severity", y="episodes",
                 height=320, big=view.big, legend=False)
        notice = "Severity is a rule of thumb, not a probability."
        if counts[top] > 0.8 * len(real):
            notice += f" {counts[top]} of {len(real)} share one level, so it barely ranks them."
        view.chart(figure, notice,
                   "From peak z-score, duration and FATAL lines.", "anomalies.json", "severity")
        types = report.category_counts(real)
        figure = sc.bars(list(types), [{"name": "episodes", "values": list(types.values()),
                                        "color": sc.ORANGE}], horizontal=True, text=True)
        sc.style(figure, f"{name}: {max(types, key=types.get)} is the most common type",
                 x="episodes", height=300, big=view.big, legend=False)
        view.chart(figure, "'Resource pressure' is a keyword proxy.",
                   "The first matching category of each episode.", "anomalies.json", "types")
    else:
        view.text("No episode passed the rule for an anomaly, so there is no severity or type chart.")

    if not labelled:
        return
    view.heading("Sensitivity: try other thresholds")
    det = d["detector"]
    z = view.slider("z threshold", sorted(set(Z_CHOICES) | {det["z_threshold"]}), "z",
                    det["z_threshold"])
    k = view.slider("k (consecutive windows)", [1, 2, 3, 4, 5, 6], "k", det["consecutive_k"])
    result = reflag.evaluate(d["window_scores"], w, z, k, det["min_signals"])
    base = d["metrics"]["evaluation"]["baselines"]["flag_everything"]
    flagged = sum(e["kind"] == "anomaly" for e in
                  reflag.episodes(d["window_scores"], z, k, det["min_signals"]))
    view.metrics([(f"Precision at z={z:g}, k={k}", fmt(result["precision"]),
                   f"flag-everything {fmt(base['precision'])}"),
                  (f"Recall at z={z:g}, k={k}", fmt(result["recall"]),
                   f"flag-everything {fmt(base['recall'])}"),
                  (f"F1 at z={z:g}, k={k}", fmt(result["f1"]),
                   f"flag-everything {fmt(base['f1'])}"),
                  ("Anomaly episodes", f"{flagged:,}", "all data")])
    view.caution(f"Run settings are z={det['z_threshold']:g}, k={det['consecutive_k']}, chosen on "
                 "training data. Moving these sliders scores held-out data, so a better value found "
                 "here is not a fair result.")


# ---------------------------------------------------------------- 5 early warning

def _warning_bars(view: Any, d: dict) -> None:
    warnings = d["early_warnings"] or []
    if not warnings:
        view.text("The trend test raised no warnings.")
        return
    w, width = d["windows"], d["summary"]["grid"]["width"]
    unit, scale = ("hours", 3600) if width >= 3600 else ("minutes", 60)
    labels, leads, notes = [], [], []
    for item in warnings:
        raised = item["raised"]
        after = item.get("next_positive")
        lead = None if after is None else (after - raised) * width / scale
        part = "held-out" if item.get("in_test") else "training"
        labels.append(f"{str(w['start'].iloc[raised])[:16]} ({part})")
        leads.append(lead or 0)
        notes.append("no labelled event followed" if lead is None else f"{lead:g} {unit}")
    followed = sum(item.get("next_positive") is not None for item in warnings)
    figure = go.Figure(go.Bar(x=leads, y=labels, orientation="h", text=notes, textposition="outside",
                              marker={"color": sc.ORANGE}))
    figure.update_xaxes(range=[0, max([*leads, 1]) * 1.9])
    sc.style(figure, f"{d['name']}: {followed} of {len(warnings)} trend warnings were followed by "
             "a labelled event", x=f"{unit} from warning to event", height=150 + 55 * len(warnings),
             big=view.big, legend=False)
    view.chart(figure, "A warning with no bar was a false alarm within its horizon.",
               "Rising trend (Mann-Kendall) over 12 past windows; event = next labelled window.",
               "early_warnings.json", "warning-leads")
    view.code("\n".join(f"{ln['source_file']}:{ln['line_no']}  {ln['text'][:200]}"
                        for item in warnings for ln in item.get("evidence", {}).get("lines", [])[-1:]))


def early_section(view: Any, d: dict, datasets: list[dict]) -> None:
    ev, name = d["metrics"]["evaluation"], d["name"]
    row = insights.early_warning(d["metrics"], d["analysis"])
    view.ratings([row])
    if early := ev.get("early_warning"):
        view.tiles([("Trend warnings (held-out)", f"{early['trend_warnings_in_test']}", ""),
                    ("Alert runs warned", f"{early['runs_with_prior_warning']} of "
                     f"{early['positive_runs']}", ""),
                    ("Warnings followed", f"{early['warnings_followed']}",
                     f"random warning: {fmt(early['chance_followed'], 2)}")])
    _warning_bars(view, d)

    risk = d["vm_risk"]
    pred = d["prediction"]
    if risk:
        leads = [r["lead_s"] for r in risk["rows"] if r["alarm"] and r["exceeded"]
                 and r["lead_s"] is not None]
        figure = go.Figure(go.Histogram(x=leads, marker={"color": sc.ORANGE}, nbinsx=12))
        median = risk["median_lead_s"]
        sc.style(figure, f"{name}: correct in-progress alarms came a median {median or 0:.1f} s early",
                 x="seconds between alarm and end of build", y="VMs", height=330, big=view.big,
                 legend=False)
        view.chart(figure, f"{len(leads)} alarms on builds that really ran over the limit.",
                   "Alarm time from limits learned on normal training VMs.", "vm_risk.json",
                   "vm-leads")
        view.caution(insights.vm_caveat(ev["vm"]["positive"]))
        _vm_example(view, d, risk)
    elif pred:
        lead = pred["lead_time"]
        hours = list(range(1, pred["horizon"] + 1))
        figure = sc.bars(hours, [{"name": "alert runs", "color": sc.ORANGE,
                                  "values": [lead["distribution"][str(h)] for h in hours]}], text=True)
        verdict = "fewer than" if lead["warned"] < lead["expected_warned_if_random"] else "more than"
        sc.style(figure, f"{name}: model alarms preceded {lead['warned']} of {lead['alert_runs']} "
                 f"alert runs, {verdict} random alarms", x="lead time (windows)", y="alert runs",
                 height=330, big=view.big, legend=False)
        view.chart(figure, f"Scattered random alarms at the same rate would precede about "
                   f"{lead['expected_warned_if_random']:g}.",
                   "Earliest alarm in the windows before each alert run in the test 20%.",
                   "prediction.json", "model-leads")
        if caution := insights.calibration_caution(d["analysis"]):
            view.caution(caution)


def _vm_example(view: Any, d: dict, risk: dict) -> None:
    alarms = sorted((r for r in risk["rows"] if r["alarm"]), key=lambda r: not r["labelled"])
    steps = {v["instance"]: v for v in d["vm_steps"] or []}
    alarms = [r for r in alarms if r["instance"] in steps]
    if not alarms:
        return
    view.heading("One VM, while it was building")
    labels = [f"{r['instance'][:8]}" + ("  LISTED" if r["labelled"] else "") for r in alarms]
    row = alarms[view.select("VM with an alarm", labels, "early-vm")]
    vm = steps[row["instance"]]
    points = [(0.0, "claim", vm["steps"][0]["from_line"] if vm["steps"] else row["claim_line"])]
    points += [(s["start_s"] + s["seconds"], s["step"], s["to_line"]) for s in vm["steps"]
               if row["build_s"] is None or s["start_s"] + s["seconds"] <= row["build_s"] + 0.5]
    rows = [p[1] for p in points]
    figure = go.Figure(go.Scatter(
        x=[p[0] for p in points], y=rows, mode="markers", name="log event",
        hovertext=[f"{vm['source_file']}:{p[2]}" for p in points],
        marker={"size": 12, "color": sc.GREY}))
    model = risk["model"]
    figure.add_vline(x=model["limit_build"], line={"color": sc.BLUE, "dash": "dash"},
                     annotation_text=f"build limit {model['limit_build']:.1f} s")
    figure.add_trace(go.Scatter(x=[row["alarm_at_s"]], y=["ALARM"], mode="markers", name="alarm",
                                marker={"symbol": "x", "size": 16, "color": sc.ORANGE}))
    figure.add_vline(x=row["alarm_at_s"], line={"color": sc.ORANGE, "dash": "dot"})
    if row["build_s"] is not None:
        figure.add_trace(go.Scatter(x=[row["build_s"]], y=["build finished"], mode="markers",
                                    name="build finished",
                                    marker={"symbol": "square", "size": 14, "color": sc.BLUE}))
    order = rows[:1] + ["ALARM"] + rows[1:] + ["build finished"]
    figure.update_yaxes(categoryorder="array", categoryarray=order[::-1])
    outcome = ("never finished building" if row["build_s"] is None else
               f"finished after {row['build_s']:.1f} s, "
               + ("over the limit" if row["exceeded"] else "within the limit (false alarm)"))
    sc.style(figure, f"VM {row['instance'][:8]}: alarm at {row['alarm_at_s']:.1f} s, {outcome}",
             x="seconds after the claim", height=400, big=view.big, legend=False)
    view.chart(figure, f"Alarm rule: {row['rule']}.", "Hover an event for its file and line.",
               "vm_risk.json, vm_steps.json", "vm-example")


# ---------------------------------------------------------------- 6 VM timing

def vm_section(view: Any, d: dict, datasets: list[dict]) -> None:
    ev = d["metrics"]["evaluation"]
    if d["vms"] is None or "vm" not in ev:
        view.text(f"{d['name']} has no VM lifecycles. Choose the OpenStack dataset.")
        return
    table, limits = d["vms"], d["metrics"]["lifecycle"]["limits"]
    view.caution(insights.vm_caveat(ev["vm"]["positive"]))
    phases = list(limits)
    normal = table[table["fit"]]
    figure = sc.small_multiples([f"{p} (limit {limits[p]['limit']:.1f} s)" for p in phases])
    hidden = 0
    for i, phase in enumerate(phases):
        row, col = divmod(i, 2)
        values = normal[f"{phase}_s"].dropna()
        top = limits[phase]["limit"] * 1.5
        hidden += int((values > top).sum())
        figure.add_trace(go.Histogram(x=values[values <= top], marker={"color": sc.GREY}, nbinsx=40),
                         row=row + 1, col=col + 1)
        figure.add_vline(x=limits[phase]["limit"], line={"color": sc.ORANGE, "dash": "dash"},
                         row=row + 1, col=col + 1)
    sc.style(figure, f"Normal builds take a median {limits['build']['median']:.1f} s; the limit is "
             f"{limits['build']['limit']:.1f} s", height=520, big=view.big, legend=False)
    figure.update_xaxes(title_text="seconds")
    figure.update_yaxes(title_text="VMs")
    view.chart(figure, f"Dashed line: p{d['metrics']['lifecycle']['percentile']:g} limit.",
               f"{len(normal):,} normal training VMs; {hidden} very long values are off the axis.",
               "vm_lifecycle.csv, metrics.json", "durations")

    held = table[~table["fit"]]
    rng = np.random.default_rng(0)
    figure = go.Figure()
    groups = (("not listed, within limits", ~held["labelled"] & ~held["flagged"], sc.GREY, "circle"),
              ("not listed, flagged", ~held["labelled"] & held["flagged"], sc.ORANGE, "x"),
              ("listed", held["labelled"], sc.BLUE, "diamond"))
    for label, mask, colour, symbol in groups:
        part = held[mask]
        x, y, text = [], [], []
        for i, phase in enumerate(phases):
            values = (part[f"{phase}_s"] / limits[phase]["limit"])
            keep = values.notna()
            x += list(i + rng.uniform(-0.28, 0.28, keep.sum()))
            y += list(np.minimum(values[keep], 3))
            text += [f"{v[:8]} {phase}" for v in part.loc[keep, "instance"]]
        figure.add_trace(go.Scatter(x=x, y=y, mode="markers", name=label, hovertext=text,
                                    marker={"color": colour, "symbol": symbol,
                                            "size": 11 if label == "listed" else 6}))
    figure.add_hline(y=1, line={"color": sc.ORANGE, "dash": "dash"})
    figure.update_xaxes(tickvals=list(range(len(phases))), ticktext=phases)
    life = ev["vm"]["methods"]["lifecycle timing"]
    sc.style(figure, f"{life['tp']} of {ev['vm']['positive']} listed VMs are above a limit, and so "
             f"are {life['fp']} unlisted ones", x="lifecycle phase",
             y="duration / limit (capped at 3)", height=460, big=view.big, legend=True)
    view.chart(figure, "Anything above the dashed line is flagged.",
               f"{ev['vm']['vms']} held-out VMs; limits from training VMs only.",
               "vm_lifecycle.csv", "strip")

    methods = ev["vm"]["methods"]
    positive, total = ev["vm"]["positive"], ev["vm"]["vms"]
    names = ["lifecycle timing", "window detector", "flag every VM"]
    rows = [methods[names[0]], methods[names[1]], {"tp": positive, "fp": total - positive, "fn": 0}]
    figure = sc.bars(names, [
        {"name": "caught", "values": [r["tp"] for r in rows], "color": sc.BLUE},
        {"name": "false alarms", "values": [r["fp"] for r in rows], "color": sc.ORANGE, "pattern": "/"},
        {"name": "missed", "values": [r["fn"] for r in rows], "color": sc.GREY, "pattern": "x"}],
        text=True)
    sc.style(figure, f"Timing catches {rows[0]['tp']}, counting messages catches {rows[1]['tp']} of "
             f"{positive} listed VMs", y="VMs", height=380, big=view.big, legend=True)
    view.chart(figure, f"Flagging every VM catches all, with {total - positive} false alarms.",
               "Confusion counts per method on held-out VMs.", "metrics.json", "vm-confusion")

    steps = d["vm_steps"] or []
    if not steps:
        return
    listed = set(held.loc[held["labelled"], "instance"])
    flagged = set(held.loc[held["flagged"], "instance"])
    steps = sorted(steps, key=lambda v: (v["instance"] not in listed, v["instance"] not in flagged,
                                         v["instance"]))
    labels = [v["instance"][:8] + ("  LISTED" if v["instance"] in listed else
                                   "  flagged" if v["instance"] in flagged else "") for v in steps]
    view.heading("Per-VM timeline")
    vm = steps[view.select("Held-out VM", labels, "gantt-vm")]
    normal_steps = {r["step"]: r for i in (d["rootcause"] or {}).get("vm_incidents", [])
                    for r in i["ranking"]}
    over = [s["seconds"] > normal_steps.get(s["step"], {}).get("limit", np.inf) for s in vm["steps"]]
    figure = go.Figure(go.Bar(
        orientation="h", base=[s["start_s"] for s in vm["steps"]],
        x=[s["seconds"] for s in vm["steps"]], y=[s["step"] for s in vm["steps"]],
        marker={"color": [sc.ORANGE if o else sc.GREY for o in over],
                "pattern": {"shape": ["/" if o else "" for o in over]}},
        text=[f"{s['seconds']:.1f} s" + (" over limit" if o else "") for s, o in zip(vm["steps"], over)],
        textposition="outside",
        hovertext=[f"{vm['source_file']}:{s['from_line']} to {s['to_line']}" for s in vm["steps"]]))
    figure.update_yaxes(autorange="reversed")
    longest = max(vm["steps"], key=lambda s: s["seconds"] - normal_steps.get(s["step"], {}).get(
        "median", s["seconds"]))
    sc.style(figure, f"VM {vm['instance'][:8]}: most time lost in '{longest['step']}'",
             x="seconds after the claim", height=380, big=view.big, legend=False)
    view.chart(figure, "Hatched orange steps are slower than the normal step limit.",
               "Step times between log markers; hover for file and lines.",
               "vm_steps.json, rootcause.json", "gantt")


# ---------------------------------------------------------------- 7 evaluation

def _comparison(view: Any, d: dict, names: list[str], rows: list[dict], title: str, how: str,
                key: str) -> None:
    metrics = ["precision", "recall", "f1"]
    looks = [(sc.ORANGE, ""), (sc.GREY, "/"), (sc.GREY, "x")]
    figure = sc.bars(["precision", "recall", "F1"], [
        {"name": n, "values": [r[m] if r[m] is not None else 0 for m in metrics], "color": c,
         "pattern": p} for n, r, (c, p) in zip(names, rows, looks)], text=True)
    sc.style(figure, title, y="score (0 to 1)", height=380, big=view.big, legend=True)
    view.chart(figure, "An undefined precision (nothing flagged) is drawn as 0.", how,
               "metrics.json", key)


def evaluation_section(view: Any, d: dict, datasets: list[dict]) -> None:
    name, ev = d["name"], d["metrics"]["evaluation"]
    if "vm" in ev:
        methods = ev["vm"]["methods"]
        life = methods["lifecycle timing"]
        flag_all = life["baselines"]["flag_everything"]
        verb = "beats" if (life["f1"] or 0) > flag_all["f1"] else "does not beat"
        _comparison(view, d, ["VM timing", "counting messages", "flag every VM"],
                    [life, methods["window detector"], flag_all],
                    f"{name} VMs: timing {verb} flagging every VM (F1 {fmt(life['f1'], 2)} vs "
                    f"{fmt(flag_all['f1'], 2)})",
                    f"{ev['vm']['vms']} held-out VMs, {ev['vm']['positive']} listed.", "vm-scores")
        view.caution(insights.vm_caveat(ev["vm"]["positive"]))
    elif ev.get("mode") == "labeled":
        base = ev["baselines"]
        verb = "beats" if (ev["test"]["f1"] or 0) > base["flag_everything"]["f1"] else "does not beat"
        _comparison(view, d, ["LogPulse", "flag everything", "random, same rate"],
                    [ev["test"], base["flag_everything"], base["random_same_rate"]],
                    f"{name} detection {verb} flagging everything (F1 {fmt(ev['test']['f1'], 2)} vs "
                    f"{fmt(base['flag_everything']['f1'], 2)})",
                    f"{ev['windows']['test']:,} held-out windows, {ev['windows']['test_positive']:,} "
                    "positive.", "detection-scores")
    else:
        view.text("No labels, so there is nothing to evaluate against.")
        return

    test = ev["test"]
    figure = sc.confusion(test["tp"], test["fp"], test["fn"], test["tn"])
    sc.style(figure, f"{name} windows: {test['tp']:,} caught, {test['fp']:,} false alarms, "
             f"{test['fn']:,} missed", height=340, big=view.big)
    view.chart(figure, "Shade shows the share of each row.", "Held-out windows only.",
               "metrics.json", "confusion")

    if ev.get("k_comparison"):
        rows = ev["k_comparison"]
        chosen = ev["params"]["consecutive_k"]
        figure = sc.bars([f"k={r['k']}" + (" (used)" if r["k"] == chosen else "") for r in rows],
                         [{"name": "F1", "values": [r["f1"] for r in rows]}], text=True)
        figure.data[0].marker.color = [sc.ORANGE if r["k"] == chosen else sc.GREY for r in rows]
        best = max(rows, key=lambda r: r["f1"])
        used = next(r for r in rows if r["k"] == chosen)
        cost = best["f1"] - used["f1"]
        title = (f"The spike rule costs {cost:.3f} of F1 against k={best['k']}" if cost > 0.0005
                 else f"k={chosen} also gives the best held-out F1")
        sc.style(figure, title, y="held-out F1", height=330, big=view.big, legend=False)
        view.chart(figure, "k is how many windows in a row make an anomaly; k=1 keeps one-off spikes.",
                   "Other thresholds re-tuned on training data for each k.", "metrics.json", "f1-k")

    if ev.get("train_f1") is not None:
        det = d["detector"]
        grid = sorted(set(Z_CHOICES) | {det["z_threshold"]})
        values = [reflag.evaluate(d["window_scores"], d["windows"], z, det["consecutive_k"],
                                  det["min_signals"], "fit")["f1"] for z in grid]
        figure = go.Figure(go.Scatter(x=grid, y=values, mode="lines+markers", name="F1 on training",
                                      line={"color": sc.GREY}))
        figure.add_trace(go.Scatter(x=[det["z_threshold"]], y=[ev["train_f1"]], mode="markers",
                                    name="chosen", marker={"color": sc.ORANGE, "size": 16,
                                                           "symbol": "star"}))
        sc.style(figure, f"z={det['z_threshold']:g} was chosen on training windows (F1 "
                 f"{ev['train_f1']:.3f})", x="z threshold", y="F1 on training windows", height=330,
                 big=view.big, legend=True)
        view.chart(figure, "This is the tuning view; held-out data plays no part in it.",
                   f"k={det['consecutive_k']}, minimum events {det['min_events']}.",
                   "window_scores.parquet, detector.json", "z-sweep")

    if d["prediction"] and d["risk_windows"] is not None:
        _pr_curve(view, d)
    if d["forecast"]:
        _forecast(view, d)
    with view.expander("Leakage controls"):
        view.text(f"- Detection: {d['summary']['split']['description']}.")
        if d["prediction"]:
            parts = d["prediction"]["windows"]
            view.text(f"- Prediction: {parts['train']:,} training, {parts['validation']:,} validation "
                      f"and {parts['test']:,} test windows, in time order, with a gap between them.")
        view.text(insights.doc_section(d["architecture"], "5.2") or "Test list not available.")


def _pr_curve(view: Any, d: dict) -> None:
    from_labels = d["risk_windows"]
    test = from_labels[from_labels["split"] == "test"]
    truth = test["outcome"].to_numpy(dtype=bool)
    figure = go.Figure()
    for column, label, colour, dash in (("risk", "after calibration", sc.ORANGE, "solid"),
                                        ("raw", "before calibration", sc.ORANGE, "dot")):
        if column not in test:
            continue
        order = np.argsort(-test[column].to_numpy(), kind="stable")
        hits = np.cumsum(truth[order])
        precision = hits / np.arange(1, len(order) + 1)
        recall = hits / max(1, truth.sum())
        step = max(1, len(order) // 600)
        figure.add_trace(go.Scatter(x=recall[::step], y=precision[::step], mode="lines", name=label,
                                    line={"color": colour, "dash": dash}))
    chance = d["prediction"]["base_rate_test"]
    figure.add_hline(y=chance, line={"color": sc.GREY, "dash": "dash"},
                     annotation_text=f"chance {chance:.3f}")
    row = insights.prediction(d["metrics"], d["analysis"])
    title = {"Weak": "Prediction shows no reliable skill", "Partial": "Prediction shows some skill",
             "Strong": "Prediction clearly beats chance"}[row["rating"]]
    sc.style(figure, f"{d['name']}: {title.lower()}", x="recall", y="precision", height=430,
             big=view.big, legend=True)
    figure.update_yaxes(range=[0, 1])
    view.chart(figure, row["reason"][0].upper() + row["reason"][1:] + ".",
               f"Test 20% only. Target: {d['prediction']['target']}.",
               "risk_windows.parquet, prediction.json", "pr-curve")
    if caution := insights.calibration_caution(d["analysis"]):
        view.caution(caution)
    models = d["prediction"]["models"]
    view.table(pd.DataFrame([{"model or baseline": n, "test PR-AUC": v["test_pr_auc"],
                              "before calibration": v.get("uncalibrated_test_pr_auc"),
                              "calibration slope": v.get("calibration_slope"), **{
                                  k: v["test"][k] for k in ("precision", "recall", "f1")}}
                             for n, v in models.items()]
                            + [{"model or baseline": n, "test PR-AUC": v["pr_auc"],
                                **{k: v[k] for k in ("precision", "recall", "f1")}}
                               for n, v in d["prediction"]["baselines"].items()]), key="pr-table")


def _forecast(view: Any, d: dict) -> None:
    fc, w = d["forecast"], d["windows"]
    view.heading("Forecasting")
    row_ = insights.forecasting(d["metrics"], d["analysis"])
    view.ratings([row_])
    origins = [r["window"] for r in fc["rows"]]
    busiest = max(range(len(origins)), key=lambda i: fc["rows"][i]["indicator"])
    choice = view.slider("Forecast origin (test window number)", list(range(len(origins))), "origin",
                         busiest)
    origin, horizon = origins[choice], fc["horizon"]
    first, last = max(0, origin - 48), min(len(w) - 1, origin + horizon)
    x = w["start"].iloc[first:last + 1]
    ahead = w["start"].iloc[origin + 1:origin + 1 + horizon]
    names = list(fc["by_method"])
    banded = names[view.select("80% band for", names, "band",
                               names.index(fc["chosen"]))]
    figure = go.Figure()
    values = fc["by_method"][banded]["forecast"][choice]
    low = [max(0.0, v + e) for v, e in zip(values, fc["by_method"][banded]["interval_low"])]
    high = [v + e for v, e in zip(values, fc["by_method"][banded]["interval_high"])]
    figure.add_trace(go.Scatter(x=list(ahead) + list(ahead)[::-1], y=high + low[::-1], fill="toself",
                                fillcolor="rgba(230,159,0,0.18)", line={"width": 0},
                                name="80% band", hoverinfo="skip"))
    figure.add_trace(go.Scatter(x=x, y=fc["series"][first:last + 1], name="actual",
                                line={"color": sc.BLUE}))
    for method, dash in zip(names, ("dot", "dash", "solid")):
        colour = sc.GREY if "baseline" in method else sc.ORANGE
        figure.add_trace(go.Scatter(x=ahead, y=fc["by_method"][method]["forecast"][choice],
                                    name=method, line={"color": colour, "dash": dash}))
    figure.add_hline(y=fc["threshold"], line={"color": sc.GREY, "dash": "longdash"},
                     annotation_text="threshold")
    methods = fc["methods"]
    best = min(methods, key=lambda m: methods[m]["test_mae"])
    sc.style(figure, f"{d['name']}: {best} has the lowest forecast error", x="time",
             y=fc["indicator"], height=440, big=view.big, legend=True)
    view.chart(figure, "Compare each orange line with the blue actual values after the origin.",
               "Rolling-origin backtest on test data; band from validation errors.",
               "forecast.json", "forecast")
    figure = sc.bars(list(methods), [{"name": "test MAE",
                                      "values": [methods[m]["test_mae"] for m in methods]}])
    figure.data[0].marker.color = [sc.GREY if "baseline" in m else sc.ORANGE for m in methods]
    figure.data[0].text = [f"{methods[m]['test_mae']:.2f}" for m in methods]
    sc.style(figure, f"Test error: {best} is best (lower is better)", y="mean absolute error",
             height=310, big=view.big, legend=False)
    view.chart(figure, "Grey is the baseline: carry the last value forward.",
               f"All {fc['test_origins']:,} test origins, {horizon} steps ahead.", "forecast.json",
               "mae")
    ttf = {m: v["time_to_failure"] for m, v in methods.items()}
    figure = sc.bars(list(ttf), [
        {"name": "estimates made", "values": [t["estimates"] for t in ttf.values()],
         "color": sc.GREY, "pattern": "/"},
        {"name": "correct", "values": [t["correct_within_tolerance"] for t in ttf.values()],
         "color": sc.ORANGE}], text=True)
    real = next(iter(ttf.values()))["real_crossings"]
    right = max(t["correct_within_tolerance"] for t in ttf.values())
    sc.style(figure, f"At best {right} time-to-threshold estimates were right ({real} real crossings)",
             y="estimates", height=330, big=view.big, legend=True)
    view.chart(figure, f"Correct means within {next(iter(ttf.values()))['tolerance_windows']} windows.",
               "Only origins currently below the threshold.", "forecast.json", "ttf")


# ---------------------------------------------------------------- 8 root cause

def rootcause_section(view: Any, d: dict, datasets: list[dict]) -> None:
    payload, name = d["rootcause"], d["name"]
    validation = payload["validation"]
    view.ratings([insights.root_cause(d["metrics"], d["analysis"])])
    if "windows" in validation:
        parts = [("all incidents", "windows"), ("training period", "windows_fit"),
                 ("held-out", "windows_test")]
        parts = [(label, validation[key]) for label, key in parts if key in validation]
        majority = validation["windows"]["majority_component"]
        view.table(pd.DataFrame([{
            "incidents": label, "with alerts": v["with_alerts"], "top-1 correct": v["top1"],
            "top-2 correct": v["top2"], "most-errors rule": v["most_errors_baseline"],
            f"always {majority}": v["majority_baseline"]} for label, v in parts]), key="accuracy")
        shown = [(label, v) for label, v in parts if label != "all incidents"] or parts
        figure = sc.bars([label for label, _ in shown], [
            {"name": n, "color": c, "pattern": p,
             "values": [v[key] / max(1, v["with_alerts"]) for _, v in shown]}
            for n, key, c, p in (("top-1", "top1", sc.ORANGE, ""),
                                 ("most-errors rule", "most_errors_baseline", sc.GREY, "/"),
                                 (f"always {majority}", "majority_baseline", sc.GREY, "x"))],
            text=True)
        held = shown[-1][1]
        gain = held["top1"] - held["most_errors_baseline"]
        n = held["with_alerts"]
        share = gain / max(1, n)
        title = (f"Ranking is no better than the one-line rule" if gain <= 0 else
                 f"Ranking barely beats the one-line rule ({gain} more of {n})"
                 if share < insights.ROOT_WEAK else
                 f"Ranking beats the one-line rule ({gain} more of {n})")
        sc.style(figure, f"{name} {shown[-1][0]}: {title.lower()}", y="share of incidents correct",
                 height=360, big=view.big, legend=True)
        view.chart(figure, "'Truth' is the component with most alert lines, not a proven cause.",
                   "Ranking sees only the 4 windows ending at the incident's start.",
                   "rootcause.json", "accuracy-chart")
        if caution := insights.rootcause_caution(validation):
            view.caution(caution)
    if "vms" in validation:
        counts = validation["vms"]["slowest_step_counts"]
        figure = sc.bars(list(counts), [{"name": "listed VMs", "values": list(counts.values()),
                                         "color": sc.BLUE}], horizontal=True, text=True)
        top = max(counts, key=counts.get)
        sc.style(figure, f"{counts[top]} of {validation['vms']['listed_vms']} listed VMs lose most "
                 f"time in '{top}'", x="listed VMs", height=250, big=view.big, legend=False)
        view.chart(figure, validation["vms"]["note"].capitalize() + ".",
                   "Each step compared with normal training VMs.", "rootcause.json", "slowest-step")
    if caution := insights.stack_trace_caution(d["data_quality"]):
        view.caution(caution)

    items = payload["vm_incidents"] + [i for i in payload["incidents"] if "graph" in i]
    if not items:
        view.text("No incidents to explain.")
        return
    view.heading("One incident")
    labels = [f"{i['id']}  {i['time']}  {i['title']}" + ("  LISTED" if i.get("labelled") else "")
              for i in items]
    item = items[view.select("Incident", labels, "incident")]
    if item["ranking"] and item["kind"] != "slow VM":
        ranking = item["ranking"][:6]
        figure = sc.bars([r["component"] for r in ranking], [
            {"name": n, "values": [r["parts"][key] for r in ranking], "color": c, "pattern": p}
            for n, key, c, p in (("share of errors", "error_share", sc.ORANGE, ""),
                                 ("earliness", "earliness", sc.BLUE, "/"),
                                 ("lift over usual", "lift", sc.GREY, "x"))],
            horizontal=True, mode="stack")
        sc.style(figure, f"{item['id']}: {ranking[0]['component']} scores highest", x="score",
                 height=150 + 40 * len(ranking), big=view.big, legend=True)
        view.chart(figure, ranking[0]["why"].capitalize() + ".",
                   "0.4 x error share + 0.3 x earliness + 0.3 x lift, weights set by hand.",
                   "rootcause.json", "score-parts")
    elif item["ranking"]:
        view.table(pd.DataFrame(item["ranking"])[["step", "component", "seconds", "median", "limit",
                                                  "why"]], key="steps")
    graph = item["graph"]
    figure = charts_ui.network(graph)
    sc.style(figure, f"Evidence graph for {item['id']}", height=520, big=view.big, legend=True)
    clicked = view.chart(figure, "Line style shows the relation; click a node for its log lines.",
                         "Built from events, templates and requests before the incident.",
                         "rootcause.json", f"graph-{item['id']}", selectable=True)
    nodes = {n["id"]: n for n in graph["nodes"]}
    with_evidence = [n["id"] for n in graph["nodes"] if n["evidence"]]
    if with_evidence:
        first = clicked[0] if clicked and clicked[0] in with_evidence else with_evidence[0]
        pick = view.select("Node with log lines", [nodes[i]["label"] for i in with_evidence],
                           f"node-{item['id']}-{first}", with_evidence.index(first))
        view.code("\n".join(f"{e['ref']}  {e['text']}" for e in nodes[with_evidence[pick]]["evidence"]))
    with view.expander("Edges"):
        view.table(pd.DataFrame([{"from": nodes[e["source"]]["label"], "relation": e["relation"],
                                  "to": nodes[e["target"]]["label"], "weight": e["confidence"],
                                  "lines": ", ".join(e["evidence"])} for e in graph["edges"]]),
                   key="edges")


# ---------------------------------------------------------------- 9 predictions

def _card(view: Any, item: dict, note: str) -> None:
    view.text(f"#### {item['id']}: {item['headline']}")
    view.note(f"Raised {item['time']} | horizon {item['horizon']} | {item['reliability']}")
    why = "\n".join(f"- {w['text']}" for w in item["why"]) or "- no single feature stands out"
    view.text(f"**Why**\n\n{why}")
    view.text("**What next** (suggestions)\n\n" + "\n".join(f"- {a}" for a in item["actions"]))
    view.note(note)
    view.text("**Path:** " + " → ".join(f"`{p}`" for p in item["graph_path"]))
    view.code("\n".join(f"{e['ref']}  {e['text']}" for e in item["evidence"]) or "(no lines)")
    view.text(f"**Outcome, known afterwards:** {item['outcome']}")


def predictions_section(view: Any, d: dict, datasets: list[dict]) -> None:
    payload, name = d["predictions"], d["name"]
    badge = insights.reliability(d["metrics"], d["analysis"])
    view.text(f"### {badge['badge']}")
    view.note(badge["reason"])
    if caution := insights.calibration_caution(d["analysis"]):
        view.caution(caution)
    if "vm" in d["metrics"]["evaluation"]:
        view.caution(insights.vm_caveat(d["metrics"]["evaluation"]["vm"]["positive"]))
    items = payload["predictions"] if payload else []
    if not items:
        view.text("No predictions for this dataset.")
        return
    figure = go.Figure()
    good = "slow build confirmed" if d["vm_risk"] else "followed by an alert"
    for correct, label, colour, symbol in ((True, good, sc.BLUE, "circle"),
                                           (False, "not followed (false alarm)", sc.ORANGE, "x")):
        part = [p for p in items if p["correct"] == correct]
        figure.add_trace(go.Scatter(
            x=pd.to_datetime([p["time"] for p in part]), y=[p["risk"] for p in part],
            mode="markers", name=label, hovertext=[p["id"] for p in part],
            marker={"color": colour, "symbol": symbol, "size": 11}))
    right = sum(p["correct"] for p in items)
    sc.style(figure, f"{name}: {right} of {len(items)} alarms came true", x="time alarm was raised",
             y="stated risk", height=370, big=view.big, legend=True)
    figure.update_yaxes(range=[0, 1.05])
    notice = "All alarms are from held-out data."
    if d["vm_risk"] and any(p["risk"] < 0.5 for p in items):
        notice += (" A low stated risk comes from build time alone; it does not use the missing "
                   "start event that raised the alarm.")
    view.chart(figure, notice,
               "One point per alarm; risk as shown on its card.", "predictions.json", "alarms")
    labels = [f"{p['id']}  {p['time']}  {'✓' if p['correct'] else '✗'}"
              + ("  LISTED" if p.get("labelled") else "") for p in items]
    default = next((i for i, p in enumerate(items) if p.get("labelled")), len(items) - 1)
    choice = view.select("Prediction (✓ it happened, ✗ false alarm)", labels, "pred", default)
    _card(view, items[choice], payload["actions_note"])


# ---------------------------------------------------------------- 10 trace and limits

def claims(datasets: list[dict]) -> tuple[list[str], list[str]]:
    can, cannot = [], []
    for d in datasets:
        for row in insights.capabilities(d["metrics"], d["analysis"], d["query_check"]):
            line = f"**{d['name']}, {row['capability'].lower()}** ({row['rating'].lower()}): " \
                   f"{row['reason']}."
            (can if row["rating"] in ("Strong", "Partial") else cannot).append(line)
    return can, cannot


def trace_section(view: Any, d: dict, datasets: list[dict]) -> None:
    steps = d["trace"]
    if steps and "agent" in steps[0]:
        view.graphviz(DIAGRAM)
        count = view.slider("Replay up to step", list(range(1, len(steps) + 1)), "step", len(steps))
        current = steps[count - 1]
        view.text(f"### Step {current['step']}: {current['agent']}\n\n**Did:** {current['action']}"
                  f"\n\n**Why:** {current['reason']}")
        view.table(pd.DataFrame(steps[:count])[["step", "agent", "action", "reason", "seconds"]],
                   key="trace")
    view.heading("What we can and cannot claim")
    can, cannot = claims(datasets)
    view.text("**Can claim, with the limits stated**\n\n" + "\n".join(f"- {c}" for c in can))
    view.text("**Cannot claim**\n\n" + "\n".join(f"- {c}" for c in cannot))
    limits = d["summary"]["limitations"]
    view.text("**Limits of this run**\n\n" + "\n".join(f"- {x}" for x in limits))
    gaps = insights.doc_section(d["architecture"], "7")
    with view.expander("Known gaps from the code review (docs/ARCHITECTURE.md, section 7)"):
        view.text(gaps or "The review document is not available.")
    view.note("Sources: agent_trace.json, summary.json, metrics.json, analysis.json, "
              "docs/ARCHITECTURE.md")


SECTIONS: list[tuple[str, Callable]] = [
    ("Summary", summary_section),
    ("Data and Exploration", data_section),
    ("Key Events and Metrics", events_section),
    ("Anomaly Detection", anomaly_section),
    ("Early Warning", early_section),
    ("OpenStack VM Timing", vm_section),
    ("Evaluation", evaluation_section),
    ("Root Cause", rootcause_section),
    ("Predictions and Explanations", predictions_section),
    ("Agent Trace and Limits", trace_section),
]
__all__ = ["SECTIONS", "load", "ready", "headline_tiles", "result_chart", "claims",
           "split_masks"]
