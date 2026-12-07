"""Natural-language questions. Every answer is built from artifacts and cites file:line.

Without an API key a keyword router picks the tool. With one, the LLM may only pick the tool
and its argument (tool calling); the answer text is still produced by the tool.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Callable, Optional

from .artifacts import load_json
from .insights import forecast_verdict

REF_RE = re.compile(r"[\w.\-]+\.log:\d+")


class Store:
    def __init__(self, reports_dir: str | Path, processed_dir: str | Path) -> None:
        self.reports, self.processed = Path(reports_dir), Path(processed_dir)

    def datasets(self) -> list[str]:
        return sorted(p.parent.name for p in self.reports.glob("*/summary.json")
                      if not p.parent.name.startswith(("_", "synthetic")))

    def summary(self, name: str) -> dict[str, Any]:
        return load_json(self.reports / name / "summary.json", {})

    def part(self, name: str, file: str, default: Any = None) -> Any:
        return load_json(self.processed / name / file, default)

    def predictions(self, name: str) -> list[dict[str, Any]]:
        return self.part(name, "predictions.json", {}).get("predictions", [])


def _lines(evidence: list[dict[str, Any]], limit: int = 3) -> tuple[list[str], list[str]]:
    rows, refs = [], []
    for e in evidence[:limit]:
        where = e.get("ref") or f"{e['source_file']}:{e['line_no']}"
        refs.append(where)
        rows.append(f"- `{where}` {e.get('text', '')[:170]}")
    return rows, refs


def _result(text: list[str], citations: list[str]) -> dict[str, Any]:
    return {"answer": "\n".join(text), "citations": list(dict.fromkeys(citations))}


def _episodes(s: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    prefix, items = ("A", s["anomalies"]) if s["anomalies"] else ("S", s["spike_examples"])
    return [(f"{prefix}{i}", e) for i, e in enumerate(items, 1) if e.get("evidence")]


def overview(store: Store, name: str, arg: str = "") -> dict[str, Any]:
    s = store.summary(name)
    parse, ev = s["parse"], s["evaluation"]
    text = [f"**{name}**: {parse['lines_processed']:,} of {parse['lines_total']:,} lines parsed "
            f"({parse['parse_rate']:.2%}), {s['templates']['templates']:,} message templates.",
            f"{len(s['anomalies']):,} anomalies and {s['transient_spikes']:,} transient spikes."]
    refs: list[str] = []
    if "vm" in ev:
        life = ev["vm"]["methods"]["lifecycle timing"]
        text.append(f"VM timing catches {life['tp']} of {ev['vm']['positive']} listed VMs with "
                    f"{life['fp']} false positives; counting messages catches "
                    f"{ev['vm']['methods']['window detector']['tp']}.")
    elif ev.get("mode") == "labeled":
        text.append(f"Held-out detection: precision {ev['test']['precision']:.2f}, recall "
                    f"{ev['test']['recall']:.2f}.")
    episodes = _episodes(s)
    flagged = (s.get("lifecycle") or {}).get("flagged", [])
    if episodes:
        ident, worst = episodes[0]
        rows, refs = _lines(worst["evidence"]["lines"])
        text += [f"Strongest ({ident}, {worst['category']}) at "
                 f"{worst['evidence']['window']['start']}:", *rows]
    if flagged:
        item = flagged[0]
        where = f"{item['source_file']}:{item['timeline'][0]['line_no']}"
        refs.append(where)
        text.append(f"Slowest-VM example: {item['instance'][:8]} from `{where}`.")
    return _result(text, refs)


def top_errors(store: Store, name: str, arg: str = "") -> dict[str, Any]:
    s = store.summary(name)
    text = [f"**Most frequent failure messages in {name}:**"]
    refs: list[str] = []
    examples = {}
    for _, e in _episodes(s):
        for line in e["evidence"]["lines"]:
            examples.setdefault(line["id"], line)
    text += [f"- {t['count']:,}x  `{t['template'][:110]}`" for t in s["key_templates"][:5]]
    rows, refs = _lines(list(examples.values()))
    if rows:
        text += ["Example lines from the strongest incidents:", *rows]
    return _result(text, refs)


def service_risk(store: Store, name: str, arg: str = "") -> dict[str, Any]:
    import pandas as pd

    table = pd.read_parquet(store.processed / name / "health.parquet")
    active = table[table["events"] > 0]
    recent = active[active["window"] >= active["window"].max() - 24]
    worst = (recent.groupby("component").agg(risk=("risk", "max"), health=("health", "min"),
                                             errors=("errors", "max"))
             .sort_values(["risk", "errors"], ascending=False).head(3))
    text = [f"**At risk in {name}** (last 24 windows of the log; risk is a "
            f"{table['risk_kind'].iloc[0]}):"]
    text += [f"- {c}: peak risk {r.risk:.0%}, lowest health {int(r.health)}/100"
             for c, r in worst.iterrows()]
    predictions = store.predictions(name)
    refs: list[str] = []
    if predictions:
        last = predictions[-1]
        rows, refs = _lines(last["evidence"])
        text += [f"Latest prediction ({last['id']}, {last['time']}): {last['headline']}.", *rows]
    return _result(text, refs)


def why(store: Store, name: str, arg: str = "") -> dict[str, Any]:
    key = arg.strip().lower()
    for p in store.predictions(name):
        if key and (key == p["id"].lower() or (len(key) >= 6 and p.get("instance", "").startswith(key))):
            rows, refs = _lines(p["evidence"])
            return _result([f"**{p['id']}: {p['headline']}**", *[f"- {w['text']}" for w in p["why"]],
                            f"Path: {' -> '.join(p['graph_path'])}", *rows,
                            f"Outcome known afterwards: {p['outcome']}."], refs)
    rootcause = store.part(name, "rootcause.json", {})
    ranking = {i["id"].lower(): i for i in rootcause.get("incidents", [])}
    for item in rootcause.get("vm_incidents", []):
        if key and (item["instance"].startswith(key) or item["id"].lower() == key):
            top = item["ranking"][0]
            refs = [f"{item['source_file']}:{top['from_line']}",
                    f"{item['source_file']}:{top['to_line']}"]
            return _result([f"**VM {item['instance'][:8]}** was flagged as over a lifecycle limit.",
                            f"- {top['why']} ({top['component']})",
                            f"- lines `{refs[0]}` to `{refs[1]}`"], refs)
    episodes = dict((i.lower(), (i, e)) for i, e in _episodes(store.summary(name)))
    if key not in episodes:
        key = next(iter(episodes), "")
    if not key:
        return _result([f"Nothing in {name} is flagged."], [])
    ident, e = episodes[key]
    rows, refs = _lines(e["evidence"]["lines"])
    text = [f"**{ident}** ({e['category']}, {e['severity']}) at {e['evidence']['window']['start']}",
            f"Driven by {e['driver']}; signals: {', '.join(e['groups'])}."]
    top = ranking.get(key, {}).get("ranking", [])
    if top:
        text.append(f"Likely origin: {top[0]['component']} ({top[0]['why']}).")
    return _result(text + rows, refs)


def evidence(store: Store, name: str, arg: str = "") -> dict[str, Any]:
    episodes = dict((i.lower(), (i, e)) for i, e in _episodes(store.summary(name)))
    key = arg.strip().lower()
    if key not in episodes:
        for p in store.predictions(name):
            if p["id"].lower() == key:
                rows, refs = _lines(p["evidence"], 6)
                return _result([f"**Evidence for {p['id']}**", *rows], refs)
        return why(store, name, arg)
    ident, e = episodes[key]
    rows, refs = _lines(e["evidence"]["lines"], 6)
    return _result([f"**Evidence for {ident}** ({e['evidence']['window']['start']})", *rows], refs)


def what_next(store: Store, name: str, arg: str = "") -> dict[str, Any]:
    predictions = store.predictions(name)
    if not predictions:
        return _result([f"No predictions are available for {name}."], [])
    p = predictions[-1]
    rows, refs = _lines(p["evidence"])
    note = store.part(name, "predictions.json", {}).get("actions_note", "")
    return _result([f"**Latest prediction in {name}** ({p['time']}): {p['headline']}.",
                    "Suggested next steps:", *[f"- {a}" for a in p["actions"]], f"_{note}_",
                    "Based on:", *rows], refs)


def root_cause(store: Store, name: str, arg: str = "") -> dict[str, Any]:
    return why(store, name, arg)


def forecast(store: Store, name: str, arg: str = "") -> dict[str, Any]:
    data = store.part(name, "forecast.json")
    if not data:
        return _result([f"No time-to-failure forecast for {name}."], [])
    method = data["methods"][data["chosen"]]
    # carrying the last value forward can never predict a crossing, so judge a trend method
    trend = min((m for m in data["methods"] if "baseline" not in m),
                key=lambda m: data["methods"][m]["validation_mae"])
    ttf = data["methods"][trend]["time_to_failure"]
    base = data["methods"]["last value (baseline)"]
    predictions = store.predictions(name)
    rows, refs = _lines(predictions[-1]["evidence"]) if predictions else ([], [])
    return _result([f"**Forecast for {name}** ({data['indicator']}, {data['chosen']}):",
                    f"- test error (MAE) {method['test_mae']:.3f}; carrying the last value forward "
                    f"gives {base['test_mae']:.3f}",
                    f"- time-to-threshold ({trend}) right within {ttf['tolerance_windows']} "
                    f"windows: {ttf['correct_within_tolerance']} of {ttf['estimates']}, against "
                    f"{ttf['real_crossings']} real crossings",
                    forecast_verdict(data), *rows], refs)


def compare(store: Store, name: str, arg: str = "") -> dict[str, Any]:
    text, refs = ["**Datasets compared:**"], []
    for other in store.datasets():
        s = store.summary(other)
        ev = s["evaluation"]
        score = (f"held-out F1 {ev['test']['f1']:.2f}" if ev.get("mode") == "labeled" else "unlabelled")
        text.append(f"- {other}: {s['parse']['lines_processed']:,} lines, "
                    f"{s['templates']['templates']:,} templates, {len(s['anomalies']):,} anomalies, "
                    f"{score}")
        episodes = _episodes(s)
        if episodes:
            rows, found = _lines(episodes[0][1]["evidence"]["lines"], 1)
            text += ["  " + r for r in rows]
            refs += found
    return _result(text, refs)


TOOLS: dict[str, Callable[..., dict[str, Any]]] = {
    "overview": overview, "top_errors": top_errors, "service_risk": service_risk, "why": why,
    "what_next": what_next, "evidence": evidence, "compare": compare, "forecast": forecast,
    "root_cause": root_cause,
}
# first match wins
INTENTS = [
    ("compare", r"compare|versus|\bvs\b|difference between"),
    ("evidence", r"evidence|show (me )?(the )?(log )?lines|prove"),
    ("forecast", r"forecast|time to failure|how long (until|before)|when will"),
    ("what_next", r"what happens next|what next|what should|recommend|prevent|\bnext\b"),
    ("service_risk", r"at risk|which (service|component)|health|risky|risk"),
    ("root_cause", r"root cause|originat|caused"),
    ("why", r"\bwhy\b|flagged|explain"),
    ("top_errors", r"top error|errors|failures|most common"),
    ("overview", r"what'?s (up |wrong )?with|overview|summary|status|your logs|happening"),
]
ARG_RE = re.compile(r"\b([ASPV]\d+)\b|\b([0-9a-f]{8}(?:-[0-9a-f-]+)?)\b", re.IGNORECASE)


def route_keywords(question: str) -> tuple[str, str]:
    arg = ARG_RE.search(question)
    value = (arg.group(1) or arg.group(2)) if arg else ""
    for intent, pattern in INTENTS:
        if re.search(pattern, question, re.IGNORECASE):
            return intent, value
    return "overview", value


def route_llm(question: str) -> Optional[tuple[str, str]]:
    """Let the model choose a tool. None when there is no key or the call fails."""
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key and not os.environ.get("OPENAI_API_KEY"):
        return None
    from .llm import _complete

    try:
        reply = _complete(
            f"Pick one tool for the question. Tools: {', '.join(TOOLS)}. Reply with JSON "
            '{"tool": "...", "arg": "anomaly/prediction id or VM id prefix, else empty"}.\n'
            f"Question: {question}")
        data = json.loads(re.search(r"\{.*\}", reply, re.DOTALL).group(0))
        return (data["tool"], str(data.get("arg", ""))) if data["tool"] in TOOLS else None
    except Exception:  # network, key or format problem: fall back to keywords
        return None


def ask(question: str, dataset: str, store: Store, use_llm: bool = False) -> dict[str, Any]:
    named = next((d for d in store.datasets() if d.lower() in question.lower()), None)
    dataset = named or dataset
    chosen = route_llm(question) if use_llm else None
    intent, arg = chosen or route_keywords(question)
    result = TOOLS[intent](store, dataset, arg)
    return {**result, "intent": intent, "dataset": dataset,
            "routed_by": "LLM tool choice" if chosen else "keyword router (offline)"}
