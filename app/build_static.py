"""`make viewer-static`: one self-contained reports/day1_viewer.html (no server, no network)."""
from __future__ import annotations

import base64
import html
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import viewer_data as data  # noqa: E402

ROWS_PER_GROUP = 100
STYLE = """body{font:14px/1.45 system-ui,sans-serif;margin:0 auto;max-width:1100px;padding:12px;
color:#191919;background:#fff}nav button{margin:0 4px 4px 0;padding:6px 10px;cursor:pointer;
border:1px solid #c2c2c2;background:#f9f9f9}nav button.on{background:#257de0;color:#fff}
section{display:none}section.on{display:block}table{border-collapse:collapse;display:block;
overflow:auto;max-height:480px}td,th{border:1px solid #e7e7e7;padding:3px 7px;text-align:left;
vertical-align:top;font-size:12px}pre{background:#f9f9f9;padding:8px;overflow:auto;font-size:12px}
img{max-width:100%}details{margin:6px 0}.warn{border-left:4px solid #fbb315;padding:4px 10px}
input{padding:6px;width:320px}"""
SCRIPT = """function show(g,i){document.querySelectorAll('[data-g="'+g+'"]').forEach(function(e){
e.classList.toggle('on',e.dataset.i==i)})}
function find(input){var q=input.value.toLowerCase();
input.parentNode.querySelectorAll('tbody tr').forEach(function(r){
r.style.display=r.textContent.toLowerCase().indexOf(q)<0?'none':''})}"""


def esc(text: object) -> str:
    return html.escape(str(text), quote=True)


def table(frame: pd.DataFrame, index: bool = False) -> str:
    return frame.to_html(index=index, border=0, na_rep="n/a", escape=True,
                         float_format=lambda v: f"{v:,.3f}")


def image(name: str, chart: str) -> str:
    path = data.REPORTS / name / "charts" / chart
    if not path.is_file():
        return ""
    return f'<img alt="{esc(chart)}" src="data:image/png;base64,{base64.b64encode(path.read_bytes()).decode()}">'


def evidence(item: dict) -> str:
    ev = item.get("evidence")
    if not ev:
        return ""
    title = item.get("category") or "rising " + ", ".join(item.get("metrics", {}))
    lines = "\n".join(f"{ln['source_file']}:{ln['line_no']}  {ln['text']}" for ln in ev["lines"])
    return (f"<details><summary>{esc(ev['window']['start'])}: {esc(title)}</summary>"
            f"{table(pd.DataFrame(ev['metrics']).T, True)}<pre>{esc(lines)}</pre></details>")


def log_sample(name: str) -> str:
    """The structured table is a sample here: first rows, errors and labelled rows."""
    events = str(data.PROCESSED / name / "events.parquet")
    parts = []
    for filters in ({}, {"levels": ["ERROR", "FATAL"]}, {"labelled": True}):
        counts = data.match_counts(events, filters)
        parts.append(data.page_rows(events, filters, counts, 1, ROWS_PER_GROUP))
    frame = pd.concat(parts, ignore_index=True).drop_duplicates(["source_file", "line_no"])
    columns = ["source_file", "line_no", "ts", "level", "component", "template_id", "label",
               "event_types", "message"]
    return (f"<p>Sample of {len(frame)} rows (first, error and labelled lines). Use "
            "<code>make viewer</code> for the full table.</p><div>"
            '<input placeholder="Filter these rows" oninput="find(this)">'
            f"{table(frame[columns])}</div>")


def dataset_page(name: str) -> dict[str, str]:
    s = data.summary(name)
    parse, ev = s["parse"], s["evaluation"]
    facts = pd.DataFrame([[f"{parse['lines_processed']:,}", f"{parse['lines_total']:,}",
                           f"{parse['parse_rate']:.3%}", f"{s['templates']['templates']:,}",
                           f"{s['time_range'][0]} to {s['time_range'][1]}"]],
                         columns=["lines processed", "lines total", "parse rate", "templates",
                                  "time range"])
    shown = [a for a in s["anomalies"] if a.get("evidence")][:10]
    pages = {
        "Ingest and Explore": table(facts) + image(name, "levels.png") + image(name, "events.png"),
        "Structured Logs": log_sample(name),
        "Key Events and Metrics":
            table(pd.Series(s["templates"]["event_types"], name="events").to_frame(), True)
            + table(pd.DataFrame(s["key_templates"])) + image(name, "templates.png")
            + image(name, "new_templates.png") + image(name, "latency.png"),
        "Early Anomalies":
            f"<p>{len(s['anomalies']):,} anomaly episodes, {s['transient_spikes']:,} transient "
            f"spikes, {len(s['warnings'])} trend warnings.</p>" + image(name, "error_rate.png")
            + "<h3>Strongest anomalies</h3>" + ("".join(map(evidence, shown)) or "<p>None.</p>")
            + "<h3>Transient spikes</h3>" + "".join(map(evidence, s["spike_examples"]))
            + "<h3>Trend warnings</h3>" + ("".join(map(evidence, s["warnings"])) or "<p>None.</p>"),
    }
    if s.get("lifecycle"):
        life = s["lifecycle"]
        vms = "".join(
            f"<details><summary>{esc(i['instance'])} "
            f"({'LISTED' if i['labelled'] else 'not listed'}): {esc(i['exceeded'])}</summary><pre>"
            + esc("\n".join(f"{i['source_file']}:{e['line_no']}  +{e['after_s']:6.2f} s  "
                            f"{e['message']}" for e in i["timeline"])) + "</pre></details>"
            for i in life["flagged"])
        pages["Per-VM Results"] = (
            f'<p class="warn">{esc(life["caveat"])}</p>'
            + (table(data.vm_metrics(ev["vm"]), True) if ev.get("vm") else "")
            + table(pd.DataFrame(life["limits"]).T, True) + vms)
    findings = f"<p>{esc(s['narrative'])}</p>"
    if ev.get("vm"):
        findings += "<h3>VM level (primary)</h3>" + table(data.vm_metrics(ev["vm"]), True)
    if ev.get("mode") == "labeled":
        findings += "<h3>Held-out windows</h3>" + table(data.held_out_table(ev), True)
        if len(data.k_table(ev)):
            findings += "<h3>k compared</h3>" + table(data.k_table(ev))
    examples = data.candidate_lines(name)
    if examples:
        findings += ('<h3>Candidate early signals</h3><p class="warn">Candidates, not proven '
                     "prediction; prediction and validation are Day 2.</p><ul>"
                     + "".join(f"<li>{esc(x[2:].replace('**', '').replace('`', ''))}</li>"
                               for x in examples) + "</ul>")
    findings += "<h3>Limitations</h3><ul>" + "".join(
        f"<li>{esc(x)}</li>" for x in s["limitations"]) + "</ul>"
    pages["Findings and Day 2 Inputs"] = findings + f"<pre>{esc(chr(10).join(s['day2_inputs']))}</pre>"
    pages["Checkpoint"] = f"<pre style='white-space:pre-wrap'>{esc(data.checkpoint_markdown())}</pre>"
    pages["Agent Trace"] = table(pd.DataFrame(s["trace"]))
    return pages


def tabs(group: str, titles: list[str], bodies: list[str]) -> str:
    nav = "".join(f'<button data-g="{group}" data-i="{i}" class="{"on" if not i else ""}" '
                  f'onclick="show(\'{group}\',{i})">{esc(t)}</button>' for i, t in enumerate(titles))
    panes = "".join(f'<section data-g="{group}" data-i="{i}" class="{"on" if not i else ""}">{b}'
                    "</section>" for i, b in enumerate(bodies))
    return f"<nav>{nav}</nav>{panes}"


def build() -> Path:
    names = data.datasets()
    if not names:
        raise SystemExit("No reports found. Run `make day1` first.")
    bodies = []
    for name in names:
        pages = dataset_page(name)
        bodies.append(tabs(f"t-{name}", list(pages), list(pages.values())))
    out = data.REPORTS / "day1_viewer.html"
    out.write_text(
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        f"<title>LogPulse Day 1</title><style>{STYLE}</style></head><body>"
        f"<h1>LogPulse: Day 1 log analysis</h1>{tabs('dataset', names, bodies)}"
        f"<script>{SCRIPT}</script></body></html>", encoding="utf-8")
    return out


if __name__ == "__main__":
    path = build()
    print(f"wrote {path} ({path.stat().st_size / 1e6:.1f} MB)")
