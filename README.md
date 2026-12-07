# LogPulse

Predictive incident intelligence from logs: six agents that parse, detect, correlate, predict,
explain and answer questions, offline, with every claim traceable to a log line.

**Read this first:** OpenStack slow-VM warnings and id-based correlation work on the data we have
(with very few labelled cases); BlueGene/L detection is moderate; BlueGene/L failure *prediction*
shows no reliable skill. See [docs/RESULTS.md](docs/RESULTS.md).

## Setup

Python 3.10+ (built and tested on 3.14).

```bash
make setup
source .venv/bin/activate
```

## Data

```
data/raw/OpenStack/openstack_normal1.log, openstack_normal2.log,
                   openstack_abnormal.log, anomaly_labels.txt
data/raw/BGL/BGL.log
```

`data/raw/` is never committed. For the reference-parse tests put `BGL_2k.log`, `OpenStack_2k.log`
and their `_structured.csv` files in `data/sample/loghub_2k/` (ignored; tests skip without them).

## Run

```bash
make verify                                   # datasets, formats, labels
make analyze                                  # all agents on data/raw (BGL a few minutes, under 2 GB)
make viewer                                   # dashboard, http://localhost:8501
make stream DATASET=OpenStack SPEED=10        # replay held-out data as a stream
make advisor DATASET=OpenStack Q="what should I do"   # or no Q for a prompt
PYTHONPATH=src python -m logpulse analyze --dataset BGL --max-lines 200000 --chunk-size 20000
```

Other Loghub samples are run from a second raw folder, so `data/raw` stays as you left it:

```bash
PYTHONPATH=src python -m logpulse analyze --dataset Apache --raw-dir data/sample/loghub_datasets
```

An optional LLM only classifies questions and rewords answers: set `LLM_API_KEY` (and optionally
`LLM_PROVIDER`, `LLM_MODEL`, `LLM_BASE_URL`) and add `--llm`. Log lines are then sent to it.

## Demo, backup and Docker

```bash
make demo-bundle                 # artifacts without raw logs, in demo/bundle/
make demo                        # offline dashboard from the bundle
make viewer-static               # self-contained backup: reports/day1_viewer.html
make export DATASET=BGL          # one-page summary as HTML and PDF
docker compose up --build        # not tested here: Docker is not installed
LOG_DIR=/path/to/logs docker compose --profile worker up --build worker
```

## Other

```bash
make test
make deck                        # slides, RESULTS.md and DEMO_SCRIPT.md from the artifacts
make screenshots                 # needs Google Chrome
make check-links
```

## Documents

[Architecture](docs/ARCHITECTURE.md) · [Deployment](docs/DEPLOYMENT.md) · [Results](docs/RESULTS.md) ·
[Final checklist](docs/FINAL_CHECKLIST.md) · [Presentation](docs/presentation.md) ·
[Demo script](docs/DEMO_SCRIPT.md) · Day 1: [checkpoint](docs/DAY1_CHECKPOINT.md),
[checklist](docs/DAY1_CHECKLIST.md), [design](docs/DAY1.md), [formats](docs/FORMATS.md),
[viewer checklist](docs/VIEWER_CHECKLIST.md)
