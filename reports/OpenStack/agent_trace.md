# Agent run trace: OpenStack

| # | agent | action | why | tool | seconds |
|---|---|---|---|---|---|
| 1 | Supervisor | start analysis of OpenStack | orchestrated with LangGraph |  | 0.0 |
| 2 | Supervisor | route to Log Ingestion and Parsing Agent | no ingestion result yet |  | 0.0 |
| 3 | Log Ingestion and Parsing Agent | reused 207,820 of 207,820 lines into 56 templates | cached artifacts cover every line and match the input files | day1.discover, day1.profile, day1.plan, day1.parse, day1.selfcheck, day1.split, day1.templates | 0.0 |
| 4 | Supervisor | route to Anomaly Detection Agent | no detection result yet |  | 0.0 |
| 5 | Anomaly Detection Agent | 0 anomalies, 13 transient spikes, 2 trend warnings; held-out window F1 0.000; VM lifecycle timing TP 4 FP 11 FN 0 | reused cached detection results | day1.metrics, day1.anomalies, day1.evaluate, day1.lifecycle, day1.summarize | 0.0 |
| 6 | Supervisor | route to Correlation and Root Cause Agent | no rootcause result yet |  | 0.0 |
| 7 | Correlation and Root Cause Agent | aggregated 4,137 window-component rows | ranking and prediction work from compact aggregates, not raw events | aggregate.aggregate | 0.31 |
| 8 | Correlation and Root Cause Agent | ranked components for 3 incidents | using only the 4 windows ending at each incident's first window | evidence_graph.rank | 0.01 |
| 9 | Correlation and Root Cause Agent | slowest step of the listed VMs: {'image to hypervisor start': 4} | compared each lifecycle step with normal fit VMs | evidence_graph.rank_vm | 0.38 |
| 10 | Correlation and Root Cause Agent | built 18 evidence graphs with cited lines | strongest incidents and every VM over a limit | evidence_graph.incident_graph | 0.0 |
| 11 | Supervisor | route to Failure Prediction Agent | no prediction result yet |  | 0.0 |
| 12 | Failure Prediction Agent | in-progress alarm: 9 of 13 alarms ended over the limit, median lead 12.4 s | limits and survival curve learned from normal fit VMs only | vmrisk.run | 0.03 |
| 13 | Failure Prediction Agent | against the 4 listed VMs: TP 4, FP 9, FN 0 | Only 4 VMs are labelled, and the timing pattern was noticed by looking at labelled VMs, so this is a promising signal, not an accuracy claim. | vmrisk.run | 0.0 |
| 14 | Supervisor | route to Recommendation and Explanation Agent | no explanation result yet |  | 0.0 |
| 15 | Recommendation and Explanation Agent | verified 26 of 26 cited lines | every cited file:line must exist in the data | explain.verify | 0.08 |
| 16 | Recommendation and Explanation Agent | explained 13 predictions with why and what next | templated wording (offline) | recommend.actions | 0.0 |
| 17 | Supervisor | finish | every requested result is present |  | 0.0 |
