# Agent trace: OpenStack

| # | step | decision | reason |
|---|---|---|---|
| 1 | plan | parser 'openstack' for 3 file(s) | content match 1.00 on the first 2,000 lines, verified parser |
| 2 | plan | window 60 s | dataset default, fixed before evaluation |
| 3 | plan | detectors: robust z-score, EWMA, IsolationForest, Mann-Kendall trend | all available libraries |
| 4 | plan | latency signals on | response times found in sample lines |
| 5 | plan | labelled evaluation on held-out data | label source: openstack_instance |
| 6 | selfcheck | keep parse result | 100.00% of lines parsed with a timestamp >= 90% |
| 7 | split | fit on openstack_normal1.log, openstack_normal2.log before 2017-05-17 04:44:07; test on openstack_abnormal.log plus openstack_normal2.log from 2017-05-17 04:44:07 | templates, latency baselines and thresholds use only the fit part |
| 8 | metrics | 3,864 windows of 1.0 min | 1,772 contain events |
| 9 | anomalies | z>3.5, k=3, min events 3 | defaults: the fit data has no positive labels to tune on |
| 10 | anomalies | categories: none | resource pressure before response time before error spike |
| 11 | lifecycle | limits (p99): build 22.3 s, running 8.4 s, delete 1.7 s, total 31.6 s | learned from normal fit VMs only |
| 12 | lifecycle | VM level, window detector: TP 0, FP 0, FN 4, TN 340 | 344 held-out VMs, 4 labelled |
| 13 | lifecycle | VM level, lifecycle timing: TP 4, FP 11, FN 0, TN 329 | 344 held-out VMs, 4 labelled |
