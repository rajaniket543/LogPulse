# Agent run trace: BGL

| # | agent | action | why | tool | seconds |
|---|---|---|---|---|---|
| 1 | Supervisor | start analysis of BGL | orchestrated with LangGraph |  | 0.0 |
| 2 | Supervisor | route to Log Ingestion and Parsing Agent | no ingestion result yet |  | 0.0 |
| 3 | Log Ingestion and Parsing Agent | reused 4,747,963 of 4,747,963 lines into 375 templates | cached artifacts cover every line and match the input files | day1.discover, day1.profile, day1.plan, day1.parse, day1.selfcheck, day1.split, day1.templates | 0.01 |
| 4 | Supervisor | route to Anomaly Detection Agent | no detection result yet |  | 0.0 |
| 5 | Anomaly Detection Agent | 407 anomalies, 380 transient spikes, 2 trend warnings; held-out window F1 0.561 | reused cached detection results | day1.metrics, day1.anomalies, day1.evaluate, day1.lifecycle, day1.summarize | 0.0 |
| 6 | Supervisor | route to Correlation and Root Cause Agent | no rootcause result yet |  | 0.0 |
| 7 | Correlation and Root Cause Agent | aggregated 5,018 window-component rows | ranking and prediction work from compact aggregates, not raw events | aggregate.aggregate | 5.6 |
| 8 | Correlation and Root Cause Agent | ranked components for 407 incidents | using only the 4 windows ending at each incident's first window | evidence_graph.rank | 1.05 |
| 9 | Correlation and Root Cause Agent | built 30 evidence graphs with cited lines | strongest incidents and every VM over a limit | evidence_graph.incident_graph | 1.77 |
| 10 | Supervisor | route to Failure Prediction Agent | no prediction result yet |  | 0.0 |
| 11 | Failure Prediction Agent | chose gradient boosting for: a labelled alert run starts within the next 6 windows | best PR-AUC on the validation 20%; labels are the target only, never features | predict.train | 0.33 |
| 12 | Failure Prediction Agent | test PR-AUC 0.357 against 0.374 for the error-threshold baseline and 0.396 for chance | scored once on the last 20% of the timeline | predict.train | 0.0 |
| 13 | Failure Prediction Agent | forecast: lowest error is last value (baseline) (test MAE 2.510); best trend method damped Holt got 16 of 202 time-to-threshold estimates right within 2 windows | method chosen on validation MAE, scored by rolling-origin backtest | forecast.run | 0.65 |
| 14 | Supervisor | route to Recommendation and Explanation Agent | no explanation result yet |  | 0.0 |
| 15 | Recommendation and Explanation Agent | verified 182 of 182 cited lines | every cited file:line must exist in the data | explain.verify | 3.09 |
| 16 | Recommendation and Explanation Agent | explained 63 predictions with why and what next | templated wording (offline) | recommend.actions | 0.0 |
| 17 | Supervisor | finish | every requested result is present |  | 0.0 |
