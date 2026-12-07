# Agent trace: BGL

| # | step | decision | reason |
|---|---|---|---|
| 1 | plan | parser 'bgl' for 1 file(s) | content match 1.00 on the first 2,000 lines, verified parser |
| 2 | plan | window 3600 s | dataset default, fixed before evaluation |
| 3 | plan | detectors: robust z-score, EWMA, IsolationForest, Mann-Kendall trend | all available libraries |
| 4 | plan | latency signals off | no response times in sample lines |
| 5 | plan | labelled evaluation on held-out data | inline alert tags |
| 6 | selfcheck | keep parse result | 100.00% of lines parsed with a timestamp >= 90% |
| 7 | split | fit and tune before 2005-10-10 18:41:11 (first 60% of the timeline), test from then on | templates, latency baselines and thresholds use only the fit part |
| 8 | metrics | 5,155 windows of 1.0 h | 3,619 contain events |
| 9 | anomalies | z>2.5, k=3, min events 1 | tuned on fit windows only (fit F1 0.59); k limited to 2 or 3 so one-off spikes stay separate |
| 10 | anomalies | categories: 392 x error spike, 13 x volume/novelty change, 2 x resource-pressure (proxy) | resource pressure before response time before error spike |
| 11 | evaluate | k=1: held-out F1 0.609, 0 spikes suppressed | comparison only; the choice was made on fit data |
| 12 | evaluate | k=2: held-out F1 0.541, 119 spikes suppressed | comparison only; the choice was made on fit data |
| 13 | evaluate | k=3: held-out F1 0.561, 139 spikes suppressed | comparison only; the choice was made on fit data |
