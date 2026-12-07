# How LogPulse is built

Written from a read-only review of the code on branch `full-demo` (commit `8e513b8`) and the
artifacts on disk; sections 1, 6 and 7 were updated for the story dashboard on branch
`story-dashboard`. Line numbers are `file:line` at the reviewed commit. "Review check" marks a number
computed during this review that is not stored in any report. Tests were not re-run for this review.

**Read this before presenting.** The BGL failure-prediction scores are reversed by the calibration
step (section 7.1). The "PR-AUC 0.357 against 0.396 for chance" shown on the dashboard and slides
does not describe the trained model's ranking.

Contents: [1 Structure](#1-structure) · [2 Data flow](#2-architecture-and-data-flow) ·
[3 Techniques](#3-models-and-techniques) · [4 Agents](#4-agents) · [5 Evaluation](#5-evaluation) ·
[6 Dashboard](#6-dashboard-and-demo) · [7 Gaps](#7-honest-gaps)

## 1. Structure

```
LogPulse/
├── Makefile                 all entry points (section 2.2); exports PYTHONPATH=src
├── Dockerfile, docker-compose.yml, .dockerignore   dashboard-only image (never built)
├── requirements.txt         full development set, unpinned minimums
├── requirements-demo.txt    pinned dashboard runtime, used by the Dockerfile
├── .streamlit/config.toml   light and dark theme, no usage statistics
├── src/logpulse/
│   ├── cli.py               commands: list, datasets verify, day1, demo, analyze
│   ├── config.py            Config dataclass and DATASET_DEFAULTS (not all thresholds, see 7.3)
│   ├── agent.py             Day 1 pipeline: 12 stages, PipelineState
│   ├── state.py             AnalysisState and per-agent result dataclasses, trace writer
│   ├── agents/              supervisor, ingestion (+detection), rootcause, prediction, explain, query
│   ├── formats/             16 log parsers, a generic fallback and the registry
│   ├── discover.py, datasets.py, labels.py     find files, verify them, load labels
│   ├── parse.py, io.py, events.py              streaming parse, schema, cleaning, event types
│   ├── templates.py, latency.py, split.py      template mining, endpoint p95, fit/test split
│   ├── metrics.py, anomaly.py, evidence.py     windows, detectors, cited lines
│   ├── evaluate_labeled.py, evaluate.py        labelled scoring; synthetic injection
│   ├── lifecycle.py, vm_scoring.py, vmrisk.py  OpenStack VM timing, scoring, in-progress alarm
│   ├── aggregate.py, evidence_graph.py         per window and component totals; root cause
│   ├── predict.py, forecast.py, health.py      risk models, trend forecast, health tiles
│   ├── recommend.py, query.py, llm.py          "what next" rules, questions, optional LLM
│   ├── insights.py, reflag.py, exports.py      verdicts from numbers; re-thresholding; chart data
│   └── report.py, charts.py, mdhtml.py, artifacts.py, synthetic.py   output and test data
├── app/
│   ├── app.py               Streamlit dashboard: 10 story sections, stepper, 4 extra pages
│   ├── story.py             the ten sections, written once for dashboard and static page
│   ├── story_view.py, story_charts.py   the two renderers; chart style and colours
│   ├── day1_viewer.py       the "Day 1 Details" tabs
│   ├── charts_ui.py         tiles, heatmap, line charts, graph drawing (networkx layout)
│   ├── viewer_data.py       read-only loading; LOGPULSE_BUNDLE switches the data root
│   └── build_static.py      self-contained HTML backup
├── scripts/                 make_bundle, make_deck, screenshots, check_links
├── tests/                   11 test modules, synthetic fixtures, one real-line fixture
├── docs/                    this file, results, demo script, presentation, checklists, screenshots
├── reports/<Dataset>/       tracked: report.md, metrics.json, analysis.json, agent_trace.*, charts
├── data/raw/                your logs (ignored by git)
└── data/processed/<Dataset>/   generated artifacts (ignored by git)
```

Git branches: `full-demo` (current, same as `origin/full-demo`), `day1` (local only), `main`
(`origin/main` is `368e1a5`, the merge of pull request #1 from `full-demo`).

Last 15 commits, newest first:

```
8e513b8 Refresh run results, agent traces and analysis summaries
f52ed43 Document architecture and final checklist
c2fb3ad Add deck generator, presentation, demo script and results
8e21dce Keep the Day 1 pipeline trace separate from the agent trace
b98e830 Add demo bundle, Docker files, screenshots script and make targets
3c862ee Add dashboard with health, replay, predictions, evidence graph, chat and trace
63aeea3 Add six-agent LangGraph with supervisor, query router and analyze command
5904b55 Add evidence graph, prediction, forecasting, VM risk and recommendations
5ac1b00 Refresh Day 1 results, candidate signals and track chart images
0857989 Update Day 1 docs and add viewer checklist
c1d5b0f Paginate the viewer, add per-VM view, static fallback and link checker
7f32026 Keep the spike rule, hold out active normal data and report VM and k results
29fc645 Add OpenStack VM lifecycle timing and VM-level scoring
6ced787 Add curated Day 1 results for OpenStack and BGL
d856f21 Document formats, design, checklist and checkpoint
```

## 2. Architecture and data flow

```mermaid
flowchart TD
  raw[("data/raw/&lt;Dataset&gt;")] -->|discover, profile, plan| parse[parse.run_parse]
  parse --> ep[("events_parsed.parquet")]
  ep -->|split.make_split, templates.run_templates| ev[("events.parquet + templates.csv")]
  ev -->|metrics.compute_windows| win[("windows.csv")]
  win -->|anomaly.detect, evidence.attach| sum[("summary.json, metrics.json,<br/>anomalies.json, report.md")]
  ev -->|lifecycle.analyse| vm[("vm_lifecycle.csv/json")]
  ev -->|aggregate.aggregate| agg[("agg_*.parquet")]
  agg -->|evidence_graph| rc[("rootcause.json")]
  agg -->|health.health_table| hl[("health.parquet")]
  win -->|predict.train, forecast.run| pr[("prediction.json, risk_windows.parquet,<br/>forecast.json")]
  ev -->|vmrisk.run| vr[("vm_risk.json")]
  pr --> ex[("predictions.json")]
  vr --> ex
  rc --> ui[app/app.py]
  hl --> ui
  ex --> ui
  sum --> ui
  ui -.->|scripts/make_bundle.py copies artifacts| bundle[("demo/bundle")]
```

### 2.1 Steps

Stages 1 to 12 are `NODES` in `agent.py:497`. Paths below are under `data/processed/<D>/` or
`reports/<D>/`.

| # | module and function | input | output |
|---|---|---|---|
| 1 | `agent.node_discover` → `discover.discover` | `data/raw/<D>/` | file list, cache key (inputs, config, schema, code hash) |
| 2 | `agent.node_profile` → `discover.profile` | first 2,000 lines, tail, line count | format and score per file |
| 3 | `agent.node_plan` (`agent.py:139`) | profile | parser, window size, detector list |
| 4 | `agent.node_parse` → `parse.run_parse` | raw files | `events_parsed.parquet`, `parse_meta.json` |
| 5 | `agent.node_selfcheck` (`agent.py:201`) | timestamp rate | keeps, or retries with other parsers |
| 6 | `agent.node_split` → `split.make_split` | file time ranges | which events may be learned from |
| 7 | `agent.node_templates` → `templates.run_templates` | parsed events | `events.parquet`, `templates.csv`, `templates_meta.json` |
| 8 | `agent.node_metrics` → `metrics.compute_windows` | events | `windows.csv`, `component_windows.csv` |
| 9 | `agent.node_anomalies` → `anomaly.detect`, `early_warnings`, `evidence.attach` | windows | episodes, warnings, cited lines |
| 10 | `agent.node_evaluate` → `evaluate_labeled` or `evaluate` | labels | held-out scores |
| 11 | `agent.node_lifecycle` → `lifecycle.analyse`, `vm_scoring.score` | OpenStack events | `vm_lifecycle.csv`, `.json` |
| 12 | `agent.node_summarize` | all of the above | `anomalies.json`, `early_warnings.json`, `report.md`/`.html`, `summary.json`, `metrics.json`, `pipeline_trace.*`, charts |
| 13 | `RootCauseAgent.work` | events, windows | `agg_{components,nodes,templates}.parquet`, `rootcause.json` |
| 14 | `PredictionAgent.work` | aggregates, windows or VMs | `health.parquet`; BGL: `prediction.json`, `risk_windows.parquet`, `forecast.json`; OpenStack: `vm_risk.json` |
| 15 | `ExplanationAgent.work` | model or VM alarms | `predictions.json` |
| 16 | `supervisor.write_analysis` | the files above | `reports/<D>/analysis.json`, `agent_trace.{json,md}` |

### 2.2 Commands

| command | what runs |
|---|---|
| `make setup` | creates `.venv`, installs `requirements.txt` and the package |
| `make verify` | `datasets.verify` → `data/manifest.json` |
| `make day1` | `cli.cmd_day1` → `agent.run_dataset` (stages 1–12), then `report.write_day1`. **Default cap 1,000,000 lines** (`config.py:17`); use `ARGS="--max-lines 0"` for all of BGL |
| `make analyze` | `cli.cmd_analyze` → `supervisor.run_analysis` (stages 1–16, no line cap, may reuse Day 1 outputs, see 4.4) |
| `make demo-synthetic` | Day 1 on generated data (`cli.cmd_demo`) |
| `make viewer` / `make demo` | `streamlit run app/app.py`, from the repository or from `demo/bundle` |
| `make demo-bundle`, `viewer-static`, `deck`, `screenshots`, `check-links`, `fixtures`, `test`, `docker-demo` | the matching script, pytest, or `docker compose up --build` |

### 2.3 Event schema, version 2

`io.EVENT_COLUMNS` (`io.py:24`), types from `io._arrow_schema`, `SCHEMA_VERSION = 2`.

| column | type | meaning |
|---|---|---|
| `dataset` | string | dataset name |
| `source_file` | string | path relative to the dataset folder |
| `line_no` | int64 | 1-based line in that file |
| `ts` | timestamp (µs) | event time; line order as a pseudo-time if the file has none |
| `ts_source` | string | `parsed`, `inferred` or `line_order` |
| `level` | string | DEBUG, INFO, WARN, ERROR, FATAL, UNKNOWN |
| `component` | string | module or facility |
| `host_or_node` | string | host, where the format has one |
| `pid` | int64 | process id |
| `entity_id` | string | VM, node, block, container or request id |
| `message` | string | text, at most 4,000 characters |
| `template_id` | int32 | message template |
| `label` | int8 | 1 anomalous, 0 normal, null unknown. Evaluation only |
| `raw_label` | string | original label or BGL alert category |
| `latency_ms` | float64 | response time where present |
| `error_code` | string | HTTP status ≥ 400, BGL `type.component`, errno or exit code |
| `resource` | string | instance, path, block or node |
| `event_types` | string | comma-joined tags (3.2) |

### 2.4 Format detection

`formats/registry.py`: `score_formats` takes up to 2,000 non-blank, non-indented lines and scores
each of the 16 formats by the share its regex and builder parse. `detect` picks the best; a parser
registered for the dataset's name wins if within 0.02 of the best and at least 0.5. Below 0.5 it
returns `generic` (`formats/generic.py`), which searches for an ISO, syslog or epoch timestamp and
a level word. `agent.node_selfcheck` retries with the next best parser and `generic` when fewer
than 90% of lines get a timestamp.

| status | parsers |
|---|---|
| `verified=True` | `openstack`, `bgl` |
| `verified=False` | `thunderbird`, `zookeeper`, `hadoop`, `windows`, `hdfs`, `spark`, `android`, `healthapp`, `apache`, `proxifier`, `linux`, `mac`, `openssh`, `hpc`, `generic` |

Verification evidence: `tests/test_real_formats.py::test_whole_sample_matches_loghub_reference`
(skips if `data/sample/loghub_2k/` is absent; it is present on this machine). The other parsers have
been tested only on lines written by `synthetic.py`.

### 2.5 Large files

- `io.iter_lines` streams line by line; lines are cut at 8,000 characters (`io.MAX_LINE_CHARS`),
  messages at 4,000 (`parse.MAX_MESSAGE`). `io.count_lines` reads 1 MB blocks.
- Events are written in chunks of 50,000 rows (`config.py:22`) through `io.EventWriter`, to a
  temporary file that is renamed on success. Later stages read with `iter_events`;
  `aggregate.aggregate` uses 200,000-row chunks.
- `max_lines` takes a contiguous head per file (`parse.line_quotas`); `--time-slice` takes times or
  line percentages; `--sample-every` thins. `analyze` sets `max_lines=0`
  (`agents/ingestion.py:62`).
- `large_file_gb = 3.0` only sets a `large_file` flag in `parse_meta.json`; nothing reads it.
- Templates train on the first 300,000 fit events; the masked-message cache holds 200,000 entries.

Measured, from `reports/<D>/metrics.json` → `runtime` (Day 1 stages only):

| dataset | input | seconds | peak memory |
|---|---|---|---|
| BGL | 743,185,031 bytes (709 MiB), 4,747,963 lines | 175.4 (parse alone 87.8) | 1,112 MB |
| OpenStack | 3 files, 207,820 lines | 17.3 | 687 MB |

README states about 3 minutes and 1.3 GB for `make analyze` on BGL from raw. No artifact records
that figure.

## 3. Models and techniques

### 3.1 Template mining

`templates.run_templates` (`templates.py:90`). `make_miner` (`templates.py:86`) uses **drain3** if
importable, else `MaskingMiner`. **The real runs used drain3** (0.9.11): `templates_meta.json` and
`reports/<D>/metrics.json` → `templates.engine = "drain3"`; 375 templates (BGL), 56 (OpenStack).
The agent trace does not record the engine.

- Before drain3, `templates.mask` replaces block ids, UUIDs, IPs, hex, paths and numbers with `<*>`
  (first 600 characters).
- `drain_sim_th = 0.5`, `drain_max_clusters = 20,000` (`templates.py:65-69`).
- Training uses fit events (300,000 for BGL, 161,971 for OpenStack). In the second pass,
  `DrainMiner.apply` calls `learn` for any message that matches nothing, **including held-out
  messages**, so the template set is not strictly fit-only.

### 3.2 Cleaning and event tagging

- `events.clean_line`: strips ANSI and control characters, collapses inner whitespace, drops blank
  and banner lines. Real runs: BGL 12 lines changed, OpenStack 128; none dropped.
- `events.classify`, patterns at `events.py:19-36`:

| type | rule |
|---|---|
| error | level ERROR or FATAL, or HTTP 5xx |
| warning | level WARN |
| restart | restart, reboot, shut(ting) down, starting up, startup |
| timeout | timeout, time-out, timed out |
| retry | retry, retries, retrying, reattempt |
| connection_failure | connection/socket/link near refused, reset, lost, fail…; broken pipe; no route to host |
| slow_request | latency above the p95 of the same endpoint (so about 1 in 20 requests by construction) |
| resource_pressure | out of memory, disk full, no space left…; or memory/CPU/swap/disk **plus** exhaustion wording |

- Key-event templates: `templates.KEY_EVENT_PATTERN` (fail, exception, timeout, timed out, refused,
  denied, abort, kill, restart, unavailable, retry, panic, fatal, lost, corrupt).

### 3.3 Window size

`agent.node_plan`: `DATASET_DEFAULTS` (`config.py:71`) gives OpenStack 60 s and BGL 3,600 s when the
span holds at least 100 such windows. Otherwise `metrics.choose_window` picks a round size giving
300–3,000 windows, closest to min(1000, max(300, events/20)). Without timestamps, windows are line
counts. Real runs: 5,155 windows (BGL), 3,864 (OpenStack).

### 3.4 Fit and test split

`split.make_split`. OpenStack (file names contain normal/abnormal): fit on the normal files except
the last 20% of the latest one's events; test on the abnormal log plus that slice. Labelled data
otherwise (BGL): first 60% of the timeline fits, the rest tests. Unlabelled: everything.

### 3.5 Anomaly detection (`anomaly.py`)

| piece | implementation | values |
|---|---|---|
| Baseline | `anomaly.baseline`: median and 1.4826·MAD on non-empty fit windows | scale floors: counts max(1, √median); rates 0.02; latency max(0.1, 0.1·median) |
| Robust z-score | `detect`, numpy | z > `z_threshold` (default 3.5) and support ≥ `min_events` (default 3) |
| EWMA chart | `_ewma_flags`, causal, flagged values clipped | α = 0.1, k = 4 (`config.py:41-42`) |
| IsolationForest | `_iforest_flags`, scikit-learn, 100 trees, seed 7, 12 features | threshold = 98th percentile of fit scores. **It exists and runs but never flags a window**; it only adds 0.15 to confidence |
| New templates | metric `new_templates` (`metrics.compute_windows`); first 5% of fit windows ignored | same z/EWMA test |
| Endpoint latency | `latency.LatencyBaseline`: p95 per method and normalised URL, ≥ 20 samples | window metric = p95 of latency ÷ endpoint p95 |

Fifteen metrics (`anomaly.METRICS`) fall into six **signal groups**: errors, volume, novelty,
latency, restarts, resource.

**Spike or anomaly** (`build_episodes`, `anomaly.py:170`): consecutive flagged windows form an
episode; it is an anomaly if it lasts ≥ `consecutive_k` (3) windows **or** reaches ≥ 2 signal groups
(`min_signals`) in a window. Otherwise `transient_spike`.

**Severity and confidence** (`grade`, `anomaly.py:189`), heuristics, not probabilities:

- confidence = 0.35 + 0.15·(groups − 1) + 0.15 if IsolationForest agrees + 0.2·min(1, length/k),
  capped at 0.95 (0.4 for spikes).
- critical: z ≥ 15, or FATAL present and length ≥ k. high: z ≥ 8 or length ≥ 2k.
  medium: z ≥ 5 or length ≥ k. else low.

**How thresholds were chosen** (`evaluate_labeled.tune`, grid at `evaluate_labeled.py:14-18`): z in
{0.5, 1.5, 2.5, 3.5, 5, 8}, min events {1, 3}, k {2, 3}, maximising F1 on **fit windows only**.

| dataset | z | k | min events | how |
|---|---|---|---|---|
| BGL | 2.5 | 3 | 1 | tuned, fit F1 0.585 |
| OpenStack | 3.5 | 3 | 3 | defaults: no positive labels in fit data |

EWMA, IsolationForest, severity and floor values were set by hand and never tuned. k = 1 was
excluded from tuning on purpose (`evaluate_labeled.py:15`).

### 3.6 OpenStack lifecycle detector

`lifecycle.analyse`: per VM, durations of build, running, delete and total from four log markers.
Limit = 99th percentile (`config.py:33`) of normal fit VMs. A VM is flagged if any phase exceeds its
limit. Limits: build 22.28 s, running 8.40 s, delete 1.73 s, total 31.64 s.

### 3.7 Early warnings

`anomaly.early_warnings`: for 9 metrics, over the last 12 windows (`trend_len`): rise between first
and last thirds ≥ 2 robust scales (`trend_min_rise`), at least 10 active windows, then a one-sided,
tie-corrected **Mann-Kendall** test (`mann_kendall`, normal approximation) at p < 0.01. No
multiple-testing correction. Windows inside a detected anomaly are skipped. Nearby triggers merge.
Lead = next detected anomaly start − raised − 1, within `warning_horizon` (BGL 12, OpenStack 10).
Scoring against labels is `evaluate_labeled.early_stats`.

### 3.8 BGL failure prediction (`predict.py`)

- **Target** (`target`): an alert run *starts* in windows t+1 … t+6 (`HORIZON`). An alert window has
  at least one labelled line.
- **43 features** (`features`), from windows ≤ t: log counts of volume, errors, fatals, warns,
  key_events, restarts, timeouts, retries, connection_failures, resource_pressure, new_templates,
  unique_templates; error and warn rate; 3, 6 and 24-window sums of five counts; 12-window slopes of
  errors and key events; bursts in last 24; windows since a burst; error and event counts for the
  5 busiest training components.
- **Models**: `LogisticRegression(C=0.1)` after `StandardScaler`, and
  `HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=150,
  min_samples_leaf=40, random_state=7)` (`predict.py:189-195`). Baseline: threshold on errors in the
  last 6 windows.
- **Split** (`splits`): train 60%, validation 20%, test 20% of windows by time, dropping the last 6
  windows of each part. Empty windows are included (408 of 1,025 test windows are empty, review
  check).
- **Calibration** (`RiskModel.calibrate`, `predict.py:143`): logistic regression on the model's
  logit, fit on validation. **The slope is not constrained to be positive** (7.1).
- **Operating point** (`best_threshold`): best validation F1 among thresholds that alarm on at most
  30% of validation windows (`ALARM_BUDGET`).
- **Model choice**: highest validation PR-AUC (`predict.py:216`): gradient boosting.
- **Explanations** (`contributions`): occlusion, replacing one feature with its training median.
- **Component risk** (`component_risk`): one pooled logistic model over the 8 busiest components,
  calibrated the same way. It feeds the health tiles.
- Baselines reported: flag everything, random at the same alarm rate, error threshold, and for the
  component model, component identity only.

### 3.9 Forecasting (`forecast.py`)

Series: log(1 + errors in the last 6 windows). Methods: last value (baseline), straight line over
12 points, damped Holt (α 0.5, β 0.2, damping 0.9, last 72 points). Horizon 12. Method chosen by
validation MAE, scored by rolling-origin backtest on the last 20%. Threshold = 90th percentile of
the training series. **Time to threshold** = first forecast step at or above it, from origins
currently below; correct if within 2 windows of the real crossing. The 80% band is the 10th–90th
percentile of validation residuals per step.

### 3.10 Root cause (`evidence_graph.py`)

**Ranking** (`rank`, `evidence_graph.py:37`) uses the 4 windows ending at the incident's first
window:

score = 0.4·share of errors + 0.3·earliness of first error + 0.3·min(1, log1p(lift)/log 50)

lift = count ÷ (usual fit-window rate × windows + 1). Falls back to event counts if there are no
errors. The weights are hand-set; nothing is learned.

**Incident graph** (`incident_graph`), top 4 components:

| nodes | edges (weight) |
|---|---|
| incident, component, template ("event"), hardware node ("entity") | component → incident `co-occurs` (score); template → component `same-entity` (share of events); node → component `same-entity` (errors ÷ count); component → component `precedes` (1/(1 + gap/3600)) |

**VM graph** (`vm_graph`): VM, lifecycle events, request ids, services; `same-entity`,
`same-request` and `precedes` (all 1.0), service → event `co-occurs` (share of excess time).
`rank_vm` orders lifecycle steps by seconds over the normal median. Steps map to services by a fixed
table (`STEPS`); neutron is marked "inferred". Graphs are plain dicts; networkx only lays them out
for drawing (`charts_ui.network`).

### 3.11 OpenStack in-progress alarm (`vmrisk.py`)

From normal fit VMs: p99 build time (22.28 s), p99 time to "VM Started" (15.22 s), and the share of
builds still running after t seconds. Alarm when "VM Started" is missing at 15.22 s, or when
P(over limit | still running) reaches 0.5, which happens at 22.04 s. The second rule fires only
just before the limit, so the useful warning comes from the first.

### 3.12 Health and risk (`health.py`)

Over the last 6 windows, per component:

- error_share = errors ÷ events
- pressure = min(1, mean errors per window ÷ (p99 errors in the first 60% of windows + 1))
- health = round(100 × (1 − (error_share + pressure)/2))
- risk: BGL, the component model; otherwise `heuristic_risk` = 1 − health/100, and for nova-compute
  at least the share of recent VMs that alarmed.

Tile levels (`charts_ui.level`): high if health < 60 or risk ≥ 0.6; watch if < 85 or ≥ 0.3.

### 3.13 Recommendations

`recommend.RULES` (`recommend.py:8`): 15 regular expressions, each with one fixed sentence, matched
against component names, template text and step names (`actions`, first rule per signal, at most 3).
VM predictions always pass `[step, "nova-compute", "neutron vif"]` (`agents/explain.py:182`).

### 3.14 Questions and the optional LLM

- Intents (`query.INTENTS`, `query.py:229`): compare, evidence, forecast, what_next, service_risk,
  root_cause (same handler as why), why, top_errors, overview. First regex match wins; default
  overview. A dataset named in the question overrides the selected one.
- `query.route_llm`: only with `use_llm` and a key. The model is asked to **reply with JSON**
  naming a tool; this is not the API's tool-calling feature. The name must be in `TOOLS`; errors
  fall back to keywords. The answer text still comes from the tool. The dashboard never enables it
  (`app.py:328`); only `analyze --ask --llm` does.
- `recommend.polish` rewords up to 5 prediction summaries; `grounded` rejects any new number or
  `.log:line`. It does not check non-numeric claims.
- `llm.narrative` (Day 1 report) discards text with missing or unknown evidence ids.
- Default models (`llm._complete`): `claude-sonnet-5-5`, else `gpt-4o-mini`. No run used a key.

## 4. Agents

```mermaid
flowchart TD
  start((entry)) --> S{supervisor<br/>route}
  S -->|no ingestion| I[ingestion_agent]
  S -->|no detection| D[detection_agent]
  S -->|no rootcause| R[rootcause_agent]
  S -->|no prediction| P[prediction_agent]
  S -->|no explanation| E[explanation_agent]
  S -->|question and no query| Q[query_agent]
  S -->|nothing missing| END((END))
  I --> S
  D --> S
  R --> S
  P --> S
  E --> S
  Q --> S
```

`agents/supervisor.py`: `route` returns the first entry of `PLAN` whose state field is empty, so
the order is always the same. `build_graph` wires it with LangGraph conditional edges (recursion
limit 40). Without LangGraph a `while` loop runs the same routing. **No agent uses an LLM to decide
anything.**

**LangGraph was used in the real runs.** Evidence: langgraph 1.2.25 is installed; step 1 of
`reports/<D>/agent_trace.json` reads "orchestrated with LangGraph"; `analysis.json` has
`"engine": "LangGraph"`. The Day 1 pipeline has its own, linear LangGraph (`agent._run_langgraph`).

| agent (file) | calls | result field |
|---|---|---|
| Log Ingestion and Parsing (`ingestion.py`) | Day 1 `node_discover`, `profile`, `plan`, `parse`, `selfcheck`, `split`, `templates` | `ingestion` |
| Anomaly Detection (`ingestion.py`) | Day 1 `node_metrics`, `anomalies`, `evaluate`, `lifecycle`, `summarize`; `report.write_day1` | `detection` |
| Correlation and Root Cause (`rootcause.py`) | `aggregate.aggregate`, `evidence_graph.*`, `lifecycle.read_vms`, `evidence.fetch_raw_lines` | `rootcause` |
| Failure Prediction (`prediction.py`) | `health.health_table`, `predict.train`, `component_risk`, `forecast.run`, or `vmrisk.run` | `prediction` |
| Recommendation and Explanation (`explain.py`) | `predict.contributions`, `evidence_graph.rank`, `recommend.actions`, `polish`, `verify` | `explanation` |
| Query (`query.py`) | `query.ask` | `query` |

The `tools` dictionary on each agent class is descriptive; agents call the functions directly, and
only a test reads it.

**Shared state** (`state.AnalysisState`): `dataset`, `raw_dir`, `processed_dir`, `reports_dir`,
`force`, `use_llm`, `question`; results `ingestion`, `detection`, `rootcause`, `prediction`,
`explanation`, `query`; `trace`; `pipeline` (Day 1 state, untyped) and `workspace` (untyped dict
carrying tables, grid, VMs and models between agents). Agents therefore depend on running in order.

**Trace** (`TraceStep`, written by `write_trace`): step, agent, action, reason, tool, outputs,
seconds. The Markdown version omits `outputs`.

### 4.4 Cache reuse

`ingestion.cached_summary` reuses Day 1 outputs when the schema version, full coverage and raw file
**sizes** match. It does not check code, configuration or modification time (unlike the Day 1 cache
key). After changing detection code, `make analyze` silently keeps the old results; use
`ARGS=--force`. **Both committed agent traces show the reuse path**, so ingestion and detection did
not execute in the traced run.

## 5. Evaluation

### 5.1 Definitions as coded

| metric | definition | where |
|---|---|---|
| precision, recall, F1 | TP/(TP+FP), TP/(TP+FN), 2TP/(2TP+FP+FN) | `evaluate_labeled.scores`, `predict.binary_scores` |
| false-alarm rate | FP/(FP+TN) | same |
| window truth | window holds ≥ 1 positive line; unlabelled windows unscored; mixed fit/test windows excluded | `window_truth`, `split_masks` |
| detection baselines | expected scores of flagging all, or at random as often | `evaluate_labeled.baselines` |
| detection credit | a whole anomaly episode counts as predicted, **including its first windows before k was reached** (scored after the fact) | `evaluate_labeled.predictions` |
| PR-AUC | scikit-learn `average_precision_score`; chance = base rate | `predict.train` |
| prediction lead time | per alert run starting in test, earliest alarm in the 6 windows before | `predict.lead_times` |
| MAE | mean absolute error of the log indicator over all origins and steps | `forecast.run` |
| VM counts | held-out VMs; positive = listed; window method flags if an episode overlaps the VM's lifetime | `vm_scoring.score` |
| VM alarm | scored against "build over limit" and against listed VMs; lead = build time − alarm time | `vmrisk.run` |
| root-cause accuracy | truth = component with most alert lines in the incident; top-1 and top-2 | `rootcause.validate_windows` |
| citation check | cited `file:line` exists in parsed events (7.2) | `explain.verify` |

### 5.2 Leakage controls and the tests that enforce them

| control | test |
|---|---|
| features use no labels and no future windows | `test_agents.py::test_features_use_neither_labels_nor_the_future` |
| feature names containing label, alert or fit_ raise an error | `predict.FORBIDDEN` (name check only) |
| split gap so targets do not cross parts | `test_agents.py::test_target_and_split` |
| test data cannot change tuned thresholds or baselines | `test_detection.py::test_temporal_split_has_no_leakage` |
| held-out normal slice is a share of events | `test_events.py::test_file_split_holds_out_a_share_of_events_not_of_time` |
| ranking ignores later windows | `test_agents.py::test_ranking_ignores_the_future` |
| VM alarm uses only what is visible | `test_agents.py::test_vm_alarm_uses_only_what_is_visible` |
| lifecycle limits come only from the VMs given | `test_lifecycle.py::test_limits_come_only_from_the_vms_given` |
| reworded text cannot add numbers or references | `test_agents.py::test_llm_text_must_be_grounded` |

Not controlled by any test: template learning on held-out messages (3.1) and the health baseline
(7.3).

### 5.3 Recorded results

From `reports/<D>/metrics.json` and `analysis.json`.

| area | method | result |
|---|---|---|
| BGL detection (1,454 test windows, 223 positive) | LogPulse | P 0.424, R 0.830, F1 0.561, FAR 0.204 (TP 185, FP 251, FN 38, TN 980) |
| | flag everything / random | F1 0.266 / 0.203 |
| BGL k comparison | k=1 / 2 / 3 (used) | F1 0.609 / 0.541 / 0.561 |
| BGL trend early warning | | 1 warning; 0 of 171 alert runs warned |
| OpenStack windows (576, 7 positive) | LogPulse | nothing flagged, F1 0 |
| OpenStack VMs (344, 4 listed) | window detector | TP 0, FP 0, FN 4 |
| | lifecycle timing | TP 4, FP 11, FN 0, TN 329 (P 0.27, F1 0.42) |
| OpenStack in-progress (342 VMs) | vs slow build | TP 9, FP 4, FN 0 (P 0.69), median lead 12.4 s |
| | vs listed VMs | TP 4, FP 9, FN 0 (P 0.31) |
| BGL prediction (1,025 test, base 0.396). **See 7.1** | gradient boosting (chosen) | PR-AUC 0.357, P 0.33, R 0.32, F1 0.32, FAR 0.43 |
| | logistic / error threshold | PR-AUC 0.381 / 0.374 |
| | alert runs warned | 43 of 83 (random expectation 78.7), median lead 5 h |
| BGL component risk | model / identity only / chance | 0.305 / 0.280 / 0.076 |
| BGL forecast test MAE | last value / linear / Holt | 2.510 / 3.650 / 3.021 |
| time to threshold (128 real crossings) | linear / Holt | 14 of 260 / 16 of 202 right |
| BGL root cause (303 incidents with alerts) | top-1 / top-2 | 225 / 255 |
| | most errors / always KERNEL | 223 / 193 |
| OpenStack root cause | slowest step of 4 listed VMs | image to hypervisor start (4); qualitative |
| Explanations | BGL / OpenStack | 63 (28 followed by an alert) / 13 (9 over limit) |
| Citation check | BGL / OpenStack | 182 of 182 / 26 of 26 |

## 6. Dashboard and demo

`app/app.py` shows ten sections from `app/story.py` (`SECTIONS`), in order, with a stepper:

| section | reads |
|---|---|
| 1 Summary | `metrics.json`, `analysis.json`, `early_warnings.json`, `predictions.json`, `data_quality.json`, `query_check.json` |
| 2 Data and Exploration | `summary.json`, `metrics.json`, `windows.csv`, `templates.csv` |
| 3 Key Events and Metrics | `windows.csv`, `detector.json`, `latency.json`, `agg_components.parquet` |
| 4 Anomaly Detection | `windows.csv`, `anomalies.json`, `window_scores.parquet`, `detector.json` |
| 5 Early Warning | `early_warnings.json`, `vm_risk.json`, `vm_steps.json`, `prediction.json` |
| 6 OpenStack VM Timing | `vm_lifecycle.csv`, `metrics.json`, `vm_steps.json`, `rootcause.json` |
| 7 Evaluation | `metrics.json`, `window_scores.parquet`, `risk_windows.parquet`, `prediction.json`, `forecast.json` |
| 8 Root Cause | `rootcause.json` |
| 9 Predictions and Explanations | `predictions.json`, `analysis.json` |
| 10 Agent Trace and Limits | `agent_trace.json`, `summary.json`, this file |

Overview, Replay, Ask and Day 1 Details remain under "More".

- **Verdicts** (`insights.py`): ratings, headline sentences and cautions are functions of the JSON
  files. The rules are `insights.RULES`.
- **Exports** (`exports.run`, called at the end of `analyze`): `window_scores.parquet`,
  `detector.json`, `latency.json`, `vm_steps.json`, `data_quality.json`, `query_check.json`.
- **Bundle** (`scripts/make_bundle.py`): reports, processed artifacts, charts, an event sample and
  this file. About 7 MB, limit 50 MB, no raw logs. It still contains quoted log lines.
- **Static backup** (`app/build_static.py`): `reports/day1_viewer.html`, all ten sections with
  pickers at their defaults, plus the Day 1 tabs. Self-contained.
- **Export** (`build_static.export_summary`): section 1 as HTML and, with Chrome, a one-page PDF.
- **PNG downloads** need kaleido and Chrome (`story_view.png_available`); otherwise the chart
  toolbar's camera button is used.
- **Docker**: `Dockerfile` and `docker-compose.yml`. **Never built**: Docker is not installed here.

## 7. Honest gaps

### 7.1 Calibration reverses BGL prediction (most serious)

`RiskModel.calibrate` fits an unconstrained logistic regression on the validation scores. At the
6-hour horizon both slopes came out **negative** (boosting −0.063, logistic −0.169), so a higher
model score becomes a *lower* displayed risk. Review check:

| horizon | model | slope | test PR-AUC before calibration | after (reported) | chance |
|---|---|---|---|---|---|
| 1 h | boosting | +0.182 | 0.112 | 0.112 | 0.082 |
| 6 h | boosting | −0.063 | 0.426 | 0.357 | 0.396 |
| 6 h | logistic | −0.169 | 0.406 | 0.381 | 0.396 |
| 12 h | boosting | −0.220 | 0.740 | 0.553 | 0.629 |

Consequences: the 63 BGL alarms are raised on the windows the model itself scored lowest; their
"why" lists describe the reversed score; the displayed risks sit in a narrow 0.39–0.45 band; and
the statements "worse than chance" (dashboard, slides, `RESULTS.md`, demo script) are about the
reversed ranking.

This does **not** show the model works. On validation the uncalibrated 6-hour boosting score was
0.415, no better than that period's base rate (0.418), and choosing it now would use test results.
It means the question is open and the pipeline has a defect. The component model's slope is
positive (+0.93) and unaffected.

### 7.2 Claimed more strongly than implemented

- **Citation check**: `explain.work` overwrites each cited text with the raw line
  (`agents/explain.py:75-78`) before `verify` compares them, so the text comparison cannot fail.
  Only existence in the parsed events is tested, for references that were taken from those events.
  It covers prediction evidence only.
- **Root cause 225 of 303** includes the training period. Held-out incidents only: 83 of 113,
  against 82 for most-errors and 58 for always-KERNEL (`rootcause.json`, shown on the dashboard).
  The "truth" is where the alert lines are, in windows that overlap the ranking's input, not a
  known cause.
- **LLM rewording** has no visible effect: the reworded `summary` field is not shown by the
  dashboard, static page or chat. The LLM paths were never run with a key.
- `query.py` docstring says "tool calling"; it parses JSON out of a text reply.
- **Parsers**: 14 of 16 are unverified. The synthetic-injection path for unlabelled data has never
  run on real data.
- **Docker** never built. **Slides** (`presentation.pptx`) never rendered or looked at.
- Evidence graphs: incident, hardware and VM root nodes carry no log lines.
- Anomaly evidence is stored for the 200 strongest anomalies only (`evidence.MAX_ITEMS`).
- Slide 3: "Learning uses training data only". Not quite (3.1, 7.3).
- In-progress VM alarms raised by a missing "VM Started" show a very low risk: the figure is a
  survival estimate from build time that ignores the missing event.
- The threshold sliders score held-out data; they are for exploring, not tuning.
- Documentation drift: `FORMATS.md` gives VM limits from 1,725 VMs (22.31, 8.39, 1.74 s) and
  `candidate_signals.md` uses 22.31 s; current outputs say 1,722 builds, 22.28, 8.40, 1.73 s.
  `DAY1.md` says Day 1 decisions go to `agent_trace` (now `pipeline_trace`).

### 7.3 Surprising or fragile

- **The Traceback line** (`reports/OpenStack/report.md:159` and `:177`) is real data, not a crash.
  OpenStack logs print every stack-trace line as a full record with its own timestamp, so the parser
  counts each as an ERROR event and never folds them (`continuation_lines = 0`). Review check:
  **192 of the 196 OpenStack ERROR/FATAL events come from 8 stack traces**. OpenStack error counts,
  health and error-spike incidents mostly measure traceback length. No saved Python crash trace from
  LogPulse itself was found in the repository.
- **Health baseline on OpenStack leaks test data**: `agents/prediction.py:25` uses the first 60% of
  windows as "training". The abnormal log is the earliest, so 138 held-out windows are included.
- **Overview "highest-risk moment"** searches all periods. On BGL it lands in the validation period
  (2005-10-19 18:00, review check), not held-out test data.
- `config.py` claims to hold all thresholds. Many are constants elsewhere: `predict.HORIZON` and
  `ALARM_BUDGET`, `forecast.HORIZON` and `TOLERANCE`, ranking weights and `LOOKBACK`,
  `health.LOOKBACK`, `vmrisk.ALARM_PROBABILITY`, severity cut-offs, drain3 settings.
- `rootcause._vm_incidents` builds a fresh `Config()`, ignoring `--config`.
- Counts and verdicts on screen are derived from artifacts (`tests/test_story.py` checks for the
  earlier literals). The rating thresholds themselves are hand-set (`insights.py`).
- Splitting depends on file names containing "normal" and "abnormal".
- `recommend` rule `app` matches that substring anywhere.
- Only the first 40 lines per VM are kept (`lifecycle.MAX_TIMELINE`).

**Choices made after seeing results**

| choice | what was seen |
|---|---|
| VM lifecycle timing exists | pattern noticed in the 4 labelled VMs |
| Held-out normal slice by events, not time | the first slice was idle hours (`split.py` docstring) |
| k limited to 2 or 3 | unconstrained tuning chose 1 |
| Minimum events tuned | fixed value 3 missed 1–2 line alerts |
| Latency compared with p95, not median | bimodal endpoints |
| Tighter resource-pressure rule | false matches such as "invalid cpu" |
| 30% alarm budget | best F1 alarmed all the time |

Sources: `docs/DAY1.md`, `docs/RESULTS.md`, `predict.py:21-23`.
