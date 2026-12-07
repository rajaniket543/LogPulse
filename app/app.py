"""LogPulse dashboard. Read-only: shows artifacts written by the agents.

    make viewer   (this repository's outputs)
    make demo     (the slim demo bundle)
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

import charts_ui as ui  # noqa: E402
import day1_viewer as day1  # noqa: E402
import viewer_data as data  # noqa: E402
from logpulse import health, query  # noqa: E402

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
    metrics = load(name, "prediction.json")
    if metrics and metrics["skill"].startswith("none"):
        chosen = metrics["models"][metrics["chosen"]]
        st.warning(f"Prediction on {name} has **no demonstrated skill**: test PR-AUC "
                   f"{chosen['test_pr_auc']:.3f} against {metrics['base_rate_test']:.3f} for chance. "
                   "Risk values are shown for transparency, not for action.")


def prediction_card(item: dict, note: str) -> None:
    st.markdown(f"#### {item['id']}: {item['headline']}")
    st.caption(f"Raised {item['time']} | horizon {item['horizon']} | {item['reliability']}")
    left, right = st.columns(2)
    left.markdown("**Why**\n" + "\n".join(f"- {w['text']}" for w in item["why"])
                  if item["why"] else "**Why**\n- no single feature stands out")
    right.markdown("**What next** (suggestions)\n" + "\n".join(f"- {a}" for a in item["actions"]))
    right.caption(note)
    st.markdown("**Path:** " + " → ".join(f"`{p}`" for p in item["graph_path"]))
    st.code("\n".join(f"{e['ref']}  {e['text']}" for e in item["evidence"]) or "(no lines)",
            language=None, wrap_lines=True)
    st.markdown(f"**Outcome, known afterwards:** {item['outcome']}")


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


def predictions_page(name: str, s: dict) -> None:
    payload = load(name, "predictions.json")
    if payload is None:
        st.info("Run the analysis first.")
        return
    skill_banner(name)
    metrics = load(name, "prediction.json")
    if metrics:
        st.markdown(f"**Target:** {metrics['target']} (1 window = {s['grid']['window']}). "
                    f"Chosen on validation: {metrics['chosen']}.")
        rows = {n: {**v["test"], "pr_auc": v["test_pr_auc"]} for n, v in metrics["models"].items()}
        rows.update(metrics["baselines"])
        st.dataframe(pd.DataFrame(rows).T[["pr_auc", "precision", "recall", "f1",
                                           "false_alarm_rate"]].astype(float).round(3),
                     width="stretch")
        lead = metrics["lead_time"]
        st.write(f"Alert runs warned: {lead['warned']} of {lead['alert_runs']} (scattered random "
                 f"alarms at the same rate would warn about {lead['expected_warned_if_random']:g}).")
    vm = load(name, "vm_risk.json")
    if vm:
        st.warning("Only 4 VMs are labelled, and the timing pattern was noticed by looking at "
                   "them: a promising signal, not an accuracy claim.")
        st.dataframe(pd.DataFrame({"predicting a build over the limit": vm["predicting_slow_build"],
                                   "against the listed VMs": vm["against_labels"]}).T,
                     width="stretch")
        st.write(f"{vm['held_out_vms']} held-out VMs; median warning "
                 f"{vm['median_lead_s']:.1f} s before the build finished.")
    items = payload["predictions"]
    st.subheader(f"{len(items)} predictions, each with why and what next")
    if items:
        labels = [f"{p['id']}  {p['time']}  {'✓' if p['correct'] else '✗'}"
                  + ("  LISTED" if p.get("labelled") else "") for p in items]
        listed = next((i for i, p in enumerate(items) if p.get("labelled")), len(items) - 1)
        choice = st.selectbox("Prediction (✓ it happened, ✗ false alarm)", range(len(items)),
                              index=listed, format_func=lambda i, n=labels: n[i], key=f"{name}-pred")
        prediction_card(items[choice], payload["actions_note"])
    risk = load_parquet(name, "risk_windows.parquet")
    if risk is not None:
        st.subheader("Risk over the held-out period")
        test = risk[risk["split"] == "test"].reset_index(drop=True)
        view = ui.downsample(test.assign(outcome=test["outcome"].astype(float),
                                         alarm=test["alarm"].astype(float)),
                             ["risk", "outcome", "alarm"])
        st.plotly_chart(ui.lines(view["start"], {
            "calibrated risk": (view["risk"], ui.BLUE, "solid"),
            "alarm": (view["alarm"] * 0.5, ui.ORANGE, "dot"),
            "alert started within horizon": (view["outcome"], ui.GREY, "dot")}), width="stretch")
    forecast_section(name, s)


def forecast_section(name: str, s: dict) -> None:
    fc = load(name, "forecast.json")
    if not fc:
        return
    st.subheader("Trend forecast and time to threshold")
    st.warning("The forecast does not work well on this data; it is shown with its error.")
    rows = {n: {"validation MAE": v["validation_mae"], "test MAE": v["test_mae"],
                "estimates": v["time_to_failure"]["estimates"],
                "right within 2 windows": v["time_to_failure"]["correct_within_tolerance"],
                "real crossings": v["time_to_failure"]["real_crossings"]}
            for n, v in fc["methods"].items()}
    st.dataframe(pd.DataFrame(rows).T.round(3), width="stretch")
    origins = [r["window"] for r in fc["rows"]]
    busiest = max(range(len(origins)), key=lambda i: fc["rows"][i]["indicator"])
    choice = st.slider("Forecast origin (test windows)", 0, len(origins) - 1, busiest,
                       key=f"{name}-origin")
    row, origin = fc["rows"][choice], origins[choice]
    starts = load_windows(name)["start"].reset_index(drop=True)
    first, last = max(0, origin - 48), min(len(starts) - 1, origin + fc["horizon"])
    x = starts.iloc[first:last + 1]
    ahead = [None] * (origin - first + 1)
    low = [max(0.0, v + d) for v, d in zip(row["forecast"], fc["interval_low"])]
    high = [v + d for v, d in zip(row["forecast"], fc["interval_high"])]
    st.plotly_chart(ui.lines(x, {
        "actual": (fc["series"][first:last + 1], ui.BLUE, "solid"),
        "forecast": (ahead + row["forecast"], ui.ORANGE, "solid"),
        "80% interval, low": (ahead + low, ui.ORANGE, "dot"),
        "80% interval, high": (ahead + high, ui.ORANGE, "dot"),
        "threshold": ([fc["threshold"]] * len(x), ui.VERMILLION, "dash")}), width="stretch")
    eta = row["eta"]
    st.write("Already above the threshold." if eta == 0 else
             "No crossing forecast within the horizon." if eta is None else
             f"Forecast crossing in {eta} window(s) of {s['grid']['window']}.")
    st.caption(f"Indicator: {fc['indicator']}. Method: {fc['chosen']}. Interval coverage on test: "
               f"{fc['interval_80_coverage']:.0%}.")


def root_cause(name: str, s: dict) -> None:
    payload = load(name, "rootcause.json")
    if payload is None:
        st.info("Run the analysis first.")
        return
    validation = payload["validation"]
    if "windows" in validation:
        v = validation["windows"]
        st.info(f"Check against alert labels, {v['with_alerts']} incidents that contain alerts: "
                f"top-ranked component correct {v['top1']}, top two {v['top2']}. Baselines: most "
                f"errors {v['most_errors_baseline']}, always {v['majority_component']} "
                f"{v['majority_baseline']}.")
    if "vms" in validation:
        v = validation["vms"]
        st.info(f"Slowest step for the {v['listed_vms']} listed VMs: "
                f"{', '.join(f'{k} ({n})' for k, n in v['slowest_step_counts'].items())}. "
                f"This is {v['note']}.")
    items = payload["vm_incidents"] + [i for i in payload["incidents"] if "graph" in i]
    if not items:
        st.info("No incidents to explain.")
        return
    labels = [f"{i['id']}  {i['time']}  {i['title']}" + ("  LISTED" if i.get("labelled") else "")
              for i in items]
    choice = st.selectbox("Incident", range(len(items)), format_func=lambda i, n=labels: n[i],
                          key=f"{name}-incident")
    item = items[choice]
    st.caption(f"Only evidence from the {payload['lookback_windows']} windows ending at the "
               "incident's start is used." if item["kind"] != "slow VM" else
               "Lifecycle steps of this VM against normal VMs.")
    if item["ranking"]:
        columns = (["step", "component", "seconds", "median", "limit", "why"]
                   if item["kind"] == "slow VM" else ["component", "score", "count", "metric", "why"])
        st.dataframe(pd.DataFrame(item["ranking"])[columns], width="stretch", hide_index=True)
    graph = item["graph"]
    event = st.plotly_chart(ui.network(graph), width="stretch", on_select="rerun",
                            selection_mode="points", key=f"{name}-graph-{item['id']}")
    nodes = {n["id"]: n for n in graph["nodes"]}
    clicked = [p.get("customdata") for p in (event or {}).get("selection", {}).get("points", [])]
    with_evidence = [n["id"] for n in graph["nodes"] if n["evidence"]]
    if not with_evidence:
        st.info("No log lines attached to this graph.")
        return
    first = clicked[0] if clicked and clicked[0] in with_evidence else with_evidence[0]
    selected = st.selectbox("Node (click one in the graph or pick here)", with_evidence,
                            index=with_evidence.index(first),
                            format_func=lambda i: nodes[i]["label"],
                            key=f"{name}-node-{item['id']}-{first}")
    st.code("\n".join(f"{e['ref']}  {e['text']}" for e in nodes[selected]["evidence"]),
            language=None, wrap_lines=True)
    with st.expander("Edges"):
        st.dataframe(pd.DataFrame([{"from": nodes[e["source"]]["label"], "relation": e["relation"],
                                    "to": nodes[e["target"]]["label"], "confidence": e["confidence"],
                                    "lines": ", ".join(e["evidence"])} for e in graph["edges"]]),
                     width="stretch", hide_index=True)


EXAMPLES = ["What's with your logs?", "Top errors", "Which service is at risk?",
            "Why was A1 flagged?", "What happens next?", "Show evidence for A1",
            "Compare datasets"]


def ask_page(name: str, s: dict) -> None:
    st.caption("Offline keyword router; every answer is built from analysis artifacts.")
    key = f"{name}-chat"
    history = st.session_state.setdefault(key, [])
    examples = [e for e in EXAMPLES]
    if s.get("lifecycle"):
        first = s["lifecycle"]["flagged"][0]["instance"][:8]
        examples = [e.replace("A1", first if "Why" in e else "S1") for e in examples]
    cols = st.columns(4)
    asked = None
    for i, example in enumerate(examples):
        if cols[i % 4].button(example, key=f"{name}-ex{i}"):
            asked = example
    asked = st.chat_input("Ask about the logs") or asked
    if asked:
        store = query.Store(data.REPORTS, data.PROCESSED)
        history.append((asked, query.ask(asked, name, store)))
    for question, answer in history[-6:]:
        st.chat_message("user").write(question)
        with st.chat_message("assistant"):
            st.markdown(answer["answer"])
            st.caption(f"{answer['dataset']} | intent: {answer['intent']} | {answer['routed_by']} "
                       f"| cites {len(answer['citations'])} line(s)")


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


def trace_page(name: str, s: dict) -> None:
    steps = load_report(name, "agent_trace.json")
    if not steps or "agent" not in steps[0]:
        st.info(f"Run `python -m logpulse analyze --dataset {name}` first.")
        return
    st.graphviz_chart(DIAGRAM, width="stretch")
    count = st.slider("Replay up to step", 1, len(steps), len(steps), key=f"{name}-step")
    current = steps[count - 1]
    st.markdown(f"### Step {current['step']}: {current['agent']}")
    st.write(f"**Did:** {current['action']}")
    st.write(f"**Why:** {current['reason']}")
    if current["tool"]:
        st.write(f"**Tool:** `{current['tool']}`")
    st.dataframe(pd.DataFrame(steps[:count])[["step", "agent", "action", "reason", "seconds"]],
                 width="stretch", hide_index=True)


VIEWS = {"Overview": overview, "Replay": replay, "Predictions": predictions_page,
         "Root Cause": root_cause, "Ask": ask_page, "Agent Trace": trace_page,
         "Day 1 Details": day1.render}


def main() -> None:
    st.set_page_config(page_title="LogPulse", layout="wide")
    names = data.datasets()
    if not names:
        st.error("No reports found. Run `python -m logpulse analyze --dataset all` first.")
        return
    wanted = st.query_params.get("dataset")
    page_wanted = st.query_params.get("page")
    name = st.sidebar.selectbox("Dataset", names,
                                index=names.index(wanted) if wanted in names else 0)
    page = st.sidebar.radio("Page", PAGES,
                            index=PAGES.index(page_wanted) if page_wanted in PAGES else 0)
    if st.sidebar.toggle("Presenter mode (large text)",
                         value=st.query_params.get("presenter") == "1"):
        st.html("<style>html{font-size:20px} .stCode code{font-size:.85rem}</style>")
    st.sidebar.caption("Read-only. Signals come from log text; CPU and memory are not measured. "
                       "Light/dark: menu (top right) → Settings.")
    st.title(f"LogPulse · {name} · {page}")
    VIEWS[page](name, load_summary(name))


if __name__ == "__main__":
    main()
