# LogPulse Day 1 report: HDFS_v1

> SAMPLE ONLY: the input is the Loghub 2k-line excerpt, not the full dataset.

HDFS_v1: 2,000 events from 2,000 of 2,000 lines, grouped into 16 templates and 454 windows of 5.0 min. No anomaly passed the corroboration rule. 12 transient spike(s) returned to baseline and were not counted as anomalies.

Scenario tags: steady

## What the system is

Hadoop Distributed File System block operations from a large cloud cluster.

## Coverage

| item | value |
|---|---|
| lines processed / total | 2,000 / 2,000 (100.0%) |
| events | 2,000 |
| parse rate | 100.00% |
| removed by cleaning | 0 empty, 0 banner |
| modified by cleaning | 0 control/ANSI, 5 whitespace |
| levels | INFO: 1,920, WARN: 80 |
| top components | dfs.FSNamesystem: 659, dfs.DataNode$PacketResponder: 603, dfs.DataNode$DataXceiver: 454, dfs.FSDataset: 263, dfs.DataBlockScanner: 20, dfs.DataNode: 1 |
| unparseable lines | 0 (0.00%) |
| continuation lines folded | 0 |
| formats | hdfs (verified) |
| timestamp sources | parsed: 2,000 |
| time range | 2008-11-09 20:35:00 to 2008-11-11 10:25:00 |
| windows | 454 of 5.0 min |
| templates | 16 (drain3) |
| components | 6 |
| labels | none |
| runtime / peak memory | 0.6 s / 309 MB |

### Files

| file | lines | first event | last event |
|---|---|---|---|
| HDFS_2k.log | 2,000 | 2008-11-09 20:36:15 | 2008-11-11 10:20:17 |

## Event types

Counts of events by type. `resource_pressure` is a log keyword proxy for CPU/memory/disk trouble, not a measurement. No latency values, so no slow requests.

| event type | count |
|---|---|
| error | 0 |
| warning | 80 |
| restart | 0 |
| timeout | 0 |
| retry | 0 |
| connection_failure | 0 |
| slow_request | 0 |
| resource_pressure | 0 |

## Key events

Templates containing failure keywords, most frequent first.

| template | count | error share | first seen | text |
|---|---|---|---|---|
| T9 | 80 | 0% | 2008-11-09 21:40:43 | <*>:Got exception while serving <*> to /<*>: |

## Baselines and trends

All signals are **log-derived proxies**; no CPU, memory or request metrics are available.

| signal | median per window | first quarter mean | last quarter mean |
|---|---|---|---|
| volume | 5.000 | 2.708 | 7.779 |
| error_rate | 0.000 | 0.000 | 0.000 |
| warn_rate | 0.000 | 0.130 | 0.027 |
| key_rate | 0.000 | 0.130 | 0.027 |
| new_templates | 0.000 | 0.088 | 0.035 |
| restarts | 0.000 | 0.000 | 0.000 |
| timeouts | 0.000 | 0.000 | 0.000 |
| retries | 0.000 | 0.000 | 0.000 |
| connection_failures | 0.000 | 0.000 | 0.000 |
| slow_requests | 0.000 | 0.000 | 0.000 |
| resource_pressure | 0.000 | 0.000 | 0.000 |

![Events over time](charts/events.png)

![Error rate with anomaly markers](charts/error_rate.png)

![New-template rate](charts/new_templates.png)

![Top templates](charts/templates.png)

![Level distribution](charts/levels.png)

## Anomalies

0 anomaly episode(s); 12 transient spike(s) not counted. Confidence is a heuristic score, not a probability.

| type | episodes |
|---|---|
| error spike | 0 |
| response-time increase | 0 |
| resource-pressure (proxy) | 0 |
| volume/novelty change | 0 |

All episodes are in `anomalies.json`.

## Strongest transient spikes (not counted as anomalies)

One window, one signal group, then back to baseline.

### 2008-11-09 22:20:00: error spike, driven by warn_rate

- Window: 2008-11-09 22:20:00 to 2008-11-09 22:25:00
- Above baseline: warns: baseline 0, observed 3; key_events: baseline 0, observed 3; warn_rate: baseline 0, observed 1; key_rate: baseline 0, observed 1
- Components: dfs.DataNode$DataXceiver
- Top contributing templates:
- T9 x3: `<*>:Got exception while serving <*> to /<*>:`

```
[E1] HDFS_2k.log:93  081109 222040 3463 WARN dfs.DataNode$DataXceiver: 10.251.71.146:50010:Got exception while serving blk_-2032740670708110312 to /10.251.197.161:
```

### 2008-11-09 22:40:00: error spike, driven by warn_rate

- Window: 2008-11-09 22:40:00 to 2008-11-09 22:45:00
- Above baseline: warns: baseline 0, observed 3; key_events: baseline 0, observed 3; warn_rate: baseline 0, observed 1; key_rate: baseline 0, observed 1
- Components: dfs.DataNode$DataXceiver
- Top contributing templates:
- T9 x3: `<*>:Got exception while serving <*> to /<*>:`

```
[E2] HDFS_2k.log:99  081109 224054 3560 WARN dfs.DataNode$DataXceiver: 10.251.126.255:50010:Got exception while serving blk_2879780987351022871 to /10.251.39.144:
```

### 2008-11-10 08:10:00: error spike, driven by warn_rate

- Window: 2008-11-10 08:10:00 to 2008-11-10 08:20:00
- Above baseline: warns: baseline 0, observed 3; key_events: baseline 0, observed 3; warn_rate: baseline 0, observed 1; key_rate: baseline 0, observed 1
- Components: dfs.DataNode$DataXceiver
- Top contributing templates:
- T9 x6: `<*>:Got exception while serving <*> to /<*>:`
- T8 x1: `<*> Served block <*> to /<*>`

```
[E3] HDFS_2k.log:328  081110 081044 8125 WARN dfs.DataNode$DataXceiver: 10.251.123.1:50010:Got exception while serving blk_-272707591443354058 to /10.251.198.33:
[E4] HDFS_2k.log:332  081110 081643 8095 INFO dfs.DataNode$DataXceiver: 10.251.195.52:50010 Served block blk_6655622109568310643 to /10.251.195.52
```

## Early warnings

0 rising-trend warning(s). Trends are tested on many windows, so some are expected by chance.

## Affected components

No component was implicated.

## Validation (window level)

> SYNTHETIC validation: this dataset has no labels. Failures were injected into a copy of the data; these numbers do not measure accuracy on real incidents.

| synthetic scenario | detected | timing |
|---|---|---|
| error burst (+30/window, 3 windows) | yes | delay 0 window(s) |
| gradual ramp (24 windows) as anomaly | yes | 21 windows before peak |
| gradual ramp early warning | no | n/a |

## Limitations

- Input is only the Loghub 2k-line sample. Results do not describe the full system.
- Signals are derived from logs only; there are no CPU, memory or traffic metrics. 'Resource pressure' is a keyword proxy.
- An episode is classified after it ends or persists, so detection is not instantaneous.
- No latency values were parsed.

## Inputs for Day 2

- `data/processed/HDFS_v1/events.parquet`
- `data/processed/HDFS_v1/templates.csv`
- `data/processed/HDFS_v1/windows.csv`
- `data/processed/HDFS_v1/component_windows.csv`
- `data/processed/HDFS_v1/anomalies.json`
- `data/processed/HDFS_v1/early_warnings.json`
