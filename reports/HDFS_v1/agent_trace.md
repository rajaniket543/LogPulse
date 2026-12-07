# Agent run trace: HDFS_v1

| # | agent | action | why | inputs | outputs | tool | seconds |
|---|---|---|---|---|---|---|---|
| 1 | Supervisor | start analysis of HDFS_v1 | orchestrated with LangGraph |  |  |  | 0.0 |
| 2 | Supervisor | route to Log Ingestion Agent | no ingestion result yet |  |  |  | 0.0 |
| 3 | Log Ingestion Agent | parser 'hdfs' for 1 file(s) | content match 1.00 on the first 2,000 lines, verified parser |  |  | day1.plan | 0.0 |
| 4 | Log Ingestion Agent | window 300 s | time span about 135,842 s and 2,000 lines |  |  | day1.plan | 0.0 |
| 5 | Log Ingestion Agent | detectors: robust z-score, EWMA, IsolationForest, Mann-Kendall trend | all available libraries |  |  | day1.plan | 0.0 |
| 6 | Log Ingestion Agent | latency signals off | no response times in sample lines |  |  | day1.plan | 0.0 |
| 7 | Log Ingestion Agent | synthetic failure injection | label source: none |  |  | day1.plan | 0.0 |
| 8 | Log Ingestion Agent | keep parse result | 100.00% of lines parsed with a timestamp >= 90% |  |  | day1.selfcheck | 0.0 |
| 9 | Log Ingestion Agent | all data (no held-out part) | templates, latency baselines and thresholds use only the fit part |  |  | day1.split | 0.0 |
| 10 | Log Ingestion Agent | parsed 2,000 of 2,000 lines | no usable cache, parsed from raw logs | data/raw | {"parse_rate": 1.0, "formats": ["hdfs"]} | day1.discover, day1.profile, day1.plan, day1.parse, day1.selfcheck, day1.split | 0.33 |
| 11 | Supervisor | route to Parsing and Enrichment Agent | no enrichment result yet |  |  |  | 0.0 |
| 12 | Parsing and Enrichment Agent | 16 templates; 6 services and 0 dependency links | context added to every event | events_parsed.parquet, events.parquet | {"events": 2000, "node": 0, "midplane": 0, "job_id": 0, "request_id": 0, "instance_id": 0, "version": 0} | day1.templates, enrich.run | 0.19 |
| 13 | Supervisor | route to Anomaly Detection Agent | no detection result yet |  |  |  | 0.0 |
| 14 | Anomaly Detection Agent | 454 windows of 5.0 min | 305 contain events |  |  | day1.metrics | 0.0 |
| 15 | Anomaly Detection Agent | categories: none | resource pressure before response time before error spike |  |  | day1.anomalies | 0.0 |
| 16 | Anomaly Detection Agent | 0 anomalies, 12 transient spikes, 0 trend warnings | ran the Day 1 detectors | events.parquet, templates.csv |  | day1.metrics, day1.anomalies, day1.evaluate, day1.lifecycle, day1.summarize | 1.07 |
| 17 | Supervisor | route to Root Cause Agent | no rootcause result yet |  |  |  | 0.0 |
| 18 | Root Cause Agent | aggregated 659 window-component rows | ranking and prediction work from compact aggregates, not raw events |  |  | aggregate.aggregate | 0.04 |
| 19 | Root Cause Agent | ranked components for 3 incidents | using only the 4 windows ending at each incident's first window |  |  | evidence_graph.rank | 0.01 |
| 20 | Root Cause Agent | built 3 evidence graphs with cited lines | strongest incidents and every VM over a limit |  |  | evidence_graph.incident_graph | 0.01 |
| 21 | Supervisor | route to Correlation Agent | no correlation result yet |  |  |  | 0.0 |
| 22 | Correlation Agent | 0 incident candidates, 0 with timelines | linked by ids within time gaps; routine warnings learned from training | enriched.parquet, templates.csv, windows.csv |  | correlate.correlate | 0.01 |
| 23 | Supervisor | route to Failure Prediction Agent | no prediction result yet |  |  |  | 0.0 |
| 24 | Failure Prediction Agent | no model: risk patterns only | no labels and no VM lifecycles to learn from | windows.csv, agg_components.parquet, correlations.json, rootcause.json |  |  | 0.02 |
| 25 | Failure Prediction Agent | 2 predictions ({'High': 0, 'Medium': 2, 'Low': 0}); 6 of 6 citations match their events | levels use thresholds from validation or training data only | windows.csv, agg_components.parquet, correlations.json, rootcause.json | {"High": 0, "Medium": 2, "Low": 0} | explain.check_citations | 0.01 |
| 26 | Supervisor | route to Recommendation Agent | no recommendation result yet |  |  |  | 0.0 |
| 27 | Recommendation Agent | 2 recommendations from 1 playbook rules | a rule fires only when its trigger and evidence are present; nothing is executed | predictions.json, rootcause.json, config/playbooks | {"rules": ["new-messages"]} | recommend.recommend | 0.04 |
| 28 | Supervisor | finish | every requested result is present |  |  |  | 0.0 |
