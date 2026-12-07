# LogPulse Day 1 summary

## Datasets

| dataset | lines processed / total | parse rate | time range | templates | anomalies | trend warnings | runtime | peak memory |
|---|---|---|---|---|---|---|---|---|
| BGL | 4,747,963 / 4,747,963 | 100.000% | 2005-06-03 22:00:00 to 2006-01-04 17:00:00 | 375 | 704 | 4 | 169.0 s | 1,102 MB |
| OpenStack | 207,820 / 207,820 | 100.000% | 2017-05-14 19:39:00 to 2017-05-17 12:03:00 | 56 | 0 | 2 | 17.1 s | 720 MB |

## Held-out results

| dataset | method | precision | recall | F1 | false-alarm rate |
|---|---|---|---|---|---|
| BGL | LogPulse | 0.459 | 0.906 | 0.609 | 0.193 |
| BGL | flag everything | 0.153 | 1.000 | 0.266 | 1.000 |
| BGL | random, same flag rate | 0.153 | 0.303 | 0.204 | 0.303 |
| OpenStack | LogPulse | n/a | 0.000 | 0.000 | 0.000 |
| OpenStack | flag everything | 0.018 | 1.000 | 0.036 | 1.000 |
| OpenStack | random, same flag rate | n/a | 0.000 | 0.000 | 0.000 |

Not analysed (no data found): HDFS_v1, HDFS_v2, HDFS_v3, Hadoop, Spark, Zookeeper, HPC, Thunderbird, Windows, Linux, Mac, Android_v1, Android_v2, HealthApp, Apache, OpenSSH, Proxifier.

## Checkpoint

### 1. How we explored the logs

- Streamed each dataset, detected its format from content and parsed it into one event schema.
- Grouped messages into templates and counted errors, warnings, restarts, timeouts, slow requests, resource-pressure keywords and new templates per time window.
- Compared each window with a baseline learned on fit data only (median/MAD, EWMA, IsolationForest) and scored against labels on held-out data.
- All signals are log-derived proxies, not infrastructure metrics.

### 2. What key patterns we found

- **BGL**: 988,783 ERROR/FATAL events (20.83%); anomalies: 559 error spike, 2 resource-pressure (proxy), 143 volume/novelty change; most frequent failure template `<*> double-hummer alignment exceptions` (295,764x)
- **OpenStack**: 196 ERROR/FATAL events (0.09%); anomalies: none; most frequent failure template `HTTP exception thrown: No instances found for any event` (2,064x)

### 3. What early signals indicate risk

- **BGL** trend warnings (held-out): 2 raised; 4 of 171 positive runs warned in advance (median lead 1.0 h); followed 2/2 vs chance 0.65
- **OpenStack** trend warnings (held-out): 1 raised; 0 of 3 positive runs warned in advance (median lead n/a); followed 0/1 vs chance 0.07
