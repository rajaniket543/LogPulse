# LogPulse Day 1 report: BGL

BGL: 4,747,963 events from 4,747,963 of 4,747,963 lines, grouped into 375 templates and 5,155 windows of 1.0 h. 704 anomaly episode(s) were detected. The most severe (critical) starts at 2005-06-14 14:00:00, driven by errors [E1] [E2] [E3]. 0 transient spike(s) returned to baseline and were not counted as anomalies. 4 rising-trend warning(s) were raised, 2 followed by an anomaly (for example [E595]).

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
| runtime / peak memory | 169.0 s / 1,102 MB |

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

704 anomaly episode(s); 0 transient spike(s) not counted. Confidence is a heuristic score, not a probability.

| type | episodes |
|---|---|
| error spike | 559 |
| response-time increase | 0 |
| resource-pressure (proxy) | 2 |
| volume/novelty change | 143 |

### error spike: strongest 3 of 559

#### 2005-06-14 14:00:00: critical (confidence 0.95), driven by errors

Signals: errors, novelty, volume; 6 window(s); IsolationForest agrees: yes.

- Window: 2005-06-14 14:00:00 to 2005-06-14 20:00:00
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

#### 2005-09-20 16:00:00: critical (confidence 0.85), driven by errors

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

#### 2005-07-23 23:00:00: critical (confidence 0.70), driven by key_events

Signals: errors, volume; 3 window(s); IsolationForest agrees: no.

- Window: 2005-07-23 23:00:00 to 2005-07-24 02:00:00
- Above baseline: errors: baseline 0, observed 1; key_events: baseline 0, observed 58290; key_rate: baseline 0, observed 1; volume: baseline 48, observed 80118; timeouts: baseline 0, observed 1
- Components: KERNEL
- Top contributing templates:
- T155 x102143: `<*> floating point alignment exceptions`
- T153 x3: `Kill job <*> timed out. Block freed.`
- T2 x5: `MidplaneSwitchController performing bit sparing on <*> bit <*>`
- T5 x2: `<*> <*> <*> error(s) (dcr <*>) detected and corrected`
- T12 x11: `<*> tree receiver <*> in re-synch state event(s) (dcr <*>) detected`

```
[E7] BGL.log:2561836  - 1122160156 2005.07.23 R37-M1-NC-C:J02-U11 2005-07-23-16.09.16.542962 R37-M1-NC-C:J02-U11 RAS KERNEL INFO instruction cache parity error corrected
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

### volume/novelty change: strongest 3 of 143

#### 2005-07-16 06:00:00: critical (confidence 0.55), driven by volume

Signals: volume; 1 window(s); IsolationForest agrees: no.

- Window: 2005-07-16 06:00:00 to 2005-07-16 07:00:00
- Above baseline: errors: baseline 0, observed 2; key_events: baseline 0, observed 2; volume: baseline 48, observed 68794; timeouts: baseline 0, observed 2
- Components: KERNEL
- Top contributing templates:
- T3 x68788: `generating core.<*>`
- T153 x2: `Kill job <*> timed out. Block freed.`
- T2 x4: `MidplaneSwitchController performing bit sparing on <*> bit <*>`

```
[E408] BGL.log:2244534  - 1121493778 2005.07.15 R36-M0-N7-C:J09-U11 2005-07-15-23.02.58.669078 R36-M0-N7-C:J09-U11 RAS KERNEL INFO generating core.754
[E409] BGL.log:2263323  - 1121494347 2005.07.15 - 2005-07-15-23.12.27.212489 RAS KERNEL FATAL Kill job 23177 timed out. Block freed.
[E410] BGL.log:2264619  - 1121494539 2005.07.15 R33-M1-L0-U22-C 2005-07-15-23.15.39.506582 R33-M1-L0-U22-C RAS LINKCARD INFO MidplaneSwitchController performing bit sparing on R33-M1-L0-U22-C bit 3
```

#### 2005-07-17 10:00:00: critical (confidence 0.55), driven by volume

Signals: volume; 2 window(s); IsolationForest agrees: no.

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
[E444] BGL.log:2315000  - 1121597706 2005.07.17 R37-M1-NC-C:J02-U11 2005-07-17-03.55.06.357113 R37-M1-NC-C:J02-U11 RAS KERNEL INFO instruction cache parity error corrected
[E445] BGL.log:2315003  - 1121597820 2005.07.17 R36-M0-N7-C:J09-U11 2005-07-17-03.57.00.137506 R36-M0-N7-C:J09-U11 RAS KERNEL INFO generating core.754
[E446] BGL.log:2380539  - 1121599808 2005.07.17 R33-M0-N6-C:J13-U11 2005-07-17-04.30.08.701614 R33-M0-N6-C:J13-U11 RAS KERNEL INFO 1 ddr errors(s) detected and corrected on rank 0, symbol 33, bit 7
```

#### 2005-07-28 18:00:00: critical (confidence 0.55), driven by volume

Signals: volume; 3 window(s); IsolationForest agrees: no.

- Window: 2005-07-28 18:00:00 to 2005-07-28 21:00:00
- Above baseline: errors: baseline 0, observed 3; key_events: baseline 0, observed 3; volume: baseline 48, observed 52419; timeouts: baseline 0, observed 3
- Components: KERNEL
- Top contributing templates:
- T3 x115742: `generating core.<*>`
- T153 x5: `Kill job <*> timed out. Block freed.`
- T2 x9: `MidplaneSwitchController performing bit sparing on <*> bit <*>`
- T8 x1: `ddr: activating redundant bit steering: rank=<*> symbol=<*>`
- T5 x6: `<*> <*> <*> error(s) (dcr <*>) detected and corrected`

```
[E475] BGL.log:2791774  - 1122573734 2005.07.28 R27-M1-L3-U18-C 2005-07-28-11.02.14.110053 R27-M1-L3-U18-C RAS LINKCARD INFO MidplaneSwitchController performing bit sparing on R27-M1-L3-U18-C bit 3
[E476] BGL.log:2791775  - 1122574001 2005.07.28 R35-M0-N0-C:J07-U01 2005-07-28-11.06.41.850031 R35-M0-N0-C:J07-U01 RAS KERNEL INFO 1 ddr errors(s) detected and corrected on rank 0, symbol 12, bit 7
[E477] BGL.log:2836111  - 1122577195 2005.07.28 - 2005-07-28-11.59.55.425370 RAS KERNEL FATAL Kill job 24878 timed out. Block freed.
```

All episodes are in `anomalies.json`.

## Early warnings

4 rising-trend warning(s). Trends are tested on many windows, so some are expected by chance.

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
[E592] BGL.log:3012712  - 1123776356 2005.08.11 R72-M1-NC 2005-08-11-09.05.56.070685 R72-M1-NC NULL HARDWARE SEVERE NodeCard power module U70 is not accessible
[E593] BGL.log:3012726  - 1123778644 2005.08.11 R72-M1 2005-08-11-09.44.04.990598 R72-M1 NULL HARDWARE WARNING EndServiceAction is restarting the NodeCards in midplane R72-M1 as part of Service Action 361
[E594] BGL.log:3012735  - 1123778752 2005.08.11 R72-M1-N8 2005-08-11-09.45.52.764833 R72-M1-N8 NULL DISCOVERY SEVERE Can not get assembly information for node card
```

### W2: rising errors (lead time to next anomaly: 0 s)

- Window: 2005-10-19 07:00:00 to 2005-10-19 19:00:00
- Above baseline: errors: baseline 0, observed 48; key_events: baseline 0, observed 4; error_rate: baseline 0, observed 0.857; key_rate: baseline 0, observed 0.2; volume: baseline 48, observed 329; new_templates: baseline 0, observed 2; restarts: baseline 0, observed 48; timeouts: baseline 0, observed 2
- Components: KERNEL
- Top contributing templates:
- T6 x410: `CE sym <*>, at <*>, mask <*>`
- T4 x118: `<*> ddr errors(s) detected and corrected on rank <*>, symbol <*>, bit <*>`
- T7 x114: `total of <*> ddr error(s) detected and corrected`
- T12 x57: `<*> tree receiver <*> in re-synch state event(s) (dcr <*>) detected`
- T108 x51: `<*> <*>`

```
[E595] BGL.log:3625565  - 1129724282 2005.10.19 - 2005-10-19-05.18.02.682517 RAS KERNEL FATAL Kill job 47185 timed out. Block freed.
[E596] BGL.log:3625953  KERNRTSA 1129733408 2005.10.19 R02-M1-N6-C:J12-U01 2005-10-19-07.50.08.787199 R02-M1-N6-C:J12-U01 RAS KERNEL FATAL rts assertion failed: `personality->version == BGLPERSONALITY_VERSION' in `void start()' at start.cc:131
[E597] BGL.log:3625955  KERNRTSP 1129733409 2005.10.19 R02-M1-N6-C:J12-U01 2005-10-19-07.50.09.839636 R02-M1-N6-C:J12-U01 RAS KERNEL FATAL rts panic! - stopping execution
```

### W3: rising key_events (lead time to next anomaly: 0 s)

- Window: 2005-11-22 12:00:00 to 2005-11-23 00:00:00
- Above baseline: errors: baseline 0, observed 128; key_events: baseline 0, observed 19; error_rate: baseline 0, observed 0.276; key_rate: baseline 0, observed 0.013; volume: baseline 48, observed 1459; new_templates: baseline 0, observed 14; restarts: baseline 0, observed 3; timeouts: baseline 0, observed 1
- Components: KERNEL, APP, MMCS, BGLMASTER
- Top contributing templates:
- T323 x4053: `ciod: Received signal <*>, code=<*>, errno=<*>, address=<*>`
- T6 x2119: `CE sym <*>, at <*>, mask <*>`
- T287 x489: `critical input interrupt (unit=<*> bit=<*>): warning for <*> <*> wire, suppressing further interrupts of same type`
- T291 x269: `total of <*> ddr error(s) detected and corrected over <*> seconds`
- T290 x269: `<*> ddr error(s) detected and corrected on rank <*>, symbol <*> over <*> seconds`

```
[E598] BGL.log:4266727  - 1132694792 2005.11.22 - 2005-11-22-13.26.32.687911 RAS KERNEL FATAL Kill job 50253 timed out. Block freed.
[E599] BGL.log:4266743  MASABNORM 1132694795 2005.11.22 NULL 2005-11-22-13.26.35.068359 NULL RAS BGLMASTER FAILURE ciodb exited abnormally due to signal: Aborted
[E600] BGL.log:4267384  - 1132699963 2005.11.22 R02-M0-N6-C:J16-U01 2005-11-22-14.52.43.840443 R02-M0-N6-C:J16-U01 RAS KERNEL FATAL Exception Syndrome Register: 0x00800000
```

### W4: rising key_events (no anomaly followed)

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
[E601] BGL.log:4614546  - 1133715825 2005.12.04 - 2005-12-04-09.03.45.390472 RAS KERNEL FATAL Kill job 55189 timed out. Block freed.
[E602] BGL.log:4614559  MASABNORM 1133715827 2005.12.04 NULL 2005-12-04-09.03.47.275172 NULL RAS BGLMASTER FAILURE ciodb exited abnormally due to signal: Aborted
[E603] BGL.log:4615420  - 1133721080 2005.12.04 R71-M0-N4-C:J14-U01 2005-12-04-10.31.20.478286 R71-M0-N4-C:J14-U01 RAS KERNEL FATAL memory manager refresh counter timeout...........0
```

## Affected components

| component | anomaly episodes involved |
|---|---|
| KERNEL | 156 |
| APP | 144 |
| HARDWARE | 39 |
| DISCOVERY | 36 |
| MMCS | 28 |
| BGLMASTER | 17 |
| LINKCARD | 7 |
| MONITOR | 4 |
| SERV_NET | 1 |

## Validation

Split: fit and tune before 2005-10-10 18:41:11 (first 60% of the timeline), test from then on.

2,165 fit windows; 1,454 test windows, 223 positive. thresholds tuned on fit data (fit F1 0.647): z>8, k=1, min events 3.

| method (held-out) | precision | recall | F1 | false-alarm rate |
|---|---|---|---|---|
| LogPulse | 0.459 | 0.906 | 0.609 | 0.193 |
| flag everything | 0.153 | 1.000 | 0.266 | 1.000 |
| random, same flag rate | 0.153 | 0.303 | 0.204 | 0.303 |

Confusion: TP 202, FP 238, FN 21, TN 993. Baseline rows are expected values.

Recall by how many positive lines a window holds: 1-2 positive lines: 70/86; 3 or more: 132/137.

Detection (z-score/EWMA): 158 of 171 runs of positive windows were flagged, median delay 0 window(s).

Trend-based early warning (separate from detection): 2 warnings in the test part; 4 of 171 positive runs had one in the 12.0 h before (median lead 1.0 h). 2 warnings were followed by a positive window; a randomly placed warning would be with probability 0.65.

inline alert tag per line ('-' = non-alert)

## Limitations

- Signals are derived from logs only; there are no CPU, memory or traffic metrics. 'Resource pressure' is a keyword proxy.
- An episode is classified after it ends or persists, so detection is not instantaneous.
- Tuning chose k=1, so every flagged window counts as an anomaly: the spike-versus-anomaly rule is effectively off for this dataset.
- BGL labels are per-line alert tags; a window counts as positive if it holds any alert line.
- No latency values were parsed.

## Inputs for Day 2

- `data/processed/BGL/events.parquet`
- `data/processed/BGL/templates.csv`
- `data/processed/BGL/windows.csv`
- `data/processed/BGL/component_windows.csv`
- `data/processed/BGL/anomalies.json`
- `data/processed/BGL/early_warnings.json`
