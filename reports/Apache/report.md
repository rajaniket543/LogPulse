# LogPulse Day 1 report: Apache

> SAMPLE ONLY: the input is the Loghub 2k-line excerpt, not the full dataset.

Apache: 2,000 events from 2,000 of 2,000 lines, grouped into 6 templates and 463 windows of 5.0 min. 3 anomaly episode(s) were detected. The most severe (medium) starts at 2005-12-04 04:50:00, driven by volume [E1] [E2] [E3]. 1 transient spike(s) returned to baseline and were not counted as anomalies.

Scenario tags: burst

## What the system is

Apache web server error log.

## Coverage

| item | value |
|---|---|
| lines processed / total | 2,000 / 2,000 (100.0%) |
| events | 2,000 |
| parse rate | 100.00% |
| removed by cleaning | 0 empty, 0 banner |
| modified by cleaning | 0 control/ANSI, 0 whitespace |
| levels | ERROR: 595, INFO: 1,405 |
| top components | jk2_init: 848, workerEnv.init: 569, mod_jk: 551, apache: 32 |
| unparseable lines | 0 (0.00%) |
| continuation lines folded | 0 |
| formats | apache (verified) |
| timestamp sources | parsed: 2,000 |
| time range | 2005-12-04 04:45:00 to 2005-12-05 19:20:00 |
| windows | 463 of 5.0 min |
| templates | 6 (drain3) |
| components | 4 |
| labels | none |
| runtime / peak memory | 0.7 s / 305 MB |

### Files

| file | lines | first event | last event |
|---|---|---|---|
| Apache_2k.log | 2,000 | 2005-12-04 04:47:44 | 2005-12-05 19:15:57 |

## Event types

Counts of events by type. `resource_pressure` is a log keyword proxy for CPU/memory/disk trouble, not a measurement. No latency values, so no slow requests.

| event type | count |
|---|---|
| error | 595 |
| warning | 0 |
| restart | 0 |
| timeout | 0 |
| retry | 0 |
| connection_failure | 0 |
| slow_request | 0 |
| resource_pressure | 0 |

## Key events

Templates containing failure keywords, most frequent first.

None found.

## Baselines and trends

All signals are **log-derived proxies**; no CPU, memory or request metrics are available.

| signal | median per window | first quarter mean | last quarter mean |
|---|---|---|---|
| volume | 10.000 | 5.113 | 5.461 |
| error_rate | 0.333 | 0.134 | 0.181 |
| warn_rate | 0.000 | 0.000 | 0.000 |
| key_rate | 0.000 | 0.000 | 0.000 |
| new_templates | 0.000 | 0.035 | 0.000 |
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

3 anomaly episode(s); 1 transient spike(s) not counted. Confidence is a heuristic score, not a probability.

| type | episodes |
|---|---|
| error spike | 3 |
| response-time increase | 0 |
| resource-pressure (proxy) | 0 |
| volume/novelty change | 0 |

### error spike: strongest 3 of 3

#### 2005-12-04 04:50:00: medium (confidence 0.72), driven by volume

Signals: errors, volume; 1 window(s); IsolationForest agrees: yes.

- Window: 2005-12-04 04:50:00 to 2005-12-04 04:55:00
- Above baseline: errors: baseline 3, observed 17; volume: baseline 10, observed 59; new_templates: baseline 0, observed 1
- Components: mod_jk
- Top contributing templates:
- T1 x18: `workerEnv.init() ok <*>`
- T2 x17: `mod_jk child workerEnv in error state <*>`
- T3 x24: `jk2_init() Found child <*> in scoreboard slot <*>`

```
[E1] Apache_2k.log:3  [Sun Dec 04 04:51:08 2005] [notice] jk2_init() Found child 6725 in scoreboard slot 10
[E2] Apache_2k.log:6  [Sun Dec 04 04:51:14 2005] [notice] workerEnv.init() ok /etc/httpd/conf/workers2.properties
[E3] Apache_2k.log:9  [Sun Dec 04 04:51:18 2005] [error] mod_jk child workerEnv in error state 6
```

#### 2005-12-04 06:55:00: medium (confidence 0.57), driven by volume

Signals: errors, volume; 1 window(s); IsolationForest agrees: no.

- Window: 2005-12-04 06:55:00 to 2005-12-04 07:00:00
- Above baseline: errors: baseline 3, observed 15; volume: baseline 10, observed 58
- Components: mod_jk
- Top contributing templates:
- T3 x28: `jk2_init() Found child <*> in scoreboard slot <*>`
- T2 x15: `mod_jk child workerEnv in error state <*>`
- T1 x15: `workerEnv.init() ok <*>`

```
[E4] Apache_2k.log:418  [Sun Dec 04 06:55:00 2005] [notice] jk2_init() Found child 32648 in scoreboard slot 9
[E5] Apache_2k.log:423  [Sun Dec 04 06:55:19 2005] [notice] workerEnv.init() ok /etc/httpd/conf/workers2.properties
[E6] Apache_2k.log:426  [Sun Dec 04 06:55:23 2005] [error] mod_jk child workerEnv in error state 6
```

#### 2005-12-04 06:15:00: medium (confidence 0.57), driven by volume

Signals: errors, volume; 1 window(s); IsolationForest agrees: no.

- Window: 2005-12-04 06:15:00 to 2005-12-04 06:20:00
- Above baseline: errors: baseline 3, observed 16; volume: baseline 10, observed 57
- Components: mod_jk
- Top contributing templates:
- T1 x17: `workerEnv.init() ok <*>`
- T2 x16: `mod_jk child workerEnv in error state <*>`
- T3 x24: `jk2_init() Found child <*> in scoreboard slot <*>`

```
[E7] Apache_2k.log:198  [Sun Dec 04 06:16:10 2005] [notice] jk2_init() Found child 32432 in scoreboard slot 7
[E8] Apache_2k.log:201  [Sun Dec 04 06:16:21 2005] [notice] workerEnv.init() ok /etc/httpd/conf/workers2.properties
[E9] Apache_2k.log:203  [Sun Dec 04 06:16:23 2005] [error] mod_jk child workerEnv in error state 6
```

All episodes are in `anomalies.json`.

## Strongest transient spikes (not counted as anomalies)

One window, one signal group, then back to baseline.

### 2005-12-04 06:45:00: volume/novelty change, driven by volume

- Window: 2005-12-04 06:45:00 to 2005-12-04 06:50:00
- Above baseline: errors: baseline 3, observed 8; volume: baseline 10, observed 44
- Components: mod_jk
- Top contributing templates:
- T3 x25: `jk2_init() Found child <*> in scoreboard slot <*>`
- T1 x11: `workerEnv.init() ok <*>`
- T2 x8: `mod_jk child workerEnv in error state <*>`

```
[E10] Apache_2k.log:335  [Sun Dec 04 06:45:32 2005] [notice] jk2_init() Found child 32575 in scoreboard slot 6
[E11] Apache_2k.log:340  [Sun Dec 04 06:45:50 2005] [notice] workerEnv.init() ok /etc/httpd/conf/workers2.properties
[E12] Apache_2k.log:342  [Sun Dec 04 06:45:57 2005] [error] mod_jk child workerEnv in error state 7
```

## Early warnings

0 rising-trend warning(s). Trends are tested on many windows, so some are expected by chance.

## Affected components

| component | anomaly episodes involved |
|---|---|
| mod_jk | 3 |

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

- `data/processed/Apache/events.parquet`
- `data/processed/Apache/templates.csv`
- `data/processed/Apache/windows.csv`
- `data/processed/Apache/component_windows.csv`
- `data/processed/Apache/anomalies.json`
- `data/processed/Apache/early_warnings.json`
