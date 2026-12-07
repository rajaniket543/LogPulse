# Day 1: Build the system's eyes

This describes the Day 1 pipeline. The agents built on it are in [ARCHITECTURE.md](ARCHITECTURE.md);
the pipeline's own decision log is now `reports/<Name>/pipeline_trace.{md,json}`.

## Architecture

`discover -> profile -> plan -> parse -> selfcheck -> split -> templates -> metrics -> anomalies -> evaluate -> lifecycle -> summarize`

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
| `vm_lifecycle.csv`, `vm_lifecycle.json` | OpenStack only: phase durations per VM; evidence for flagged VMs |

**Day 2 must not use `label`, `raw_label` or `fit_events` as model features.**

## Decisions

Fit and test data:

- **OpenStack**: fit on normal1 and normal2 up to its 80th percentile of *events* (17 May 04:44);
  test on the abnormal log plus the rest of normal2. An earlier version held out the last 20% of
  *time*, which turned out to be hours with no VM activity. The abnormal log predates the fit
  data. No positives exist in fit data, so thresholds stay at their defaults (z 3.5, k 3, min 3).
- **BGL**: fit and tune on the first 60% of the timeline, report on the last 40%. Grid: z
  {0.5, 1.5, 2.5, 3.5, 5, 8}, **k {2, 3}**, min events {1, 3}. Result: z 2.5, k 3, min events 1.
- **Why k is not 1**: unconstrained tuning picks k=1 (z 8, min 3), which switches the
  spike-versus-anomaly rule off. Held-out F1 is 0.609 at k=1, 0.541 at k=2, 0.561 at k=3. We keep
  the rule and accept -0.048; k=3 was chosen over k=2 on fit data. At k=3, 139 spikes are
  suppressed, 36 of whose windows did contain alerts.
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
- **VM lifecycle timing** (OpenStack): see FORMATS.md. The percentile (99) was fixed before the
  first run. It is a separate detector and does not change the window results.
- **No prediction is claimed.** Candidate signals are hand-picked in
  `reports/candidate_signals.md`, each with a base rate: candidates, not proven prediction;
  prediction and validation are Day 2.
- **Early warnings**: one-sided Mann-Kendall test over 12 past windows with a minimum rise,
  reported separately from detection, next to the chance rate.
- Upward changes only. Severity and confidence are heuristics, not probabilities.

Other: cache keys cover input path, size, mtime, schema_version, config and code version. The LLM
is off unless `--llm` is passed. Curated reports and their small
chart PNGs are tracked; they quote a few public Loghub lines.

## Limitations

- CPU, memory and traffic are **not measured**; every signal is derived from log text.
- The OpenStack window detector finds 0 of 4 labelled VMs. Lifecycle timing finds 4 of 4 with 11
  false positives, and was designed after seeing those 4.
- OpenStack has 4 positive VMs (7 positive windows), so its scores say little either way.
- BGL precision is 0.42 (251 false-positive windows of 1,231 negative ones).
- Trend warnings are rare and not shown to beat chance; no early-warning ability is demonstrated.
- An episode is classified after it ends or persists; live detection would lag.
- Only OpenStack and BGL have been run on real data; the other parsers are unverified.
