# Architecture

## Agents

```mermaid
flowchart LR
  S((Supervisor)) -.-> I[Log Ingestion and Parsing]
  S -.-> D[Anomaly Detection]
  S -.-> R[Correlation and Root Cause]
  S -.-> P[Failure Prediction]
  S -.-> E[Recommendation and Explanation]
  S -.-> Q[Query]
  I --> D --> R --> P --> E --> Q
```

LangGraph runs the graph (`src/logpulse/agents/supervisor.py`); without it the same routing runs as
a plain loop. The supervisor picks the first agent whose result is missing from the shared state.

| agent | role | tools | output on the state |
|---|---|---|---|
| Log Ingestion and Parsing | find, parse, structure | Day 1 stages discover to templates | `IngestionResult` |
| Anomaly Detection | window, detect, score | Day 1 stages metrics to summarize | `DetectionResult` |
| Correlation and Root Cause | evidence graph, ranking | `aggregate`, `evidence_graph.*` | `RootCauseResult` |
| Failure Prediction | risk, forecast, VM progress | `predict`, `forecast`, `vmrisk`, `health` | `PredictionResult` |
| Recommendation and Explanation | why, evidence, what next | `contributions`, `actions`, `verify`, `polish` | `ExplanationResult` |
| Query | answer questions | `query.*` | `QueryResult` |

Shared state: `AnalysisState` in `src/logpulse/state.py`. Every action is a `TraceStep` (agent,
action, reason, tool, seconds), written to `reports/<Dataset>/agent_trace.{json,md}`.

## Data flow

```mermaid
flowchart TD
  raw[data/raw logs] --> ev[events.parquet + templates.csv]
  ev --> win[windows.csv]
  win --> det[anomalies, held-out scores]
  ev --> agg[agg_components / nodes / templates]
  agg --> rc[rootcause.json]
  win --> pred[prediction.json, forecast.json, risk_windows.parquet]
  agg --> health[health.parquet]
  rc --> expl[predictions.json]
  pred --> expl
  det --> ui[dashboard, chat, deck]
  expl --> ui
  health --> ui
  ui --> bundle[demo/bundle: no raw logs]
```

## Event schema (version 2)

`dataset, source_file, line_no, ts, ts_source, level, component, host_or_node, pid, entity_id,
message, template_id, label, raw_label, latency_ms, error_code, resource, event_types`

`label` and `raw_label` are never model inputs.

## Offline and LLM

Everything runs without a network or key. With `--llm` and `ANTHROPIC_API_KEY` or `OPENAI_API_KEY`,
the model may choose a query tool or reword an explanation. Reworded text containing a number or
`file:line` that is not in the source facts is discarded.
