"""Command Center, Incident View and Advisor, written against the same view as the story pages."""
from __future__ import annotations

from typing import Any

import networkx as nx
import pandas as pd
import plotly.graph_objects as go

import charts_ui
import story_charts as sc
import viewer_data as data
from logpulse import advisor, insights, recommend, stream

RISK_STYLE = {"High": ("#D55E00", "diamond", "▲"), "Medium": ("#E69F00", "square", "●"),
              "Low": ("#3A8FD1", "circle", "✓")}
ORDER = {"High": 0, "Medium": 1, "Low": 2}
FEEDBACK = data.ROOT / "data" / "feedback"
SPEEDS = {"1x": 1, "10x": 10, "100x": 100}


def load(name: str) -> dict[str, Any]:
    out = {key: data.part(name, f"{key}.json") for key in
           ("services", "correlations", "predictions", "recommendations", "levels", "rootcause",
            "stream_meta")}
    out["health"] = data.parquet(name, "health.parquet")
    out["timelines"] = data.parquet(name, "timelines.parquet")
    out["windows"] = pd.read_csv(data.PROCESSED / name / "windows.csv")
    return out


def level_of_component(health: int, risk: float) -> str:
    return {"high": "High", "watch": "Medium", "ok": "Low"}[charts_ui.level(health, risk)[1]]


def badge(level: str) -> str:
    return f"{RISK_STYLE[level][2]} {level}"


def service_rows(d: dict, window: int) -> pd.DataFrame:
    now = d["health"][d["health"]["window"] == window].copy()
    now["level"] = [level_of_component(int(r.health), float(r.risk)) for r in now.itertuples()]
    return now.sort_values(["level", "risk"], key=lambda s: s.map(ORDER) if s.name == "level" else -s)


def service_map(d: dict, rows: pd.DataFrame) -> go.Figure:
    """Services as nodes coloured and shaped by risk level; edges from shared ids."""
    levels = dict(zip(rows["component"], rows["level"]))
    known = [s["service"] for s in d["services"]["services"][:12]]
    graph = nx.Graph()
    graph.add_nodes_from(known)
    edges: dict[tuple[str, str], int] = {}
    for e in d["services"]["edges"]:
        if e["source"] in known and e["target"] in known:
            key = tuple(sorted((e["source"], e["target"])))
            edges[key] = edges.get(key, 0) + e["shared"]
    graph.add_edges_from(edges)
    position = nx.spring_layout(graph, seed=4, k=1.8)
    figure = go.Figure()
    top = max(edges.values(), default=1)
    for (a, b), shared in edges.items():
        figure.add_trace(go.Scatter(
            x=[position[a][0], position[b][0]], y=[position[a][1], position[b][1]], mode="lines",
            line={"color": sc.GREY, "width": 1 + 5 * (shared / top) ** 0.5}, hoverinfo="skip",
            showlegend=False))
    for level, (colour, symbol, _) in RISK_STYLE.items():
        names = [n for n in known if levels.get(n, "Low") == level]
        if names:
            figure.add_trace(go.Scatter(
                x=[position[n][0] for n in names], y=[position[n][1] for n in names],
                mode="markers+text", name=level, text=names, textposition="top center",
                customdata=names, marker={"color": colour, "symbol": symbol, "size": 28}))
    figure.update_xaxes(visible=False)
    figure.update_yaxes(visible=False)
    return figure


def evidence_for(d: dict, service: str) -> list[str]:
    """Most severe correlated lines logged by one service."""
    table = d["timelines"]
    if table is None or table.empty:
        return []
    mine = table[(table["service"] == service)].sort_values(["severity", "time"],
                                                            ascending=[False, False])
    return [f"{r.source_file}:{r.line_no}  {r.text}" for r in mine.head(4).itertuples()]


def command_center(view: Any, name: str, d: dict, story_data: dict) -> None:
    predictions = (d["predictions"] or {}).get("predictions", [])
    candidates = (d["correlations"] or {}).get("candidates", [])
    row = insights.prediction(story_data["metrics"], story_data["analysis"])
    health = d["health"]
    busy = health[health["events"] > 0].sort_values(["risk", "errors", "window"], ascending=False)
    options = ["highest-risk moment", "end of the log"]
    when = view.select("Show service state at", options, "when")
    window = int(busy.iloc[0]["window"]) if when == 0 else int(
        health.loc[health["events"] > 0, "window"].max())
    rows = service_rows(d, window)
    high = sum(p["level"] == "High" for p in predictions)
    view.metrics([
        ("Predicted risks", f"{len(predictions):,}", f"{high} High"),
        ("Incident candidates", f"{(d['correlations'] or {}).get('total_candidates', 0):,}",
         "from correlation"),
        ("Recommendations", f"{len((d['recommendations'] or {}).get('recommendations', [])):,}",
         "never executed"),
        ("Prediction confidence", row["rating"], "see Evaluation")])
    view.note(row["reason"])

    view.heading(f"Service health map at {d['windows']['start'].iloc[window]}")
    figure = service_map(d, rows)
    worst = rows.iloc[0]
    title = (f"{worst['component']} is the service to look at ({worst['level']})"
             if worst["level"] != "Low" else "No service is above Low risk at this moment")
    sc.style(figure, title, height=420, big=view.big, legend=True)
    clicked = view.chart(figure, "Colour and shape give the risk level; click a service for lines.",
                         "Links are shared ids or co-presence in logs, not a deployment map.",
                         "services.json, health.parquet", "map", selectable=True)
    names = rows["component"].tolist()
    if names:
        default = names.index(clicked[0]) if clicked and clicked[0] in names else 0
        service = names[view.select("Service evidence", names, f"service-{default}", default)]
        view.code("\n".join(evidence_for(d, service)) or "No correlated lines for this service.")
    view.table(rows[["component", "level", "health", "risk", "events", "errors"]].rename(
        columns={"component": "service"}), key="health")

    view.heading("Current incident candidates")
    if candidates:
        view.table(pd.DataFrame([{
            "incident": c["id"], "started": c["first"], "events": c["events"],
            "services": ", ".join(c["services"][:3]), "confidence": c["confidence"],
            "held-out": c["held_out"],
            "main message": (c["main_templates"][0]["template"][:70] if c["main_templates"] else "")}
            for c in candidates[:8]]), key="candidates")
    else:
        view.text("No events could be correlated into an incident for this dataset.")

    view.heading("Top recommendations")
    found = sorted((d["recommendations"] or {}).get("recommendations", []),
                   key=lambda r: (ORDER[r["risk_level"]], -recommend.ORDER[r["confidence"]]))
    seen: set[str] = set()
    for r in found:
        if r["rule"] in seen:
            continue
        seen.add(r["rule"])
        view.text(f"- **{badge(r['risk_level'])} · {r['title']}** (confidence {r['confidence']}): "
                  f"{r['steps'][0]} _Impact: {r['impact']}_")
        if len(seen) == 3:
            break
    view.note((d["recommendations"] or {}).get("note", recommend.LABEL))


def live_replay(name: str, d: dict, key: str) -> None:
    """Streamlit only: the streaming engine advancing a few windows per tick."""
    import streamlit as st

    st.subheader("Live replay of held-out data")
    meta = d["stream_meta"]
    if not meta or not (data.PROCESSED / name / "stream_slice.parquet").is_file():
        st.info("No replay slice for this dataset. Run the analysis first.")
        return
    st.caption(f"{meta['events']:,} events from {meta['start']} to {meta['end']}. The engine sees "
               "one event at a time and uses only the past. 1x = one busy window per second.")
    slot = f"{key}-engine"
    cols = st.columns([1, 1, 2, 3])
    playing = cols[0].toggle("Play", key=f"{key}-play")
    if cols[1].button("Reset", key=f"{key}-reset"):
        st.session_state.pop(slot, None)
    speed = SPEEDS[cols[2].radio("Speed", list(SPEEDS), index=1, horizontal=True,
                                 key=f"{key}-speed")]
    step = cols[3].button("Step once", key=f"{key}-step")

    def advance(state: dict, windows: int) -> None:
        engine, events = state["engine"], state["events"]
        closed, last = 0, engine.index
        while closed < windows and state["position"] < len(events):
            engine.push(events[state["position"]])
            state["position"] += 1
            if last is not None and engine.index != last:
                closed += 1
            last = engine.index

    def frame() -> None:
        if slot not in st.session_state and not (playing or step):
            st.caption("Press Play or Step once to start the replay.")
            return
        if slot not in st.session_state:
            engine, path = stream.engine_for(data.REPORTS, data.PROCESSED, name)
            st.session_state[slot] = {"engine": engine, "position": 0,
                                      "events": list(stream.events_of(path))}
        state = st.session_state[slot]
        if playing or step:
            advance(state, speed if playing else 1)
        engine = state["engine"]
        since = engine.since_first_warning()
        now = "not started" if engine.now is None else str(
            pd.Timestamp(int(engine.now), unit="s"))[5:]
        top = st.columns(4)
        top[0].metric("Replay time", now)
        top[1].metric("Risk level", badge(engine.level))
        top[2].metric("Warnings so far", f"{engine.warning_count}")
        top[3].metric("Time since first warning",
                      "no warning yet" if since is None else f"{since:,.0f} s")
        st.progress(state["position"] / max(1, len(state["events"])),
                    text=f"{state['position']:,} of {len(state['events']):,} events")
        left, right = st.columns(2)
        left.markdown("**What just happened**")
        left.code("\n".join(f"{x['time'][5:19]}  {x['type']}: {x['text'][:80]}"
                            for x in engine.feed[-8:][::-1]) or "nothing yet", language=None,
                  wrap_lines=True)
        right.markdown("**Newest recommendation cards**")
        for card in engine.cards[-2:][::-1]:
            right.info(f"**{card['title']}** ({card['time'][5:19]})\n\n{card['steps'][0]}\n\n"
                       f"Because {'; '.join(card['why_fired'])}.")
        if not engine.cards:
            right.caption("No card yet.")

    st.fragment(run_every=1.0 if playing else None)(frame)()


def timeline_chart(rows: pd.DataFrame, title: str, big: bool) -> go.Figure:
    figure = go.Figure()
    start = rows["time"].min()
    for label, mask, colour, symbol in (("error or fatal", rows["severity"] >= 3, sc.ORANGE, "x"),
                                        ("warning", rows["severity"] == 2, sc.BLUE, "diamond"),
                                        ("other", rows["severity"] < 2, sc.GREY, "circle")):
        part = rows[mask]
        if len(part):
            figure.add_trace(go.Scatter(
                x=(part["time"] - start).dt.total_seconds(), y=part["service"], mode="markers",
                name=label, hovertext=[f"{r.source_file}:{r.line_no} {r.template[:80]}"
                                       for r in part.itertuples()],
                marker={"color": colour, "symbol": symbol, "size": 11}))
    return sc.style(figure, title, x="seconds after the first event",
                    height=180 + 50 * rows["service"].nunique(), big=big, legend=True)


def incident_view(view: Any, name: str, d: dict, story_data: dict) -> None:
    predictions = (d["predictions"] or {}).get("predictions", [])
    if not predictions:
        view.text("This dataset has no predicted risks to open.")
        return
    ordered = sorted(predictions, key=lambda p: (ORDER[p["level"]], not p.get("labelled", False),
                                                 -(p["probability"] or 0), p["time"]))
    labels = [f"{p['id']}  {badge(p['level'])}  {p['time']}  {p['headline'][:60]}" for p in ordered]
    p = ordered[view.select("Incident", labels, "incident")]
    odds = "no probability" if p["probability"] is None else f"{p['probability']:.0%}"
    view.text(f"## {badge(p['level'])} risk · {p['headline']}")
    view.note(f"Raised {p['time']} | probability {odds} | horizon {p['horizon']} | "
              f"{p['reliability']}")
    if caution := insights.calibration_caution(story_data["analysis"]):
        view.caution(caution)

    view.heading("1. Why")
    view.text("\n".join(f"- {w['text']}" for w in p["why"]) or "- no single feature stands out")
    if p.get("patterns"):
        view.table(pd.DataFrame([{"risk pattern": x["label"], "value": x["value"],
                                  "training limit": x["limit"]} for x in p["patterns"]]),
                   key="patterns")
    else:
        view.note("No risk pattern was above its training limit at this moment.")

    view.heading("2. Correlated events and timeline")
    table = d["timelines"]
    related = p.get("correlated") or []
    if related and table is not None:
        candidates = {c["id"]: c for c in d["correlations"]["candidates"]}
        names = [f"{c}: {candidates[c]['events']:,} events, {', '.join(candidates[c]['services'][:3])}"
                 for c in related if c in candidates]
        chosen = related[view.select("Correlated incident", names, f"candidate-{p['id']}")]
        rows = table[table["candidate"] == chosen]
        c = candidates[chosen]
        view.chart(timeline_chart(rows, f"{chosen}: {c['events']:,} related events over "
                                        f"{c['duration_s']:,.0f} s", view.big),
                   "Hover a point for its file and line.",
                   f"Linked by {', '.join(sorted({x['type'] for x in c['strongest_links']}))}; "
                   f"confidence {c['confidence']:.2f}.", "correlations.json, timelines.parquet",
                   f"timeline-{chosen}")
        view.table(rows[["delta_s", "service", "template", "source_file", "line_no"]],
                   key="timeline-table")
    else:
        view.text("No correlated incident overlaps this risk.")

    view.heading("3. Root-cause evidence")
    rootcause = d["rootcause"] or {}
    found = next((i for i in rootcause.get("vm_incidents", [])
                  if i["instance"] == p.get("instance")), None)
    found = found or next((i for i in rootcause.get("incidents", [])
                           if "graph" in i and abs(i["window"] - p["window"]) <= 6), None)
    view.note(insights.root_cause(story_data["metrics"], story_data["analysis"])["reason"])
    if found:
        figure = charts_ui.network(found["graph"])
        sc.style(figure, f"Evidence graph for {found['id']}", height=460, big=view.big, legend=True)
        how = ("This VM's whole lifecycle, including what happened after the alarm."
               if found["kind"] == "slow VM" else "Built only from events up to the incident.")
        view.chart(figure, "Line style shows the relation between events, services and nodes.",
                   how, "rootcause.json",
                   f"graph-{found['id']}")
    else:
        view.text("Path: " + " → ".join(f"`{x}`" for x in p["graph_path"]))

    view.heading("4. What to do (suggestions, never executed)")
    cards = [r for r in (d["recommendations"] or {}).get("recommendations", [])
             if r["prediction"] == p["id"]]
    for r in cards:
        view.text(f"#### {r['title']}  ·  confidence {r['confidence']}")
        view.text("\n".join(f"- {i}. {s}" for i, s in enumerate(r["steps"], 1)))
        view.text(f"**Why it fired:** {'; '.join(r['why_fired'])}\n\n**Impact:** {r['impact']}\n\n"
                  f"**Recovery time:** {r['recovery_time']}\n\n**Verify first:** "
                  f"{' '.join(r['verify_first'])}\n\n**Do not assume:** {' '.join(r['do_not_assume'])}")
        view.note(f"Playbook {r['playbook']}, rule {r['rule']}")
        if view.interactive:
            _feedback(name, p["id"], r["rule"])
    if not cards:
        view.text("No playbook fired for this risk.")

    view.heading("5. Raw lines")
    view.code("\n".join(f"{e['ref']}  {e['text']}" for e in p["evidence"]) or "(no lines)")
    view.text(f"**Outcome, known afterwards:** {p['outcome']}")


def _feedback(name: str, prediction: str, rule: str) -> None:
    import streamlit as st

    key = f"{name}-{prediction}-{rule}"
    cols = st.columns([1, 1, 4])
    for column, label, useful in ((cols[0], "👍 Useful", True), (cols[1], "👎 Not useful", False)):
        if column.button(label, key=f"{key}-{useful}"):
            recommend.record_feedback(FEEDBACK, name, rule, prediction, useful)
            st.session_state[f"{key}-saved"] = label
    if saved := st.session_state.get(f"{key}-saved"):
        cols[2].caption(f"Saved locally: {saved}. Nothing is learned from it automatically.")


EXAMPLES = ["What is wrong with my logs?", "Why is CPU high?", "What should I do?",
            "Which service is riskiest right now?", "What happened before the failure?",
            "Show evidence for the top risk"]


def store() -> advisor.Store:
    return advisor.Store(data.REPORTS, data.PROCESSED)


def show_answer(view: Any, answer: dict) -> None:
    view.text(answer["answer"].replace("\n", "  \n"))
    view.note(f"{answer['dataset']} | intent {answer['intent']} | {answer['routed_by']} | "
              f"{len(answer['citations'])} citation(s)")
    with view.expander("Tool trace and citations"):
        view.table(pd.DataFrame(answer["trace"]), key="trace")
        view.code("\n".join(f"[{c['artifact']}] {c['ref']}  {c['text'][:140]}"
                            for c in answer["citations"]) or "no citations")


def advisor_page(view: Any, name: str, d: dict, story_data: dict) -> None:
    """Static version: each example question answered in order, keeping context."""
    context: dict = {}
    for question in EXAMPLES:
        answer = advisor.ask(question, name, store(), context)
        context = answer["context"]
        view.heading(question)
        show_answer(view, answer)


def advisor_chat(name: str, view: Any) -> None:
    import streamlit as st

    st.caption("Answers are assembled from tool results over the analysis files; nothing is "
               "executed. Follow-up questions keep the last incident in mind.")
    history = st.session_state.setdefault(f"{name}-advisor", [])
    asked = None
    cols = st.columns(3)
    for i, example in enumerate(EXAMPLES):
        if cols[i % 3].button(example, key=f"{name}-adv{i}"):
            asked = example
    asked = st.chat_input("Ask about the logs") or asked
    if asked:
        context = history[-1]["context"] if history else {}
        history.append(advisor.ask(asked, name, store(), context))
    for number, answer in enumerate(history[-4:]):
        st.chat_message("user").write(answer["question"])
        with st.chat_message("assistant"):
            view.prefix = f"{name}-advisor{number}"
            show_answer(view, answer)


def evaluation_extra(view: Any, d: dict, datasets: list[dict]) -> None:
    """Day 2 results with their baselines, shown above the Day 1 evaluation charts."""
    analysis, name = d["analysis"], d["name"]
    grouping = (analysis.get("correlation") or {}).get("evaluation")
    if grouping:
        ours, base = grouping["logpulse"], grouping["time_only_baseline"]
        figure = sc.bars(["candidates with labels", "purity", "labelled events covered"], [
            {"name": n, "color": c, "pattern": pat, "values": [
                r["precision"] or 0, r["purity"] or 0, r["labelled_coverage"] or 0]}
            for n, r, c, pat in (("LogPulse grouping", ours, sc.ORANGE, ""),
                                 ("time-only baseline", base, sc.GREY, "/"))], text=True)
        gain = (ours["purity"] or 0) - (base["purity"] or 0)
        verdict = ("much purer than" if gain > 0.2 else "barely purer than" if gain > 0
                   else "no purer than")
        sc.style(figure, f"{name}: correlated groups are {verdict} grouping by time",
                 y="share (0 to 1)", height=360, big=view.big, legend=True)
        view.chart(figure, f"{ours['candidates']:,} candidates against {base['candidates']:,}; "
                           f"median size {ours['median_size']:g} against {base['median_size']:g}.",
                   f"Labels only score it; {grouping['scope']}.", "correlations.json", "grouping")
    levels = analysis.get("levels")
    if levels:
        view.heading("Precision and recall at each risk level (held-out)")
        view.table(pd.DataFrame(levels["rows"])[["method", "level", "flagged", "correct",
                                                 "precision", "recall"]], key="levels")
        view.note(f"Base rate {levels['base_rate']:.3f}. Levels: {levels['kind']}; thresholds "
                  "chosen without test data.")
    if calibration := insights.calibration(analysis):
        view.heading("Calibration")
        view.table(pd.DataFrame([
            {"": "test PR-AUC before calibration", "value": calibration["uncalibrated"]},
            {"": "test PR-AUC after calibration", "value": calibration["calibrated"]},
            {"": "base rate (chance)", "value": calibration["chance"]},
            {"": "calibration slope (never negative)", "value": calibration["slope"]}]),
            key="calibration")
        if caution := insights.calibration_caution(analysis):
            view.caution(caution)
    view.text("**Limits of these numbers**\n\n"
              + "\n".join(f"- {x}" for x in d["summary"]["limitations"]))
