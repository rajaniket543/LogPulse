# LogPulse Day 1 summary

## Datasets

| dataset | lines processed / total | parse rate | time range | templates | anomalies | trend warnings | runtime | peak memory |
|---|---|---|---|---|---|---|---|---|
| Apache | 2,000 / 2,000 | 100.000% | 2005-12-04 04:45:00 to 2005-12-05 19:20:00 | 6 | 3 | 0 | 0.7 s | 305 MB |
| BGL | 4,747,963 / 4,747,963 | 100.000% | 2005-06-03 22:00:00 to 2006-01-04 17:00:00 | 375 | 407 | 2 | 256.6 s | 1,033 MB |
| HDFS_v1 | 2,000 / 2,000 | 100.000% | 2008-11-09 20:35:00 to 2008-11-11 10:25:00 | 16 | 0 | 0 | 1.0 s | 297 MB |
| Hadoop | 2,000 / 2,000 | 100.000% | 2015-10-18 18:01:47 to 2015-10-18 18:10:56 | 102 | 3 | 0 | 0.8 s | 307 MB |
| OpenStack | 207,820 / 207,820 | 100.000% | 2017-05-14 19:39:00 to 2017-05-17 12:03:00 | 40 | 0 | 2 | 25.7 s | 1,480 MB |

## OpenStack: VM-level results (primary)

343 held-out VMs, 4 labelled.

| method (VM level) | TP | FP | FN | TN | precision | recall | F1 | false positives, normal VMs in abnormal log | false positives, held-out normal VMs |
|---|---|---|---|---|---|---|---|---|---|
| window detector | 0 | 0 | 4 | 339 | n/a | 0.000 | 0.000 | 0 of 194 | 0 of 145 |
| lifecycle timing | 4 | 11 | 0 | 328 | 0.267 | 1.000 | 0.421 | 4 of 194 | 7 of 145 |
| flag every VM | 4 | 339 | 0 | 0 | 0.012 | 1.000 | 0.023 | all | all |

> Only 4 VMs are labelled, and the timing pattern was noticed by looking at labelled VMs, so this is a promising signal, not an accuracy claim.

## BGL: spike rule, k compared (held-out windows)

| k | z | min events | precision | recall | F1 | false-alarm rate | transient spikes suppressed | positive windows among them | trend warnings | alert runs warned | warnings followed |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 8 | 3 | 0.459 | 0.906 | 0.609 | 0.193 | 0 | 0 | 3 | 4 of 171 | 2 of 3 |
| 2 | 2.5 | 1 | 0.397 | 0.848 | 0.541 | 0.233 | 119 | 32 | 1 | 0 of 171 | 0 of 1 |
| 3 (used) | 2.5 | 1 | 0.424 | 0.830 | 0.561 | 0.204 | 139 | 36 | 1 | 0 of 171 | 0 of 1 |

Keeping the spike rule (k=3) changes held-out F1 by -0.048 against k=1 (0.609 to 0.561).

## Held-out results (window level)

- Apache: synthetic: burst detected, ramp no early warning
- HDFS_v1: synthetic: burst detected, ramp no early warning
- Hadoop: synthetic: burst detected, ramp no early warning
| dataset | method | precision | recall | F1 | false-alarm rate |
|---|---|---|---|---|---|
| BGL | LogPulse | 0.424 | 0.830 | 0.561 | 0.204 |
| BGL | flag everything | 0.153 | 1.000 | 0.266 | 1.000 |
| BGL | random, same flag rate | 0.153 | 0.300 | 0.203 | 0.300 |
| OpenStack | LogPulse | n/a | 0.000 | 0.000 | 0.000 |
| OpenStack | flag everything | 0.012 | 1.000 | 0.024 | 1.000 |
| OpenStack | random, same flag rate | n/a | 0.000 | 0.000 | 0.000 |

## Checkpoint

### 1. How we explored the logs

- Streamed each dataset, detected its format from content and parsed it into one event schema.
- Grouped messages into templates and counted errors, warnings, restarts, timeouts, slow requests, resource-pressure keywords and new templates per time window.
- Compared each window with a baseline learned on fit data only (median/MAD, EWMA, IsolationForest) and scored against labels on held-out data.
- All signals are log-derived proxies, not infrastructure metrics.

### 2. What key patterns we found

- **Apache**: 595 ERROR/FATAL events (29.75%); anomalies: 3 error spike
- **BGL**: 988,783 ERROR/FATAL events (20.83%); anomalies: 392 error spike, 2 resource-pressure (proxy), 13 volume/novelty change; most frequent failure template `<*> double-hummer alignment exceptions` (295,764x)
- **HDFS_v1**: 0 ERROR/FATAL events (0.00%); anomalies: none; most frequent failure template `<*>:Got exception while serving <*> to /<*>:` (80x)
- **Hadoop**: 152 ERROR/FATAL events (7.60%); anomalies: 2 error spike, 1 volume/novelty change; most frequent failure template `Failed to renew lease for [DFSClient_NONMAPREDUCE_<*>_<*>] for <*> seconds. Will retry sho` (326x)
- **OpenStack**: 12 ERROR/FATAL events (0.01%); anomalies: none; most frequent failure template `HTTP exception thrown: No instances found for any event` (2,064x)

### 3. What early signals indicate risk

- **BGL** trend warnings (held-out): 1 raised; 0 of 171 positive runs warned in advance (median lead n/a); followed 0/1 vs chance 0.65
- **OpenStack** trend warnings (held-out): 1 raised; 0 of 3 positive runs warned in advance (median lead n/a); followed 0/1 vs chance 0.05

### Candidate early signals

These are candidates, not proven prediction; prediction and validation are Day 2.

- **BGL**: job timeout, then `ciodb` exits abnormally about 3 s later. `BGL.log:4266727` "Kill job 50253 timed out" then `BGL.log:4266743` MASABNORM "ciodb exited abnormally due to signal: Aborted" (again at `BGL.log:4614546` and `BGL.log:4614559`). 19 of 306 job timeouts are followed by this within 60 s, against 0.01% for a random moment. Far too short a lead to act on.
- **BGL**: job timeouts are followed by some alert within 1 h in 73 of 306 cases (24%, against 13% for a random moment). The median gap is 4 s, so this is mostly the same incident, not advance notice.
- **OpenStack**: slow VM build. `openstack_abnormal.log:11901` claim, `openstack_abnormal.log:11983` "Took 42.81 seconds to build instance", against a limit of 22.31 s from normal VMs. All 4 listed VMs exceed it, and so do some normal VMs (see VM-level results). The limit is passed while the build is still running.
- **BGL (counter-example, not a signal)**: `BGL.log:3625565` job timeout, then 2.5 h later a kernel assertion and panic (`BGL.log:3625953`, `BGL.log:3625955`). It looks like a precursor, but only 32 of 306 job timeouts are followed by one within 3 h (10%, against 13% for a random moment).
