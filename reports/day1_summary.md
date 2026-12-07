# LogPulse Day 1 summary

## Datasets

| dataset | lines processed / total | parse rate | time range | templates | anomalies | trend warnings | runtime | peak memory |
|---|---|---|---|---|---|---|---|---|
| BGL | 4,747,963 / 4,747,963 | 100.000% | 2005-06-03 22:00:00 to 2006-01-04 17:00:00 | 375 | 407 | 2 | 177.6 s | 1,069 MB |
| OpenStack | 207,820 / 207,820 | 100.000% | 2017-05-14 19:39:00 to 2017-05-17 12:03:00 | 56 | 0 | 2 | 17.4 s | 706 MB |

## OpenStack: VM-level results (primary)

344 held-out VMs, 4 labelled.

| method (VM level) | TP | FP | FN | TN | precision | recall | F1 | false positives, normal VMs in abnormal log | false positives, held-out normal VMs |
|---|---|---|---|---|---|---|---|---|---|
| window detector | 0 | 0 | 4 | 340 | n/a | 0.000 | 0.000 | 0 of 194 | 0 of 146 |
| lifecycle timing | 4 | 11 | 0 | 329 | 0.267 | 1.000 | 0.421 | 4 of 194 | 7 of 146 |
| flag every VM | 4 | 340 | 0 | 0 | 0.012 | 1.000 | 0.023 | all | all |

> Only 4 VMs are labelled, and the timing pattern was noticed by looking at them, so this is a promising signal, not an accuracy claim.

## BGL: spike rule, k compared (held-out windows)

| k | z | min events | precision | recall | F1 | false-alarm rate | transient spikes suppressed | positive windows among them | trend warnings | alert runs warned | warnings followed |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 8 | 3 | 0.459 | 0.906 | 0.609 | 0.193 | 0 | 0 | 3 | 4 of 171 | 2 of 3 |
| 2 | 2.5 | 1 | 0.397 | 0.848 | 0.541 | 0.233 | 119 | 32 | 1 | 0 of 171 | 0 of 1 |
| 3 (used) | 2.5 | 1 | 0.424 | 0.830 | 0.561 | 0.204 | 139 | 36 | 1 | 0 of 171 | 0 of 1 |

Keeping the spike rule (k=3) changes held-out F1 by -0.048 against k=1 (0.609 to 0.561).

## Held-out results (window level)

| dataset | method | precision | recall | F1 | false-alarm rate |
|---|---|---|---|---|---|
| BGL | LogPulse | 0.424 | 0.830 | 0.561 | 0.204 |
| BGL | flag everything | 0.153 | 1.000 | 0.266 | 1.000 |
| BGL | random, same flag rate | 0.153 | 0.300 | 0.203 | 0.300 |
| OpenStack | LogPulse | n/a | 0.000 | 0.000 | 0.000 |
| OpenStack | flag everything | 0.012 | 1.000 | 0.024 | 1.000 |
| OpenStack | random, same flag rate | n/a | 0.000 | 0.000 | 0.000 |

Not analysed (no data found): HDFS_v1, HDFS_v2, HDFS_v3, Hadoop, Spark, Zookeeper, HPC, Thunderbird, Windows, Linux, Mac, Android_v1, Android_v2, HealthApp, Apache, OpenSSH, Proxifier.

## Checkpoint

### 1. How we explored the logs

- Streamed each dataset, detected its format from content and parsed it into one event schema.
- Grouped messages into templates and counted errors, warnings, restarts, timeouts, slow requests, resource-pressure keywords and new templates per time window.
- Compared each window with a baseline learned on fit data only (median/MAD, EWMA, IsolationForest) and scored against labels on held-out data.
- All signals are log-derived proxies, not infrastructure metrics.

### 2. What key patterns we found

- **BGL**: 988,783 ERROR/FATAL events (20.83%); anomalies: 392 error spike, 2 resource-pressure (proxy), 13 volume/novelty change; most frequent failure template `<*> double-hummer alignment exceptions` (295,764x)
- **OpenStack**: 196 ERROR/FATAL events (0.09%); anomalies: none; most frequent failure template `HTTP exception thrown: No instances found for any event` (2,064x)

### 3. What early signals indicate risk

- **BGL** trend warnings (held-out): 1 raised; 0 of 171 positive runs warned in advance (median lead n/a); followed 0/1 vs chance 0.65
- **OpenStack** trend warnings (held-out): 1 raised; 0 of 3 positive runs warned in advance (median lead n/a); followed 0/1 vs chance 0.05

### Candidate early signals

These are candidates, not proven prediction; prediction and validation are Day 2.

- **BGL**: job timeout, then `ciodb` exits abnormally about 3 s later. `BGL.log:4266727` "Kill job 50253 timed out" then `BGL.log:4266743` MASABNORM "ciodb exited abnormally due to signal: Aborted" (again at `BGL.log:4614546` and `BGL.log:4614559`). 19 of 306 job timeouts are followed by this within 60 s, against 0.01% for a random moment. Far too short a lead to act on.
- **BGL**: job timeouts are followed by some alert within 1 h in 73 of 306 cases (24%, against 13% for a random moment). The median gap is 4 s, so this is mostly the same incident, not advance notice.
- **OpenStack**: slow VM build. `openstack_abnormal.log:11901` claim, `openstack_abnormal.log:11983` "Took 42.81 seconds to build instance", against a limit of 22.31 s from normal VMs. All 4 listed VMs exceed it, and so do some normal VMs (see VM-level results). The limit is passed while the build is still running.
- **BGL (counter-example, not a signal)**: `BGL.log:3625565` job timeout, then 2.5 h later a kernel assertion and panic (`BGL.log:3625953`, `BGL.log:3625955`). It looks like a precursor, but only 32 of 306 job timeouts are followed by one within 3 h (10%, against 13% for a random moment).
