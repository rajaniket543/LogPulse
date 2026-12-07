# LogPulse

Predictive incident intelligence. Day 1: an offline log analysis agent for
[Loghub](https://github.com/logpai/loghub) datasets.

## Setup

Python 3.10+.

```bash
make setup
source .venv/bin/activate
```

## Where datasets go

```
data/raw/OpenStack/openstack_normal1.log, openstack_normal2.log,
                   openstack_abnormal.log, anomaly_labels.txt
data/raw/BGL/BGL.log
data/raw/<DatasetName>/...        # any other Loghub dataset, extracted
```

`data/raw/` is never committed. Do not keep Loghub's `*_2k.log` excerpts there (lines would be
counted twice); they belong in `data/sample/loghub_2k/`.

## Commands

```bash
make verify                       # datasets, formats, labels -> data/manifest.json
make day1 DATASET=OpenStack
make day1 DATASET=BGL ARGS="--max-lines 0"      # full file, about 3 min, 1.2 GB
make viewer                       # http://localhost:8501
make test
make demo-synthetic               # end to end on generated data
```

Options: `--max-lines N` (default 1,000,000; 0 = all), `--sample-every K`,
`--time-slice START:END`, `--assume-year Y`, `--force`, `--llm`, `--config file.json`.

## Results

[reports/day1_summary.md](reports/day1_summary.md), [docs/DAY1_CHECKPOINT.md](docs/DAY1_CHECKPOINT.md),
[docs/DAY1_CHECKLIST.md](docs/DAY1_CHECKLIST.md), design in [docs/DAY1.md](docs/DAY1.md), formats in
[docs/FORMATS.md](docs/FORMATS.md).
