# LogPulse

Predictive incident intelligence from logs: six agents that parse, detect, correlate, predict,
explain and answer questions, offline, with every claim traceable to a log line.

**Read this first:** detection works moderately on BlueGene/L; failure *prediction* there is
unreliable (its calibration reverses the ranking); the OpenStack slow-VM warning rests on very few
labelled cases. See
[docs/RESULTS.md](docs/RESULTS.md).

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
make verify                      # datasets, formats, labels
make analyze                     # all six agents on every dataset found (BGL about 3 min, 1.3 GB)
make viewer                      # dashboard, http://localhost:8501
python -m logpulse analyze --dataset BGL --ask "which service is at risk"
```

## Demo

```bash
make demo-bundle                 # slim bundle without raw logs (about 5 MB) in demo/bundle/
make demo                        # dashboard from the bundle, offline
make viewer-static               # self-contained backup: reports/day1_viewer.html
make export DATASET=BGL          # one-page summary: reports/summary_BGL.html and .pdf
docker compose up --build        # run `make demo-bundle` first; the build needs a network
```

## Other

```bash
make test
make day1 DATASET=BGL ARGS="--max-lines 0"   # Day 1 pipeline alone (writes pipeline_trace.*)
make deck                        # presentation, RESULTS.md, DEMO_SCRIPT.md from the artifacts
make screenshots                 # needs Google Chrome
make check-links
```

## Documents

[Architecture](docs/ARCHITECTURE.md) · [Results](docs/RESULTS.md) ·
[Final checklist](docs/FINAL_CHECKLIST.md) · [Presentation](docs/presentation.md) ·
[Demo script](docs/DEMO_SCRIPT.md) · Day 1: [checkpoint](docs/DAY1_CHECKPOINT.md),
[checklist](docs/DAY1_CHECKLIST.md), [design](docs/DAY1.md), [formats](docs/FORMATS.md),
[viewer checklist](docs/VIEWER_CHECKLIST.md)
