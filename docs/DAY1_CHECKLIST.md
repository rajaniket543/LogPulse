# Day 1 checklist

Done = run on the full OpenStack and BGL data.

| item | status | proof | sample of real output |
|---|---|---|---|
| (1) Ingest & Explore Log Data | Done | `make verify`, `make day1`; viewer *Ingest and Explore* | `BGL found BGL.log 743,185,031 bytes 4,747,963 lines bgl (1.00)` |
| (2) Parse & Structure Logs | Done | `data/processed/<Name>/events.parquet`; [FORMATS.md](FORMATS.md) | `processed 4,747,963 of 4,747,963 lines -> 4,747,963 events, 0.00% unparseable` |
| (3) Discover Key Events & Metrics | Done | [BGL report](../reports/BGL/report.md), `windows.csv`, `templates.csv` | `timeouts 21,960; restarts 4,027; connection failures 6,185` |
| (4) Detect Early Anomalies | **Partial** | [summary](../reports/day1_summary.md), `anomalies.json`, `vm_lifecycle.json` | Anomalies are detected (BGL F1 0.56; OpenStack lifecycle 4 of 4 listed VMs, 11 false). *Early* is not shown: 0 of 171 BGL alert runs warned in advance |
| (5) Summarize & Share Insights | Done | [summary](../reports/day1_summary.md), reports, `make viewer`, `make viewer-static` | `held-out F1 0.561 vs flag-everything 0.266` |
| Milestone 1 (Setup & Exploration) | Done | `make setup`, `make verify`, `make test` | `144 passed` (whole project, as of Day 1) |
| Milestone 2 (Anomaly Detection / Log Analysis Agent) | Done, with limits | `make day1`; [OpenStack trace](../reports/OpenStack/agent_trace.md), [BGL trace](../reports/BGL/agent_trace.md) | Runs end to end and flags with evidence on both. OpenStack relies on the lifecycle detector, designed after seeing the 4 labelled VMs |
| Day 1 Checkpoint | Done | [DAY1_CHECKPOINT.md](DAY1_CHECKPOINT.md) | three answers, line references, demo script |
| Outcome: Logs Ingested | Done | [BGL metrics](../reports/BGL/metrics.json), [OpenStack metrics](../reports/OpenStack/metrics.json) | `207,820 / 207,820` and `4,747,963 / 4,747,963` |
| Outcome: Structured Log Data | Done | `events.parquet` (schema_version 2) | `ts, level, component, template_id, label, error_code, resource, event_types` |
| Outcome: Key Metrics & Trends | Done | `windows.csv`, report *Baselines and trends* | BGL `5,155 windows of 1.0 h` |
| Outcome: Early Anomalies | **Partial** | `anomalies.json`, `early_warnings.json`, [candidates](../reports/candidate_signals.md) | BGL 407 anomalies, 380 transient spikes; OpenStack 0 window anomalies, 15 slow VMs; candidate signals only |
| Outcome: Findings & Evidence | Done | reports with cited raw lines | `openstack_abnormal.log:11983 Took 42.81 seconds to build instance` |
