"""Read-only Day 1 viewer. Reads data/processed and reports, writes nothing.

    make viewer
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pyarrow.compute as pc
import pyarrow.parquet as pq
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
REPORTS, PROCESSED = ROOT / "reports", ROOT / "data" / "processed"
MAX_ROWS = 500


@st.cache_data
def load_json(path: str):
    return json.loads(Path(path).read_text(encoding="utf-8"))


@st.cache_data
def load_csv(path: str) -> pd.DataFrame:
    return pd.read_csv(path)


def search_events(path: str, levels, components, files, text, event_type, template_id,
                  labelled_only) -> tuple[pd.DataFrame, bool]:
    """Scan one row group at a time and stop at MAX_ROWS, so large logs stay responsive."""
    source = pq.ParquetFile(path)
    found, total = [], 0
    for group in range(source.num_row_groups):
        table = source.read_row_group(group)
        mask = None
        conditions = []
        if levels:
            conditions.append(pc.is_in(table["level"], value_set=pa_array(levels)))
        if components:
            conditions.append(pc.is_in(table["component"], value_set=pa_array(components)))
        if files:
            conditions.append(pc.is_in(table["source_file"], value_set=pa_array(files)))
        if text:
            conditions.append(pc.match_substring(table["message"], text, ignore_case=True))
        if event_type:
            conditions.append(pc.match_substring(table["event_types"], event_type))
        if template_id:
            conditions.append(pc.equal(table["template_id"], int(template_id)))
        if labelled_only:
            conditions.append(pc.equal(table["label"], 1))
        for condition in conditions:
            mask = condition if mask is None else pc.and_kleene(mask, condition)
        if mask is not None:
            table = table.filter(pc.fill_null(mask, False))
        if table.num_rows:
            found.append(table.slice(0, MAX_ROWS - total).to_pandas())
            total += len(found[-1])
        if total >= MAX_ROWS:
            return pd.concat(found, ignore_index=True), True
    return (pd.concat(found, ignore_index=True) if found else pd.DataFrame()), False


def pa_array(values):
    import pyarrow as pa
    return pa.array(list(values), type=pa.string())


def evidence_panel(item: dict) -> None:
    ev = item.get("evidence")
    if not ev:
        st.info("Evidence is stored for the 200 strongest items only.")
        return
    st.write(f"**Window:** {ev['window']['start']} to {ev['window']['end']}")
    st.write(f"**Components:** {', '.join(ev['components']) or 'not available'}")
    st.dataframe(pd.DataFrame(ev["metrics"]).T, width="stretch")
    st.dataframe(pd.DataFrame(ev["top_templates"]), width="stretch", hide_index=True)
    st.code("\n".join(f"[{ln['id']}] {ln['source_file']}:{ln['line_no']}  {ln['text']}"
                      for ln in ev["lines"]) or "(no lines)", language=None)


def main() -> None:
    st.set_page_config(page_title="LogPulse Day 1", layout="wide")
    st.title("LogPulse: Day 1 log analysis")
    names = sorted(p.parent.name for p in REPORTS.glob("*/summary.json")
                   if not p.parent.name.startswith(("_", "synthetic")))
    if not names:
        st.error("No reports found. Run `make day1` first.")
        return
    name = st.sidebar.selectbox("Dataset", names)
    s = load_json(str(REPORTS / name / "summary.json"))
    folder = PROCESSED / name
    parse = s["parse"]
    st.sidebar.caption("Read-only. All signals are derived from logs; CPU and memory are "
                       "keyword proxies.")

    tabs = st.tabs(["Ingest and Explore", "Structured Logs", "Key Events and Metrics",
                    "Early Anomalies", "Findings and Day 2 Inputs", "Checkpoint", "Agent Trace"])

    with tabs[0]:
        cols = st.columns(4)
        cols[0].metric("Lines processed", f"{parse['lines_processed']:,}")
        cols[1].metric("Lines total", f"{parse['lines_total']:,}")
        cols[2].metric("Parse rate", f"{parse['parse_rate']:.3%}")
        cols[3].metric("Templates", f"{s['templates']['templates']:,}")
        st.write(f"**Time range:** {s['time_range'][0]} to {s['time_range'][1]}")
        files = pd.DataFrame(s["profile"]["files"])[["file", "bytes", "lines", "format"]]
        ranges = parse["file_ranges"]
        files["first event"] = [ranges.get(f, ["-", "-"])[0] for f in files["file"]]
        files["last event"] = [ranges.get(f, ["-", "-"])[1] for f in files["file"]]
        st.dataframe(files, width="stretch", hide_index=True)
        left, right = st.columns(2)
        left.subheader("Levels")
        left.bar_chart(pd.Series(s["levels"], name="events"))
        right.subheader("Busiest components")
        right.bar_chart(pd.Series(s["components"], name="events").head(10), horizontal=True)

    with tabs[1]:
        events = folder / "events.parquet"
        if not events.is_file():
            st.warning("events.parquet not found; run the pipeline.")
        else:
            cols = st.columns(3)
            levels = cols[0].multiselect("Level", ["DEBUG", "INFO", "WARN", "ERROR", "FATAL",
                                                   "UNKNOWN"])
            components = cols[1].multiselect("Component", list(s["components"]))
            sources = cols[2].multiselect("Source file", list(parse["file_ranges"]))
            cols = st.columns(4)
            text = cols[0].text_input("Message contains")
            event_type = cols[1].selectbox("Event type", [""] + list(s["templates"]["event_types"]))
            template_id = cols[2].number_input("Template id (0 = any)", min_value=0, step=1)
            labelled = cols[3].checkbox("Labelled anomalous only")
            frame, truncated = search_events(str(events), levels, components, sources, text,
                                             event_type, template_id, labelled)
            st.caption(f"Showing {len(frame):,} rows"
                       + (f" (first {MAX_ROWS} matches)" if truncated else ""))
            st.dataframe(frame, width="stretch", hide_index=True)

    with tabs[2]:
        st.subheader("Event types")
        st.dataframe(pd.Series(s["templates"]["event_types"], name="events"))
        st.subheader("Failure-keyword templates")
        st.dataframe(pd.DataFrame(s["key_templates"]), width="stretch", hide_index=True)
        windows = load_csv(str(folder / "windows.csv"))
        windows = windows.set_index(pd.to_datetime(windows["start"]))
        st.subheader(f"Per window ({s['grid']['window']})")
        for title, columns in (("Events", ["volume"]), ("Errors and warnings", ["errors", "warns"]),
                               ("New templates", ["new_templates"]),
                               ("Latency (ms)", ["latency_p50", "latency_p95"])):
            if windows[columns].notna().any().any() and windows[columns].to_numpy().any():
                st.write(f"**{title}**")
                st.line_chart(windows[columns])

    with tabs[3]:
        anomalies = s["anomalies"]
        st.write(f"**{len(anomalies):,} anomaly episodes**, {s['transient_spikes']:,} transient "
                 f"spikes, {len(s['warnings'])} rising-trend warnings.")
        windows = load_csv(str(folder / "windows.csv"))
        timeline = pd.DataFrame({"time": pd.to_datetime(windows["start"]),
                                 "errors": windows["errors"], "in anomaly": 0})
        for a in anomalies:
            timeline.loc[a["start"]:a["end"], "in anomaly"] = windows["errors"].max() or 1
        st.line_chart(timeline.set_index("time"))
        for title, items in (("Anomalies", [a for a in anomalies if a.get("evidence")]),
                             ("Early warnings (trend)", s["warnings"]),
                             ("Strongest transient spikes", s["spike_examples"])):
            st.subheader(title)
            if not items:
                st.info("None.")
                continue
            labels = []
            for i, item in enumerate(items):
                ev = item.get("evidence", {}).get("window", {})
                what = (item.get("category") or "rising " + ", ".join(item.get("metrics", {})))
                labels.append(f"{i + 1}. {ev.get('start', '?')}  {what}")
            choice = st.selectbox(f"Select from {title.lower()}", range(len(items)),
                                  format_func=lambda i, names=labels: names[i], key=title)
            evidence_panel(items[choice])

    with tabs[4]:
        st.write(s["narrative"])
        st.subheader("Held-out validation")
        ev = s["evaluation"]
        if ev.get("mode") == "labeled":
            rows = {"LogPulse": ev["test"], **ev["baselines"]}
            st.dataframe(pd.DataFrame(rows).T[["precision", "recall", "f1", "false_alarm_rate"]])
            st.write("Split:", ev["split"])
            st.write("Trend-based early warning:", ev["early_warning"])
            if ev.get("instances"):
                st.dataframe(pd.DataFrame(ev["instances"]), hide_index=True)
        else:
            st.json(ev)
        st.subheader("Limitations")
        st.markdown("\n".join(f"- {item}" for item in s["limitations"]))
        st.subheader("Day 2 inputs")
        for path in s["day2_inputs"]:
            st.code(path, language=None)

    with tabs[5]:
        summary = REPORTS / "day1_summary.md"
        text = summary.read_text(encoding="utf-8") if summary.is_file() else ""
        start = text.find("## Checkpoint")
        st.markdown(text[start:] if start >= 0 else "Run the pipeline to create the checkpoint.")

    with tabs[6]:
        st.dataframe(pd.DataFrame(s["trace"]), width="stretch", hide_index=True)


main()
