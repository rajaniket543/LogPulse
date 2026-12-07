"""LogPulse dashboard. Read-only: shows artifacts written by the agents.

    make viewer   (this repository's outputs)
    make demo     (the slim demo bundle)
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

import charts_ui as ui  # noqa: E402
import day2  # noqa: E402
import story  # noqa: E402
import day1_viewer as day1  # noqa: E402
import viewer_data as data  # noqa: E402
from story_view import StreamlitView  # noqa: E402
from logpulse import health, insights  # noqa: E402

load = st.cache_data(data.part)
load_report = st.cache_data(data.report_part)
load_parquet = st.cache_data(data.parquet)
load_windows = day1.load_windows
load_summary = day1.load_summary

PAGES = ["Overview", "Replay", "Predictions", "Root Cause", "Ask", "Agent Trace", "Day 1 Details"]


def health_now(table: pd.DataFrame, window: int) -> pd.DataFrame:
    return table[table["window"] == window].sort_values(["risk", "health"], ascending=[False, True])


def last_active(table: pd.DataFrame) -> int:
    return int(table.loc[table["events"] > 0, "window"].max())


def skill_banner(name: str) -> None:
    analysis = load_report(name, "analysis.json")
    if analysis and analysis.get("prediction"):
        row = insights.prediction(load_report(name, "metrics.json"), analysis)
        if row["rating"] == "Weak":
            st.warning(f"**Caution.** Prediction on {name}: {row['reason']}. Risk values are shown "
                       "for transparency, not for action.")


def overview(name: str, s: dict) -> None:
    table = load_parquet(name, "health.parquet")
    analysis = load_report(name, "analysis.json")
    if table is None or analysis is None:
        st.info(f"Run `python -m logpulse analyze --dataset {name}` first.")
        return
    ev = s["evaluation"]
    cols = st.columns(4)
    cols[0].metric("Lines processed", f"{s['parse']['lines_processed']:,}")
    cols[1].metric("Anomalies", f"{len(s['anomalies']):,}")
    cols[2].metric("Predictions", f"{analysis['predictions']['count']:,}")
    if "vm" in ev:
        life = ev["vm"]["methods"]["lifecycle timing"]
        cols[3].metric("Listed VMs caught (timing)", f"{life['tp']} of {ev['vm']['positive']}",
                       f"{life['fp']} false alarms", delta_color="off")
    elif ev.get("mode") == "labeled":
        cols[3].metric("Detection F1 (held-out)", f"{ev['test']['f1']:.3f}",
                       f"flag-all {ev['baselines']['flag_everything']['f1']:.3f}", delta_color="off")
    skill_banner(name)
    starts = load_windows(name)["start"]
    when = st.radio("Show service state at", ["highest-risk moment", "end of the log"],
                    horizontal=True, key=f"{name}-when")
    if when == "end of the log":
        now = last_active(table)
    else:
        busy = table[table["events"] > 0].sort_values(["risk", "errors"], ascending=False)
        now = int(busy.iloc[0]["window"])
    st.subheader(f"Service health and risk at {starts.iloc[now]}")
    st.html(ui.tiles(health_now(table, now), table["risk_kind"].iloc[0]))
    st.subheader("Risk over time")
    st.plotly_chart(ui.heatmap(table, starts.reset_index(drop=True)), width="stretch")
    with st.expander("How health and risk are calculated"):
        st.markdown(f"```\n{health.__doc__.strip()}\n```\nL = {health.LOOKBACK} windows of "
                    f"{s['grid']['window']}. In the heatmap each column shows the highest value "
                    "in its time bucket.")
    predictions = load(name, "predictions.json")
    st.subheader("Latest predictions")
    if not predictions or not predictions["predictions"]:
        st.info("No predictions for this dataset.")
        return
    for item in predictions["predictions"][-3:][::-1]:
        st.markdown(f"- **{item['time']}** {item['headline']} — _{item['outcome']}_")


def replay(name: str, s: dict) -> None:
    table = load_parquet(name, "health.parquet")
    if table is None:
        st.info("Run the analysis first.")
        return
    windows = load_windows(name).reset_index(drop=True)
    active = windows.index[windows["volume"] > 0].tolist()
    risk = load_parquet(name, "risk_windows.parquet")
    if risk is not None:  # replay held-out data only
        first = int(risk.loc[risk["split"] == "test", "window"].min())
        active = [i for i in active if i >= first]
        st.caption("Replaying the held-out test period.")
    elif s["split"]["kind"] != "all":
        active = windows.index[(windows["volume"] > 0) & (windows["fit_events"] == 0)].tolist()
        st.caption("Replaying held-out data (the abnormal log and the held-out normal slice).")
    key = f"{name}-position"
    st.session_state.setdefault(key, 0)
    cols = st.columns([1, 1, 2])
    playing = cols[0].toggle("Play", key=f"{name}-play")
    speed = cols[1].select_slider("Windows per tick", [1, 2, 5, 10, 25], value=5,
                                  key=f"{name}-speed")

    def frame() -> None:
        position = min(st.session_state[key], len(active) - 1)
        if not playing:
            position = st.slider("Time", 0, len(active) - 1, position, key=f"{name}-slider",
                                 format="step %d")
            st.session_state[key] = position
        window = active[position]
        row = windows.iloc[window]
        st.markdown(f"### {row['start']}")
        metrics = st.columns(4)
        metrics[0].metric("Events in window", f"{int(row['volume']):,}")
        metrics[1].metric("Errors", f"{int(row['errors']):,}")
        metrics[2].metric("Warnings", f"{int(row['warns']):,}")
        if risk is not None:
            r = risk.iloc[window]
            metrics[3].metric("Model risk", f"{r['risk']:.0%}", "ALARM" if r["alarm"] else "quiet",
                              delta_color="off")
        else:
            metrics[3].metric("Slow-VM share", f"{health_now(table, window)['risk'].max():.0%}")
        st.html(ui.tiles(health_now(table, window), table["risk_kind"].iloc[0]))
        recent = windows.iloc[max(0, window - 72):window + 1]
        st.plotly_chart(ui.lines(recent["start"], {"errors": (recent["errors"], ui.VERMILLION, "solid"),
                                                   "warnings": (recent["warns"], ui.ORANGE, "dot")}),
                        width="stretch")
        predictions = (load(name, "predictions.json") or {}).get("predictions", [])
        raised = [p for p in predictions if p["window"] <= window]
        if raised:
            st.markdown(f"**Latest prediction:** {raised[-1]['id']} {raised[-1]['headline']} "
                        f"(raised {raised[-1]['time']})")
        if playing:
            st.session_state[key] = (position + speed) % len(active)

    st.fragment(run_every=1.0 if playing else None)(frame)()


EXTRA = {"Overview": overview, "Replay": replay, "Day 1 Details": day1.render}
LIVE = ["Command Center", "Incident View", "Advisor"]
NAMES = [title for title, _ in story.SECTIONS]
PAGES = LIVE + NAMES + list(EXTRA)
ALIASES = {"Predictions": "Predictions and Explanations", "Agent Trace": "Agent Trace and Limits",
           "Ask": "Advisor"}


@st.cache_data(show_spinner="Loading artifacts...")
def load_story(name: str, stamp: str) -> dict:
    return story.load(name)


def stamp(name: str) -> str:
    """Changes when the data folder changes or a dataset is analysed again."""
    path = data.REPORTS / name / "analysis.json"
    return f"{path}:{path.stat().st_mtime_ns if path.is_file() else 0}"


def go_to(page: str) -> None:
    st.session_state["page"] = page


def stepper(page: str, where: str) -> None:
    index = NAMES.index(page)
    left, middle, right = st.columns([1, 4, 1])
    if index > 0:
        left.button("← Back", key=f"back-{where}", on_click=go_to, args=(NAMES[index - 1],),
                    help=NAMES[index - 1])
    middle.progress((index + 1) / len(NAMES), text=f"Step {index + 1} of {len(NAMES)}: {page}")
    if index + 1 < len(NAMES):
        right.button("Next →", key=f"next-{where}", on_click=go_to, args=(NAMES[index + 1],),
                     type="primary", help=NAMES[index + 1])


def export_button(name: str) -> None:
    if st.button("Export summary", key="export"):
        command = [sys.executable, str(HERE / "build_static.py"), "--summary", name]
        done = subprocess.run(command, capture_output=True, text=True)
        if done.returncode:
            st.error(done.stderr[-800:])
        else:
            st.session_state["exported"] = done.stdout.split()
    for written in st.session_state.get("exported", []):
        path = Path(written)
        if path.is_file():
            st.download_button(f"Download {path.name}", path.read_bytes(), file_name=path.name,
                               key=f"dl-{path.name}", on_click="ignore")


def live_page(name: str, page: str, presenter: bool) -> None:
    """Command Center, Incident View and Advisor, with their own three-step path."""
    index = LIVE.index(page)
    left, middle, right = st.columns([1, 4, 1])
    if index:
        left.button("← Back", key="live-back", on_click=go_to, args=(LIVE[index - 1],))
    middle.progress((index + 1) / len(LIVE),
                    text="Logs in → correlate → predict → recommend → ask. Step "
                         f"{index + 1} of {len(LIVE)}: {page}")
    next_page = LIVE[index + 1] if index + 1 < len(LIVE) else NAMES[0]
    right.button("Next →", key="live-next", on_click=go_to, args=(next_page,), type="primary",
                 help=next_page)
    facts = load_story(name, stamp(name))
    if not story.ready(facts):
        st.info("Run `python -m logpulse analyze --dataset all` first.")
        return
    d = day2.load(name)
    if d["services"] is None:
        st.info(f"Run `python -m logpulse analyze --dataset {name}` first.")
        return
    view = StreamlitView(f"{name}-live{index}", presenter)
    if page == "Command Center":
        day2.live_replay(name, d, f"{name}-replay")
        day2.command_center(view, name, d, facts)
    elif page == "Incident View":
        day2.incident_view(view, name, d, facts)
    else:
        day2.advisor_chat(name, view)


def story_page(name: str, page: str, names: list[str], presenter: bool) -> None:
    datasets = [load_story(n, stamp(n)) for n in names]
    if not all(story.ready(d) for d in datasets):
        st.info("Run `python -m logpulse analyze --dataset all` first.")
        return
    current = datasets[names.index(name)]
    stepper(page, "top")
    if page == "Summary":
        export_button(name)
    if page == "Evaluation":
        day2.evaluation_extra(StreamlitView(f"{name}-day2", presenter), current, datasets)
    dict(story.SECTIONS)[page](StreamlitView(f"{name}-{NAMES.index(page)}", presenter), current,
                               datasets)
    stepper(page, "bottom")


def main() -> None:
    st.set_page_config(page_title="LogPulse", layout="wide")
    names = data.datasets()
    if not names:
        st.error("No reports found. Run `python -m logpulse analyze --dataset all` first.")
        return
    wanted = st.query_params.get("dataset")
    page_wanted = st.query_params.get("page")
    page_wanted = ALIASES.get(page_wanted, page_wanted)
    st.session_state.setdefault("page", page_wanted if page_wanted in PAGES else PAGES[0])
    name = st.sidebar.selectbox("Dataset", names,
                                index=names.index(wanted) if wanted in names else 0)
    page = st.sidebar.radio("Section", PAGES, key="page", format_func=lambda p: (
        f"{NAMES.index(p) + 1}. {p}" if p in NAMES else p if p in LIVE else f"More: {p}"))
    presenter = st.sidebar.toggle("Presenter mode (large text)",
                                  value=st.query_params.get("presenter") == "1")
    if presenter:
        st.html("<style>html{font-size:20px} .stCode code{font-size:.85rem}</style>")
    st.sidebar.caption("Charts: orange = flagged or predicted, blue = ground truth, grey = normal "
                       "or baseline, shaded = held-out data.")
    st.sidebar.caption("Read-only. Signals come from log text; CPU and memory are not measured. "
                       "Light/dark: menu (top right) → Settings.")
    st.title(f"LogPulse · {name} · {page}")
    if page in EXTRA:
        EXTRA[page](name, load_summary(name))
    elif page in LIVE:
        live_page(name, page, presenter)
    else:
        story_page(name, page, names, presenter)


if __name__ == "__main__":
    main()
