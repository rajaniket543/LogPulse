"""Read-only Day 1 viewer. Reads data/processed and reports, writes nothing.

    make viewer          this app
    make viewer-static   self-contained HTML fallback
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
import viewer_data as data  # noqa: E402

PAGE_SIZE = 100
CANDIDATE_NOTE = "Candidates, not proven prediction; prediction and validation are Day 2."

load_summary = st.cache_data(data.summary)
load_windows = st.cache_data(data.windows)
load_vms = st.cache_data(data.vm_table)
count_matches = st.cache_data(data.match_counts, show_spinner="Searching...")
load_page = st.cache_data(data.page_rows, show_spinner="Loading page...")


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


def ingest_tab(s: dict) -> None:
    parse = s["parse"]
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


def logs_tab(name: str, s: dict) -> None:
    events, sample = data.events_file(name)
    if not events.is_file():
        st.warning("No event table found; run the pipeline.")
        return
    if sample:
        st.info("Demo bundle: this table is a sample of the events (the first rows, error rows "
                "and labelled rows).")
    cols = st.columns(3)
    filters = {
        "levels": cols[0].multiselect("Level", ["INFO", "WARN", "ERROR", "FATAL", "DEBUG",
                                                "UNKNOWN"], key=f"{name}-levels"),
        "components": cols[1].multiselect("Component", list(s["components"]),
                                          key=f"{name}-components"),
        "files": cols[2].multiselect("Source file", list(s["parse"]["file_ranges"]),
                                     key=f"{name}-files"),
    }
    cols = st.columns(4)
    filters["text"] = cols[0].text_input("Message contains", key=f"{name}-text")
    filters["event_type"] = cols[1].selectbox(
        "Event type", [""] + list(s["templates"]["event_types"]), key=f"{name}-type")
    filters["template_id"] = cols[2].number_input("Template id (0 = any)", min_value=0, step=1,
                                                  key=f"{name}-template")
    filters["labelled"] = cols[3].checkbox("Labelled anomalous only", key=f"{name}-labelled")
    counts = count_matches(str(events), filters)
    total = sum(counts)
    pages = max(1, -(-total // PAGE_SIZE))
    page = st.number_input(f"Page (of {pages:,})", min_value=1, max_value=pages, value=1,
                           key=f"{name}-page-{hash(str(filters))}")
    frame = load_page(str(events), filters, counts, int(page), PAGE_SIZE)
    st.caption(f"{total:,} matching rows; showing {len(frame):,} on page {int(page):,}")
    st.dataframe(frame, width="stretch", hide_index=True)


def metrics_tab(name: str, s: dict) -> None:
    left, right = st.columns([1, 2])
    left.subheader("Event types")
    left.dataframe(pd.Series(s["templates"]["event_types"], name="events"))
    right.subheader("Failure-keyword templates")
    right.dataframe(pd.DataFrame(s["key_templates"]), width="stretch", hide_index=True)
    frame = load_windows(name)
    st.subheader(f"Per window ({s['grid']['window']})")
    charts = (("Events", ["volume"]), ("Errors and warnings", ["errors", "warns"]),
              ("New templates", ["new_templates"]), ("Latency (ms)", ["latency_p50",
                                                                     "latency_p95"]))
    for title, columns in charts:
        values = frame[columns]
        if values.notna().any().any() and values.fillna(0).to_numpy().any():
            st.write(f"**{title}**")
            st.line_chart(values)
        else:
            st.caption(f"{title}: no values in this dataset.")


def anomalies_tab(name: str, s: dict) -> None:
    anomalies = s["anomalies"]
    cols = st.columns(3)
    cols[0].metric("Anomaly episodes", f"{len(anomalies):,}")
    cols[1].metric("Transient spikes", f"{s['transient_spikes']:,}")
    cols[2].metric("Trend warnings", f"{len(s['warnings']):,}")
    frame = load_windows(name)
    timeline = pd.DataFrame({"errors": frame["errors"], "in anomaly": 0})
    height = max(float(frame["errors"].max()), 1.0)
    column = timeline.columns.get_loc("in anomaly")
    for a in anomalies:
        timeline.iloc[a["start"]:a["end"] + 1, column] = height
    st.write("**Timeline**: errors per window; the second series marks anomaly windows.")
    st.line_chart(timeline)
    for title, items in (("Anomalies", [a for a in anomalies if a.get("evidence")]),
                         ("Strongest transient spikes", s["spike_examples"]),
                         ("Trend warnings", s["warnings"])):
        st.subheader(title)
        if not items:
            st.info(f"None in this run ({title.lower()}).")
            continue
        labels = []
        for i, item in enumerate(items):
            start = item.get("evidence", {}).get("window", {}).get("start", "?")
            what = item.get("category") or "rising " + ", ".join(item.get("metrics", {}))
            labels.append(f"{i + 1}. {start}  {what}")
        choice = st.selectbox(f"Select from {title.lower()}", range(len(items)),
                              format_func=lambda i, names=labels: names[i],
                              key=f"{name}-{title}")
        evidence_panel(items[choice])


def vm_tab(name: str, s: dict) -> None:
    life, vm = s["lifecycle"], s["evaluation"].get("vm")
    st.warning(life["caveat"])
    if vm:
        st.subheader("VM-level results (primary OpenStack result)")
        st.write(f"{vm['vms']} held-out VMs, {vm['positive']} listed in anomaly_labels.txt.")
        st.dataframe(data.vm_metrics(vm), width="stretch")
    st.subheader(f"Lifecycle limits (p{life['percentile']:g} of normal fit VMs, seconds)")
    st.dataframe(pd.DataFrame(life["limits"]).T, width="stretch")
    st.subheader("Evidence per flagged VM")
    items = life["flagged"]
    labels = [f"{i['instance']}  ({'LISTED' if i['labelled'] else 'not listed'})" for i in items]
    choice = st.selectbox("Flagged held-out VM", range(len(items)),
                          format_func=lambda i: labels[i], key=f"{name}-vm")
    item = items[choice]
    st.dataframe(pd.DataFrame(
        {phase: {"observed s": v[0], "limit s": v[1]} for phase, v in item["exceeded"].items()}).T)
    st.code("\n".join(f"{item['source_file']}:{e['line_no']}  +{e['after_s']:6.2f} s  "
                      f"{e['message']}" for e in item["timeline"]), language=None)
    table = load_vms(name)
    if table is not None:
        st.subheader("All VMs")
        only = st.radio("Show", ["flagged or listed", "all held-out"], horizontal=True,
                        key=f"{name}-vmshow")
        held = table[~table["fit"]]
        if only == "flagged or listed":
            held = held[held["flagged"] | held["window_flagged"] | held["labelled"]]
        st.dataframe(held.drop(columns=["exceeded", "fit"]), width="stretch", hide_index=True)


def findings_tab(name: str, s: dict) -> None:
    st.write(s["narrative"])
    ev = s["evaluation"]
    if ev.get("vm"):
        st.subheader("VM level (primary)")
        st.dataframe(data.vm_metrics(ev["vm"]), width="stretch")
        st.caption(s["lifecycle"]["caveat"])
    if ev.get("mode") == "labeled":
        st.subheader("Held-out windows")
        st.dataframe(data.held_out_table(ev), width="stretch")
        st.caption(ev["split"])
        k = data.k_table(ev)
        if len(k):
            st.subheader("Spike-versus-anomaly rule: k compared")
            st.dataframe(k, width="stretch", hide_index=True)
        early = ev["early_warning"]
        st.subheader("Trend warnings (separate from detection)")
        st.write(f"{early['trend_warnings_in_test']} in the test part; "
                 f"{early['runs_with_prior_warning']} of {early['positive_runs']} positive runs "
                 f"warned in the {early['horizon']} before.")
    else:
        st.json(ev)
    examples = data.candidate_lines(name)
    if examples:
        st.subheader("Candidate early signals")
        st.warning(CANDIDATE_NOTE)
        st.markdown("\n".join(examples))
    st.subheader("Limitations")
    st.markdown("\n".join(f"- {item}" for item in s["limitations"]))
    st.subheader("Day 2 inputs")
    st.code("\n".join(s["day2_inputs"]), language=None)


def render(name: str, s: dict) -> None:
    """The Day 1 tabs for one dataset."""
    titles = ["Ingest and Explore", "Structured Logs", "Key Events and Metrics",
              "Early Anomalies"]
    if s.get("lifecycle"):
        titles.append("Per-VM Results")
    titles += ["Findings and Day 2 Inputs", "Checkpoint", "Agent Trace"]
    tabs = dict(zip(titles, st.tabs(titles)))
    with tabs["Ingest and Explore"]:
        ingest_tab(s)
    with tabs["Structured Logs"]:
        logs_tab(name, s)
    with tabs["Key Events and Metrics"]:
        metrics_tab(name, s)
    with tabs["Early Anomalies"]:
        anomalies_tab(name, s)
    if "Per-VM Results" in tabs:
        with tabs["Per-VM Results"]:
            vm_tab(name, s)
    with tabs["Findings and Day 2 Inputs"]:
        findings_tab(name, s)
    with tabs["Checkpoint"]:
        st.markdown(data.checkpoint_markdown())
    with tabs["Agent Trace"]:
        st.dataframe(pd.DataFrame(s["trace"]), width="stretch", hide_index=True)


def main() -> None:
    st.set_page_config(page_title="LogPulse Day 1", layout="wide")
    st.title("LogPulse: Day 1 log analysis")
    names = data.datasets()
    if not names:
        st.error("No reports found. Run `make day1` first.")
        return
    name = st.sidebar.selectbox("Dataset", names)
    st.sidebar.caption("Read-only. All signals are derived from logs; CPU and memory are "
                       "keyword proxies.")
    render(name, load_summary(name))


if __name__ == "__main__":
    main()
