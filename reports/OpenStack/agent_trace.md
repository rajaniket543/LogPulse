# Agent run trace: OpenStack

| # | agent | action | why | inputs | outputs | tool | seconds |
|---|---|---|---|---|---|---|---|
| 1 | Supervisor | start analysis of OpenStack | orchestrated with LangGraph |  |  |  | 0.0 |
| 2 | Supervisor | route to Log Ingestion Agent | no ingestion result yet |  |  |  | 0.0 |
| 3 | Log Ingestion Agent | parser 'openstack' for 3 file(s) | content match 1.00 on the first 2,000 lines, verified parser |  |  | day1.plan | 0.0 |
| 4 | Log Ingestion Agent | window 60 s | dataset default, fixed before evaluation |  |  | day1.plan | 0.0 |
| 5 | Log Ingestion Agent | detectors: robust z-score, EWMA, IsolationForest, Mann-Kendall trend | all available libraries |  |  | day1.plan | 0.0 |
| 6 | Log Ingestion Agent | latency signals on | response times found in sample lines |  |  | day1.plan | 0.0 |
| 7 | Log Ingestion Agent | labelled evaluation on held-out data | label source: openstack_instance |  |  | day1.plan | 0.0 |
| 8 | Log Ingestion Agent | keep parse result | 100.00% of lines parsed with a timestamp >= 90% |  |  | day1.selfcheck | 0.0 |
| 9 | Log Ingestion Agent | fit on openstack_normal1.log, openstack_normal2.log before 2017-05-17 04:44:14; test on openstack_abnormal.log plus openstack_normal2.log from 2017-05-17 04:44:14 | templates, latency baselines and thresholds use only the fit part |  |  | day1.split | 0.0 |
| 10 | Log Ingestion Agent | parsed 207,820 of 207,820 lines | no usable cache, parsed from raw logs | data/raw | {"parse_rate": 1.0, "formats": ["openstack"]} | day1.discover, day1.profile, day1.plan, day1.parse, day1.selfcheck, day1.split | 10.83 |
| 11 | Supervisor | route to Parsing and Enrichment Agent | no enrichment result yet |  |  |  | 0.0 |
| 12 | Parsing and Enrichment Agent | 40 templates; 3 services and 2 dependency links | context added to every event | events_parsed.parquet, events.parquet | {"events": 207636, "node": 0, "midplane": 0, "job_id": 0, "request_id": 192174, "instance_id": 55683, "version": 0} | day1.templates, enrich.run | 13.32 |
| 13 | Supervisor | route to Anomaly Detection Agent | no detection result yet |  |  |  | 0.0 |
| 14 | Anomaly Detection Agent | 3,864 windows of 1.0 min | 1,772 contain events |  |  | day1.metrics | 0.0 |
| 15 | Anomaly Detection Agent | z>3.5, k=3, min events 3 | defaults: the fit data has no positive labels to tune on |  |  | day1.anomalies | 0.0 |
| 16 | Anomaly Detection Agent | categories: none | resource pressure before response time before error spike |  |  | day1.anomalies | 0.0 |
| 17 | Anomaly Detection Agent | limits (p99): build 22.3 s, running 8.4 s, delete 1.7 s, total 31.6 s | learned from normal fit VMs only |  |  | day1.lifecycle | 0.0 |
| 18 | Anomaly Detection Agent | VM level, window detector: TP 0, FP 0, FN 4, TN 339 | 343 held-out VMs, 4 labelled |  |  | day1.lifecycle | 0.0 |
| 19 | Anomaly Detection Agent | VM level, lifecycle timing: TP 4, FP 11, FN 0, TN 328 | 343 held-out VMs, 4 labelled |  |  | day1.lifecycle | 0.0 |
| 20 | Anomaly Detection Agent | 0 anomalies, 5 transient spikes, 2 trend warnings; held-out window F1 0.000; VM lifecycle timing TP 4 FP 11 FN 0 | ran the Day 1 detectors | events.parquet, templates.csv |  | day1.metrics, day1.anomalies, day1.evaluate, day1.lifecycle, day1.summarize | 2.16 |
| 21 | Supervisor | route to Root Cause Agent | no rootcause result yet |  |  |  | 0.0 |
| 22 | Root Cause Agent | aggregated 4,137 window-component rows | ranking and prediction work from compact aggregates, not raw events |  |  | aggregate.aggregate | 0.6 |
| 23 | Root Cause Agent | ranked components for 3 incidents | using only the 4 windows ending at each incident's first window |  |  | evidence_graph.rank | 0.01 |
| 24 | Root Cause Agent | slowest step of the listed VMs: {'image to hypervisor start': 4} | compared each lifecycle step with normal fit VMs |  |  | evidence_graph.rank_vm | 0.46 |
| 25 | Root Cause Agent | built 18 evidence graphs with cited lines | strongest incidents and every VM over a limit |  |  | evidence_graph.incident_graph | 0.0 |
| 26 | Supervisor | route to Correlation Agent | no correlation result yet |  |  |  | 0.0 |
| 27 | Correlation Agent | 81 incident candidates, 81 with timelines | linked by ids within time gaps; routine warnings learned from training | enriched.parquet, templates.csv, windows.csv | {"purity": 0.9642857142857143, "time_only_purity": 0.006367616123713685} | correlate.correlate | 1.25 |
| 28 | Supervisor | route to Failure Prediction Agent | no prediction result yet |  |  |  | 0.0 |
| 29 | Failure Prediction Agent | in-progress alarm: 9 of 13 alarms ended over the limit, median lead 12.4 s | limits and survival curve learned from normal fit VMs only | windows.csv, agg_components.parquet, correlations.json, rootcause.json |  | vmrisk.run | 0.07 |
| 30 | Failure Prediction Agent | against the 4 listed VMs: TP 4, FP 9, FN 0 | Only 4 VMs are labelled, and the timing pattern was noticed by looking at labelled VMs, so this is a promising signal, not an accuracy claim. | windows.csv, agg_components.parquet, correlations.json, rootcause.json |  | vmrisk.run | 0.0 |
| 31 | Failure Prediction Agent | 13 predictions ({'High': 5, 'Medium': 8, 'Low': 0}); 26 of 26 citations match their events | levels use thresholds from validation or training data only | windows.csv, agg_components.parquet, correlations.json, rootcause.json | {"High": 5, "Medium": 8, "Low": 0} | explain.check_citations | 0.11 |
| 32 | Supervisor | route to Recommendation Agent | no recommendation result yet |  |  |  | 0.0 |
| 33 | Recommendation Agent | 13 recommendations from 1 playbook rules | a rule fires only when its trigger and evidence are present; nothing is executed | predictions.json, rootcause.json, config/playbooks | {"rules": ["os-build-stalled-spawn"]} | recommend.recommend | 0.0 |
| 34 | Supervisor | finish | every requested result is present |  |  |  | 0.0 |
