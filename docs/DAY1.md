# Day 1: Build the system's eyes

## Architecture

`discover -> profile -> plan -> parse -> selfcheck -> split -> templates -> metrics -> anomalies -> evaluate -> summarize`

`src/logpulse/agent.py` runs the stages with one typed state (LangGraph when installed). The
planner chooses parser, window and detectors; the self-check retries a weak parse; every decision
goes to `reports/<Name>/agent_trace.{md,json}`. The viewer (`app/day1_viewer.py`) only reads.

## Output contract for Day 2 (schema_version 2)

Per dataset under `data/processed/<Name>/`:

| file | content |
|---|---|
| `events.parquet` | `dataset, source_file, line_no, ts, ts_source, level, component, host_or_node, pid, entity_id, message, template_id, label, raw_label, latency_ms, error_code, resource, event_types` |
| `templates.csv` | `template_id, template, count, first_seen, last_seen, error_share, key_event, example` |
| `windows.csv` | per window: counts, rates, event types, latency, labels, `fit_events` |
| `component_windows.csv` | per window and component (25 busiest by errors) |
| `anomalies.json` | all episodes (anomaly and transient_spike) |
| `early_warnings.json` | rising-trend warnings |

**Day 2 must not use `label`, `raw_label` or `fit_events` as model features.**

## Decisions

Fit and test data:

- **OpenStack**: fit on normal1 and the first 80% of normal2's time span; test on the abnormal
  log plus the rest of normal2. The abnormal log predates the fit data. No positives exist in fit
  data, so thresholds stay at their defaults (z 3.5, k 3, min events 3).
- **BGL**: fit and tune on the first 60% of the timeline, report on the last 40%. Grid: z
  {0.5, 1.5, 2.5, 3.5, 5, 8}, k {1, 2, 3, 5}, min events {1, 3}. Result: z 8, k 1, min events 3.
- Templates (first 300,000 fit events), latency baselines and baselines use fit data only.

Windows and signals:

- **Window size** fixed before evaluation: 60 s for OpenStack (labels are VM lifecycles of about
  a minute), 1 h for BGL (keeps alert bursts visible). Horizon for warnings: 10 and 12 windows.
- **Minimum events** was fixed at 3, which made 1-2 line alerts undetectable. It is now tuned.
  Note that a count z-score still needs more than `z_threshold` events on an all-zero baseline;
  rate signals and EWMA cover part of the isolated cases (BGL: 70 of 86 such windows detected).
- **Latency** is compared with the p95 of the same method + normalised URL. A median ratio was
  tried first and discarded: metadata endpoints are bimodal (1 ms cached, 245 ms uncached).
- **Resource pressure** needs exhaustion wording next to memory/CPU/swap/disk. A looser rule
  flagged protocol errors such as "invalid cpu". The change moved no score (only categories).
- **Event types**: error, warning, restart, timeout, retry, connection_failure, slow_request,
  resource_pressure.

Detection:

- A **signal** is a metric group (errors, volume, novelty, latency, restarts, resource). Robust
  z-score or EWMA raises it; IsolationForest only adds confidence.
- **Anomaly rule**: at least 2 signals, or k consecutive windows; otherwise `transient_spike`.
- **Categories**: resource-pressure (proxy), then response-time increase, then error spike, then
  volume/novelty change.
- **Early warnings**: one-sided Mann-Kendall test over 12 past windows with a minimum rise,
  reported separately from detection, next to the chance rate.
- Upward changes only. Severity and confidence are heuristics, not probabilities.

Other: cache keys cover input path, size, mtime, schema_version, config and code version. The LLM
is off unless `--llm` is passed. Curated reports are tracked; they quote a few public Loghub lines.
Their chart images are ignored, so image links in tracked reports only work after a local run.

## Limitations

- CPU, memory and traffic are **not measured**; every signal is derived from log text.
- OpenStack detection fails on the labelled instances (0 of 4). Window counts do not capture the
  longer per-instance lifecycle that distinguishes them.
- OpenStack has only 7 positive windows, so its scores say little either way.
- BGL precision is 0.46 (238 false-positive windows of 1,231 negative ones).
- BGL tuning chose k=1, so the spike-versus-anomaly rule is effectively off there.
- Trend warnings are rare and not shown to beat chance.
- An episode is classified after it ends or persists; live detection would lag.
- Only OpenStack and BGL have been run on real data; the other parsers are unverified.
