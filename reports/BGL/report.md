# LogPulse Day 1 report: BGL

BGL: 4,747,963 events from 4,747,963 of 4,747,963 lines, grouped into 375 templates and 5,155 windows of 1.0 h. 407 anomaly episode(s) were detected. The most severe (critical) starts at 2005-06-14 14:00:00, driven by errors [E1] [E2] [E3]. 380 transient spike(s) returned to baseline and were not counted as anomalies. 2 rising-trend warning(s) were raised, 0 followed by an anomaly.

Scenario tags: burst, trend, root-cause, long-span

## What the system is

BlueGene/L supercomputer RAS events with alert tags.

## Coverage

| item | value |
|---|---|
| lines processed / total | 4,747,963 / 4,747,963 (100.0%) |
| events | 4,747,963 |
| parse rate | 100.00% |
| removed by cleaning | 0 empty, 0 banner |
| modified by cleaning | 12 control/ANSI, 0 whitespace |
| levels | ERROR: 131,568, FATAL: 857,215, INFO: 3,735,823, WARN: 23,357 |
| top components | KERNEL: 4,324,967, APP: 228,536, DISCOVERY: 97,172, MMCS: 88,930, HARDWARE: 5,148, MONITOR: 1,681, LINKCARD: 1,170, CMCS: 211 |
| unparseable lines | 0 (0.00%) |
| continuation lines folded | 0 |
| formats | bgl (verified) |
| timestamp sources | parsed: 4,747,963 |
| time range | 2005-06-03 22:00:00 to 2006-01-04 17:00:00 |
| windows | 5,155 of 1.0 h |
| templates | 375 (drain3) |
| components | 10 |
| labels | inline alert tag per line ('-' = non-alert) |
| runtime / peak memory | 175.4 s / 1,112 MB |

### Files

| file | lines | first event | last event |
|---|---|---|---|
| BGL.log | 4,747,963 | 2005-06-03 22:42:50 | 2006-01-04 16:00:05 |

## Event types

Counts of events by type. `resource_pressure` is a log keyword proxy for CPU/memory/disk trouble, not a measurement. No latency values, so no slow requests.

| event type | count |
|---|---|
| error | 988,783 |
| warning | 23,357 |
| restart | 4,027 |
| timeout | 21,960 |
| retry | 3,422 |
| connection_failure | 6,185 |
| slow_request | 0 |
| resource_pressure | 144 |

## Key events

Templates containing failure keywords, most frequent first.

| template | count | error share | first seen | text |
|---|---|---|---|---|
| T11 | 295,764 | 0% | 2005-06-03 23:43:07.560710 | <*> double-hummer alignment exceptions |
| T155 | 267,725 | 0% | 2005-06-22 23:14:49.101466 | <*> floating point alignment exceptions |
| T16 | 43,647 | 100% | 2005-06-04 07:24:31.560279 | ciod: LOGIN <*> failed: No such file or directory |
| T251 | 43,040 | 100% | 2005-08-13 01:16:27.218792 | ciod: Error loading <*> invalid or missing program image, Permission denied |
| T261 | 26,426 | 100% | 2005-09-01 01:41:43.225714 | Lustre mount FAILED : <*> : point <*> |
| T372 | 22,177 | 0% | 2005-12-03 19:31:07.540871 | Kernel detected <*> integer alignment exceptions (<*>) iar <*>, dear <*> (<*>) iar <*>, dear <*> (<*>) iar <*>, dear <*> |
| T125 | 18,013 | 80% | 2005-06-14 16:38:31.290819 | exception syndrome register: <*> |
| T130 | 8,102 | 76% | 2005-06-14 17:31:07.964984 | byte ordering exception.....................<*> |
| T17 | 5,983 | 100% | 2005-06-04 07:24:32.398284 | ciod: failed to read message prefix on control stream (CioStream socket to <*> |
| T230 | 5,105 | 100% | 2005-08-03 22:35:34.555500 | Lustre mount FAILED : <*> : block_id : location |

## Baselines and trends

All signals are **log-derived proxies**; no CPU, memory or request metrics are available.

| signal | median per window | first quarter mean | last quarter mean |
|---|---|---|---|
| volume | 48.000 | 2163.583 | 432.782 |
| error_rate | 0.000 | 0.087 | 0.091 |
| warn_rate | 0.000 | 0.015 | 0.008 |
| key_rate | 0.000 | 0.048 | 0.033 |
| new_templates | 0.000 | 0.164 | 0.070 |
| restarts | 0.000 | 0.801 | 0.870 |
| timeouts | 0.000 | 0.106 | 12.950 |
| retries | 0.000 | 0.041 | 0.000 |
| connection_failures | 0.000 | 0.002 | 3.564 |
| slow_requests | 0.000 | 0.000 | 0.000 |
| resource_pressure | 0.000 | 0.112 | 0.000 |

![Events over time](charts/events.png)

![Error rate with anomaly markers](charts/error_rate.png)

![New-template rate](charts/new_templates.png)

![Top templates](charts/templates.png)

![Level distribution](charts/levels.png)

## Anomalies

407 anomaly episode(s); 380 transient spike(s) not counted. Confidence is a heuristic score, not a probability.

| type | episodes |
|---|---|
| error spike | 392 |
| response-time increase | 0 |
| resource-pressure (proxy) | 2 |
| volume/novelty change | 13 |

### error spike: strongest 3 of 392

#### 2005-06-14 14:00:00: critical (confidence 0.95), driven by errors

Signals: errors, novelty, volume; 11 window(s); IsolationForest agrees: yes.

- Window: 2005-06-14 14:00:00 to 2005-06-15 01:00:00
- Above baseline: errors: baseline 0, observed 160077; key_events: baseline 0, observed 18432; error_rate: baseline 0, observed 1; key_rate: baseline 0, observed 0.115; volume: baseline 48, observed 160082; new_templates: baseline 0, observed 5
- Components: KERNEL, APP
- Top contributing templates:
- T124 x47104: `data storage interrupt`
- T127 x40960: `program interrupt: <*> <*>`
- T19 x30720: `instruction address: <*>`
- T53 x14336: `data address: <*>`
- T48 x14336: `<*>:<*> <*>:<*> <*> <*>`

```
[E1] BGL.log:473519  - 1118767111 2005.06.14 R25-M0-N3-C:J09-U11 2005-06-14-09.38.31.290820 R25-M0-N3-C:J09-U11 RAS KERNEL FATAL exception syndrome register: 0x00800000
[E2] BGL.log:579082  - 1118770267 2005.06.14 R26-M0-NB-C:J09-U11 2005-06-14-10.31.07.964984 R26-M0-NB-C:J09-U11 RAS KERNEL FATAL byte ordering exception.....................0
[E3] BGL.log:583102  - 1118770343 2005.06.14 R26-M0-NB-C:J09-U11 2005-06-14-10.32.23.138066 R26-M0-NB-C:J09-U11 RAS KERNEL FATAL program interrupt: imprecise exception......0
```

#### 2005-09-20 16:00:00: critical (confidence 0.95), driven by errors

Signals: errors, restarts, volume; 6 window(s); IsolationForest agrees: yes.

- Window: 2005-09-20 16:00:00 to 2005-09-20 22:00:00
- Above baseline: errors: baseline 0, observed 66981; warns: baseline 0, observed 129; key_events: baseline 0, observed 3488; error_rate: baseline 0, observed 0.995; warn_rate: baseline 0, observed 0.319; key_rate: baseline 0, observed 0.75; volume: baseline 48, observed 72336; restarts: baseline 0, observed 12; timeouts: baseline 0, observed 3488; retries: baseline 0, observed 393
- Components: MMCS, DISCOVERY, KERNEL, HARDWARE, BGLMASTER
- Top contributing templates:
- T231 x64848: `idoproxydb hit ASSERT condition: ASSERT <*> Source <*> Source line=<*> Function=int <*> <*>`
- T136 x3383: `Ido chip status changed: <*> ip=<*> v=<*> t=<*> status=M <*> <*> <*> <*>:<*>:<*> <*> <*>`
- T207 x3164: `Ido packet timeout`
- T118 x3078: `Node card VPD check: <*> node in processor card slot <*> do not match. VPD ecid <*>, found <*>`
- T141 x159: `While initializing <*> card iDo machine with LP of <*> caught java.io.IOException: Could not contact iDo with <*> and IP=/<*> because java.lang.RuntimeException: Communication error: (DirectIDo for Un`

```
[E4] BGL.log:3394119  - 1127233982 2005.09.20 UNKNOWN_LOCATION 2005-09-20-09.33.02.802365 UNKNOWN_LOCATION NULL DISCOVERY SEVERE While initializing service card iDo with LP of FF:F2:9F:15:1F:16:00:0D:60:EA:E0:E9 caught java.io.IOException: Could not contact iDo with LP=FF:F2:9F:15:1F:16:00:0D:60:EA:E0:E9 and IP=/10.3.1.15 because java.lang.RuntimeException: Communication error: (DirectIDo for Uninitialized DirectIDo for FF:F2:9F:15:1F:16:00:0D:60:EA:E0:E9@/10.3.1.15:0 is in state = COMMUNICATION_ERROR, sequenceNumber
[E5] BGL.log:3394120  - 1127233982 2005.09.20 UNKNOWN_LOCATION 2005-09-20-09.33.02.912681 UNKNOWN_LOCATION NULL DISCOVERY SEVERE While initializing service card iDo with LP of FF:F2:9F:15:1F:DF:00:0D:60:EA:E0:20 caught java.io.IOException: Could not contact iDo with LP=FF:F2:9F:15:1F:DF:00:0D:60:EA:E0:20 and IP=/10.3.0.187 because java.lang.RuntimeException: Communication error: (DirectIDo for Uninitialized DirectIDo for FF:F2:9F:15:1F:DF:00:0D:60:EA:E0:20@/10.3.0.187:0 is in state = COMMUNICATION_ERROR, sequenceNumb
[E6] BGL.log:3394853  - 1127240156 2005.09.20 NULL 2005-09-20-11.15.56.749636 NULL RAS MMCS ERROR Ido packet timeout
```

#### 2005-07-23 22:00:00: critical (confidence 0.70), driven by key_events

Signals: errors, volume; 4 window(s); IsolationForest agrees: no.

- Window: 2005-07-23 22:00:00 to 2005-07-24 02:00:00
- Above baseline: errors: baseline 0, observed 1; key_events: baseline 0, observed 58290; key_rate: baseline 0, observed 1; volume: baseline 48, observed 80118; timeouts: baseline 0, observed 1
- Components: KERNEL
- Top contributing templates:
- T155 x102143: `<*> floating point alignment exceptions`
- T153 x3: `Kill job <*> timed out. Block freed.`
- T2 x5: `MidplaneSwitchController performing bit sparing on <*> bit <*>`
- T5 x6: `<*> <*> <*> error(s) (dcr <*>) detected and corrected`
- T12 x13: `<*> tree receiver <*> in re-synch state event(s) (dcr <*>) detected`

```
[E7] BGL.log:2561565  - 1122156075 2005.07.23 R12-M1-NE-C:J13-U01 2005-07-23-15.01.15.132861 R12-M1-NE-C:J13-U01 RAS KERNEL INFO 1 ddr errors(s) detected and corrected on rank 0, symbol 21, bit 1
[E8] BGL.log:2561970  - 1122162033 2005.07.23 R20-M1-NE-C:J09-U11 2005-07-23-16.40.33.690843 R20-M1-NE-C:J09-U11 RAS KERNEL INFO 5 floating point alignment exceptions
[E9] BGL.log:2571845  - 1122162334 2005.07.23 - 2005-07-23-16.45.34.956926 RAS KERNEL FATAL Kill job 24440 timed out. Block freed.
```

### resource-pressure (proxy): strongest 1 of 2

#### 2005-06-23 22:00:00: critical (confidence 0.95), driven by key_events

Signals: errors, resource, volume; 4 window(s); IsolationForest agrees: yes.

- Window: 2005-06-23 22:00:00 to 2005-06-24 02:00:00
- Above baseline: errors: baseline 0, observed 24; key_events: baseline 0, observed 8192; error_rate: baseline 0, observed 0.003; key_rate: baseline 0, observed 1; volume: baseline 48, observed 8250; resource_pressure: baseline 0, observed 16
- Components: KERNEL, APP
- Top contributing templates:
- T11 x15424: `<*> double-hummer alignment exceptions`
- T154 x16: `ciod: <*> coordinate <*> exceeds physical dimension <*> at line <*> of node map file <*>`
- T145 x16: `ciod: Error creating node map from file <*> <*> <*> <*>`
- T5 x3: `<*> <*> <*> error(s) (dcr <*>) detected and corrected`
- T7 x5: `total of <*> ddr error(s) detected and corrected`

```
[E61] BGL.log:909511  - 1119564759 2005.06.23 R22-M0-N7-C:J09-U11 2005-06-23-15.12.39.123622 R22-M0-N7-C:J09-U11 RAS KERNEL INFO 12364800 double-hummer alignment exceptions
[E62] BGL.log:918749  APPALLOC 1119571430 2005.06.23 R22-M1-N8-I:J18-U11 2005-06-23-17.03.50.415263 R22-M1-N8-I:J18-U11 RAS APP FATAL ciod: Error creating node map from file /home/fgygi/qb/test/h2o/h2o512/txyz1024.map: Cannot allocate memory
[E63] BGL.log:924921  - 1119573442 2005.06.23 R22-M0-N8-I:J18-U11 2005-06-23-17.37.22.883676 R22-M0-N8-I:J18-U11 RAS APP FATAL ciod: Error loading /home/fgygi/ctools/dgemm/dgtest: invalid or missing program image, No such file or directory
```

### volume/novelty change: strongest 0 of 13

All episodes are in `anomalies.json`.

## Strongest transient spikes (not counted as anomalies)

One window, one signal group, then back to baseline.

### 2005-07-16 06:00:00: volume/novelty change, driven by volume

- Window: 2005-07-16 06:00:00 to 2005-07-16 07:00:00
- Above baseline: errors: baseline 0, observed 2; key_events: baseline 0, observed 2; volume: baseline 48, observed 68794; timeouts: baseline 0, observed 2
- Components: KERNEL
- Top contributing templates:
- T3 x68788: `generating core.<*>`
- T153 x2: `Kill job <*> timed out. Block freed.`
- T2 x4: `MidplaneSwitchController performing bit sparing on <*> bit <*>`

```
[E593] BGL.log:2244534  - 1121493778 2005.07.15 R36-M0-N7-C:J09-U11 2005-07-15-23.02.58.669078 R36-M0-N7-C:J09-U11 RAS KERNEL INFO generating core.754
[E594] BGL.log:2263323  - 1121494347 2005.07.15 - 2005-07-15-23.12.27.212489 RAS KERNEL FATAL Kill job 23177 timed out. Block freed.
[E595] BGL.log:2264619  - 1121494539 2005.07.15 R33-M1-L0-U22-C 2005-07-15-23.15.39.506582 R33-M1-L0-U22-C RAS LINKCARD INFO MidplaneSwitchController performing bit sparing on R33-M1-L0-U22-C bit 3
```

### 2005-07-17 10:00:00: volume/novelty change, driven by volume

- Window: 2005-07-17 10:00:00 to 2005-07-17 12:00:00
- Above baseline: volume: baseline 48, observed 59561
- Components: KERNEL
- Top contributing templates:
- T3 x65536: `generating core.<*>`
- T120 x1: `<*> torus <*> <*> <*> error(s) (dcr <*>) detected and corrected`
- T5 x4: `<*> <*> <*> error(s) (dcr <*>) detected and corrected`
- T12 x4: `<*> tree receiver <*> in re-synch state event(s) (dcr <*>) detected`
- T52 x6: `<*> torus receiver <*> input pipe error(s) (dcr <*>) detected and corrected`

```
[E596] BGL.log:2315000  - 1121597706 2005.07.17 R37-M1-NC-C:J02-U11 2005-07-17-03.55.06.357113 R37-M1-NC-C:J02-U11 RAS KERNEL INFO instruction cache parity error corrected
[E597] BGL.log:2315003  - 1121597820 2005.07.17 R36-M0-N7-C:J09-U11 2005-07-17-03.57.00.137506 R36-M0-N7-C:J09-U11 RAS KERNEL INFO generating core.754
[E598] BGL.log:2380539  - 1121599808 2005.07.17 R33-M0-N6-C:J13-U11 2005-07-17-04.30.08.701614 R33-M0-N6-C:J13-U11 RAS KERNEL INFO 1 ddr errors(s) detected and corrected on rank 0, symbol 33, bit 7
```

### 2005-07-27 02:00:00: volume/novelty change, driven by volume

- Window: 2005-07-27 02:00:00 to 2005-07-27 03:00:00
- Above baseline: errors: baseline 0, observed 1; key_events: baseline 0, observed 1; volume: baseline 48, observed 48112; timeouts: baseline 0, observed 1
- Components: KERNEL
- Top contributing templates:
- T3 x48097: `generating core.<*>`
- T153 x1: `Kill job <*> timed out. Block freed.`
- T2 x2: `MidplaneSwitchController performing bit sparing on <*> bit <*>`
- T5 x4: `<*> <*> <*> error(s) (dcr <*>) detected and corrected`
- T7 x2: `total of <*> ddr error(s) detected and corrected`

```
[E599] BGL.log:2738348  - 1122429738 2005.07.26 R30-M0-N7-C:J09-U01 2005-07-26-19.02.18.919157 R30-M0-N7-C:J09-U01 RAS KERNEL INFO 1 ddr errors(s) detected and corrected on rank 0, symbol 26, bit 3
[E600] BGL.log:2738349  - 1122429739 2005.07.26 R30-M0-N7-C:J09-U01 2005-07-26-19.02.19.086833 R30-M0-N7-C:J09-U01 RAS KERNEL INFO CE sym 26, at 0x07a95e80, mask 0x10
[E601] BGL.log:2785074  - 1122431765 2005.07.26 - 2005-07-26-19.36.05.450523 RAS KERNEL FATAL Kill job 24722 timed out. Block freed.
```

## Candidate early signals

These are candidates, not proven prediction; prediction and validation are Day 2.

- **BGL**: job timeout, then `ciodb` exits abnormally about 3 s later. `BGL.log:4266727` "Kill job 50253 timed out" then `BGL.log:4266743` MASABNORM "ciodb exited abnormally due to signal: Aborted" (again at `BGL.log:4614546` and `BGL.log:4614559`). 19 of 306 job timeouts are followed by this within 60 s, against 0.01% for a random moment. Far too short a lead to act on.
- **BGL**: job timeouts are followed by some alert within 1 h in 73 of 306 cases (24%, against 13% for a random moment). The median gap is 4 s, so this is mostly the same incident, not advance notice.
- **BGL (counter-example, not a signal)**: `BGL.log:3625565` job timeout, then 2.5 h later a kernel assertion and panic (`BGL.log:3625953`, `BGL.log:3625955`). It looks like a precursor, but only 32 of 306 job timeouts are followed by one within 3 h (10%, against 13% for a random moment).

## Early warnings

2 rising-trend warning(s). Trends are tested on many windows, so some are expected by chance.

### W1: rising restarts (no anomaly followed)

- Window: 2005-08-11 06:00:00 to 2005-08-11 18:00:00
- Above baseline: errors: baseline 0, observed 100; warns: baseline 0, observed 65; key_events: baseline 0, observed 4; error_rate: baseline 0, observed 0.271; warn_rate: baseline 0, observed 0.176; key_rate: baseline 0, observed 0.011; volume: baseline 48, observed 1114; restarts: baseline 0, observed 8
- Components: DISCOVERY, HARDWARE
- Top contributing templates:
- T6 x1962: `CE sym <*>, at <*>, mask <*>`
- T4 x472: `<*> ddr errors(s) detected and corrected on rank <*>, symbol <*>, bit <*>`
- T7 x444: `total of <*> ddr error(s) detected and corrected`
- T118 x196: `Node card VPD check: <*> node in processor card slot <*> do not match. VPD ecid <*>, found <*>`
- T117 x49: `Node card status: no ALERTs are active. Clock Mode is Low. Clock Select is Midplane. Phy JTAG Reset is asserted. ASIC JTAG Reset is <*> <*> <*> <*> <*> <*> <*> <*> <*> <*> <*> <*> <*> <*> <*> <*> <*> `

```
[E623] BGL.log:3012712  - 1123776356 2005.08.11 R72-M1-NC 2005-08-11-09.05.56.070685 R72-M1-NC NULL HARDWARE SEVERE NodeCard power module U70 is not accessible
[E624] BGL.log:3012726  - 1123778644 2005.08.11 R72-M1 2005-08-11-09.44.04.990598 R72-M1 NULL HARDWARE WARNING EndServiceAction is restarting the NodeCards in midplane R72-M1 as part of Service Action 361
[E625] BGL.log:3012735  - 1123778752 2005.08.11 R72-M1-N8 2005-08-11-09.45.52.764833 R72-M1-N8 NULL DISCOVERY SEVERE Can not get assembly information for node card
```

### W2: rising key_events (no anomaly followed)

- Window: 2005-12-04 10:00:00 to 2005-12-04 22:00:00
- Above baseline: errors: baseline 0, observed 1326; warns: baseline 0, observed 34; key_events: baseline 0, observed 515; error_rate: baseline 0, observed 1; warn_rate: baseline 0, observed 0.023; key_rate: baseline 0, observed 1; volume: baseline 48, observed 2221; restarts: baseline 0, observed 24; timeouts: baseline 0, observed 7
- Components: KERNEL, APP, DISCOVERY, HARDWARE, MMCS
- Top contributing templates:
- T6 x4091: `CE sym <*>, at <*>, mask <*>`
- T230 x881: `Lustre mount FAILED : <*> : block_id : location`
- T291 x473: `total of <*> ddr error(s) detected and corrected over <*> seconds`
- T290 x473: `<*> ddr error(s) detected and corrected on rank <*>, symbol <*> over <*> seconds`
- T322 x256: `<*> ffffffff ffffffff ffffffff`

```
[E626] BGL.log:4614546  - 1133715825 2005.12.04 - 2005-12-04-09.03.45.390472 RAS KERNEL FATAL Kill job 55189 timed out. Block freed.
[E627] BGL.log:4614559  MASABNORM 1133715827 2005.12.04 NULL 2005-12-04-09.03.47.275172 NULL RAS BGLMASTER FAILURE ciodb exited abnormally due to signal: Aborted
[E628] BGL.log:4615420  - 1133721080 2005.12.04 R71-M0-N4-C:J14-U01 2005-12-04-10.31.20.478286 R71-M0-N4-C:J14-U01 RAS KERNEL FATAL memory manager refresh counter timeout...........0
```

## Affected components

| component | anomaly episodes involved |
|---|---|
| KERNEL | 161 |
| APP | 146 |
| HARDWARE | 44 |
| DISCOVERY | 40 |
| MMCS | 33 |
| BGLMASTER | 20 |
| LINKCARD | 7 |
| MONITOR | 4 |
| SERV_NET | 1 |

## Validation (window level)

Split: fit and tune before 2005-10-10 18:41:11 (first 60% of the timeline), test from then on.

2,165 fit windows; 1,454 test windows, 223 positive. thresholds tuned on fit data (fit F1 0.585): z>2.5, k=3, min events 1.

| method (held-out windows) | precision | recall | F1 | false-alarm rate |
|---|---|---|---|---|
| LogPulse | 0.424 | 0.830 | 0.561 | 0.204 |
| flag everything | 0.153 | 1.000 | 0.266 | 1.000 |
| random, same flag rate | 0.153 | 0.300 | 0.203 | 0.300 |

Confusion: TP 185, FP 251, FN 38, TN 980. Baseline rows are expected values.

Recall by how many positive lines a window holds: 1-2 positive lines: 64/86; 3 or more: 121/137.

Detection (z-score/EWMA): 135 of 171 runs of positive windows were flagged, median delay 0 window(s).

Trend-based early warning (separate from detection): 1 warnings in the test part; 0 of 171 positive runs had one in the 12.0 h before (median lead n/a). 0 warnings were followed by a positive window; a randomly placed warning would be with probability 0.65.

### Spike-versus-anomaly rule: k compared on the same held-out data

| k | z | min events | precision | recall | F1 | false-alarm rate | transient spikes suppressed | positive windows among them | trend warnings | alert runs warned | warnings followed |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 8 | 3 | 0.459 | 0.906 | 0.609 | 0.193 | 0 | 0 | 3 | 4 of 171 | 2 of 3 |
| 2 | 2.5 | 1 | 0.397 | 0.848 | 0.541 | 0.233 | 119 | 32 | 1 | 0 of 171 | 0 of 1 |
| 3 (used) | 2.5 | 1 | 0.424 | 0.830 | 0.561 | 0.204 | 139 | 36 | 1 | 0 of 171 | 0 of 1 |

Keeping the spike rule (k=3) changes held-out F1 by -0.048 against k=1 (0.609 to 0.561).

inline alert tag per line ('-' = non-alert)

## Limitations

- Signals are derived from logs only; there are no CPU, memory or traffic metrics. 'Resource pressure' is a keyword proxy.
- An episode is classified after it ends or persists, so detection is not instantaneous.
- Tuning is limited to k of 2 or 3 to keep the spike-versus-anomaly rule; see the comparison with k=1 for what that costs.
- BGL labels are per-line alert tags; a window counts as positive if it holds any alert line.
- No latency values were parsed.

## Inputs for Day 2

- `data/processed/BGL/events.parquet`
- `data/processed/BGL/templates.csv`
- `data/processed/BGL/windows.csv`
- `data/processed/BGL/component_windows.csv`
- `data/processed/BGL/anomalies.json`
- `data/processed/BGL/early_warnings.json`
