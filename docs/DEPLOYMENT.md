# Running LogPulse for real

The prototype runs on one machine on log files. This page says how it would be deployed, what of
that exists, and what is missing. Nothing here touches shared infrastructure.

## Target design

```mermaid
flowchart LR
  subgraph hosts[Service hosts]
    app[Services] --> files[(log files)]
    files --> ship[Fluent Bit / Filebeat<br/>read only]
  end
  ship --> q[(Kafka topic<br/>per system)]
  q --> parse[Streaming parser<br/>and window aggregator]
  parse --> store[(event and window store)]
  parse --> model[Model service<br/>baselines, model, VM limits]
  model --> rec[Playbook engine<br/>suggestions only]
  rec --> hook[Webhooks<br/>Slack, PagerDuty, Jira]
  model --> dash[Dashboard and Advisor]
  store --> dash
  store --> train[Scheduled retraining<br/>and drift checks]
  train --> model
  hook --> human((Operator))
  human -. useful / not useful .-> train
```

## Built, simulated, missing

| part | state | where |
|---|---|---|
| Read-only log tailing | **built** (single folder, one process) | `logpulse/worker.py`, `docker compose --profile worker` |
| Parsing, templates, enrichment | **built** (batch, chunked); streaming version covers parsing and tagging | `parse.py`, `enrich.py`, `stream.py` |
| Window aggregation and scoring | **built** in one process | `stream.Engine` |
| Model service | **simulated**: the model file is loaded in process | `stream.Engine`, `model.joblib` |
| Real time | **simulated** by replaying held-out data | `make stream`, Command Center |
| Playbook suggestions | **built** | `recommend.py`, `config/playbooks/` |
| Operator feedback | **built** as a local file; nothing learns from it | `data/feedback/feedback.jsonl` |
| Dashboard and Advisor | **built**, no login | `app/` |
| Queue, shippers, event store | **missing** | |
| Alert and ticket webhooks | **missing**: the worker prints JSON lines | |
| Authentication, roles, audit log | **missing** | |
| Retraining and drift monitoring | **missing** | |

## Running the worker

```bash
make demo-bundle                      # trained artifacts without raw logs
PYTHONPATH=src python -m logpulse.worker --dir /path/to/logs --root demo/bundle --dataset OpenStack
LOG_DIR=/path/to/logs docker compose --profile worker up --build worker   # needs Docker
```

It reads `*.log` files, starts at their current end (`--from-start` reads everything), follows
appends and restarts a file that shrinks. Rotation by rename to another name is not followed.

## Security

- Give the shipper or worker **read-only** access to log folders (compose mounts them `:ro`).
- Logs can hold personal data and secrets. Mask at the shipper before anything leaves the host.
- The demo bundle contains no raw log files, but it **does** quote log lines and a sample of events.
- API keys only from the environment (`LLM_API_KEY`); never in files or the bundle. With `--llm`,
  question text and tool findings, including cited log lines, are sent to the provider.
- `model.joblib` is a Python pickle. Load only files you produced; sign them in production.
- The Advisor and playbooks never execute commands. Keep it that way, or add approval and audit.
- Log text is untrusted input: it is shown as text and never treated as instructions.

## Scaling

- Measured here: 4.7 million BGL lines analysed from raw on a laptop in a few minutes with under
  2 GB of memory, read in chunks. One process, no parallelism.
- The tailer is single-threaded Python. For high volume, partition the queue by system or host and
  run one engine per partition; windows must not span partitions.
- Template lookup for unseen lines tries each known template in turn; index it for large sets.
- Keep raw lines in a log store and only aggregates in the model service.

## Retraining and drift

- Retrain on a schedule from a rolling window, keeping the time-ordered train/validation/test split.
- Watch for drift: share of unseen templates, window volume and error-rate distributions against
  training, alarm rate against the budget, calibration slope, and precision from operator feedback.
- Promote a new model only if it beats the current one and the simple baselines on recent data.

## Not ready for production

1. Failure prediction on BGL shows no reliable skill.
2. The OpenStack VM warning rests on very few labelled cases from one system.
3. Parsers are verified on five datasets only, three of them on 2,000-line samples.
4. No high availability, back-pressure, replay after crash, or state persistence.
5. No authentication, multi-tenancy or data retention policy.
6. The Docker image has not been built or run.
