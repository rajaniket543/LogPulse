# LogPulse

Predictive incident intelligence. Day 1: an offline log analysis agent for
[Loghub](https://github.com/logpai/loghub) datasets. Day 1 detects and describes; it does not
predict (that is Day 2).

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
counted twice). For the reference-parse tests, put `BGL_2k.log`, `OpenStack_2k.log` and their
`_structured.csv` files in `data/sample/loghub_2k/` (git-ignored; those tests skip without them).

## Commands

```bash
make verify                       # datasets, formats, labels -> data/manifest.json
make day1 DATASET=OpenStack
make day1 DATASET=BGL ARGS="--max-lines 0"      # full file, about 3 min, 1.2 GB
make viewer                       # http://localhost:8501
make viewer-static                # self-contained reports/day1_viewer.html
make check-links
make test
make demo-synthetic               # end to end on generated data
```

Options: `--max-lines N` (default 1,000,000; 0 = all), `--sample-every K`,
`--time-slice START:END`, `--assume-year Y`, `--force`, `--llm`, `--config file.json`.

## Results

[reports/day1_summary.md](reports/day1_summary.md), [docs/DAY1_CHECKPOINT.md](docs/DAY1_CHECKPOINT.md),
[docs/DAY1_CHECKLIST.md](docs/DAY1_CHECKLIST.md),
[docs/VIEWER_CHECKLIST.md](docs/VIEWER_CHECKLIST.md), design in [docs/DAY1.md](docs/DAY1.md), formats in
[docs/FORMATS.md](docs/FORMATS.md).
