# Day 1 checklist

Done = run on the full OpenStack and BGL data.

| item | status | proof | sample of real output |
|---|---|---|---|
| (1) Ingest & Explore Log Data | Done | `make verify`, `make day1`; viewer tab *Ingest and Explore* | `BGL found BGL.log 743,185,031 bytes 4,747,963 lines bgl (1.00)` |
| (2) Parse & Structure Logs | Done | `data/processed/<Name>/events.parquet`; docs/FORMATS.md | `processed 4,747,963 of 4,747,963 lines -> 4,747,963 events, 0.00% unparseable` |
| (3) Discover Key Events & Metrics | Done | reports/BGL/report.md, `windows.csv`, `templates.csv` | `timeouts 21,960; restarts 4,027; connection failures 6,185` |
| (4) Detect Early Anomalies | **Partial** | `anomalies.json`, `early_warnings.json` | BGL F1 0.61; OpenStack 0 of 4 instances; trend warnings not shown to beat chance |
| (5) Summarize & Share Insights | Done | reports/day1_summary.md, per-dataset reports, `make viewer` | `held-out F1 0.609 vs flag-everything 0.266` |
| Milestone 1 (Setup & Exploration) | Done | `make setup`, `make verify`, `make test` | `62 passed, 2 skipped` |
| Milestone 2 (Anomaly Detection / Log Analysis Agent) | **Partial** | `make day1`; reports/<Name>/agent_trace.md | agent runs end to end on both; detection works on BGL only |
| Day 1 Checkpoint | Done | docs/DAY1_CHECKPOINT.md | three answers with line references and a demo script |
| Outcome: Logs Ingested | Done | `reports/<Name>/metrics.json` | `207,820 / 207,820` and `4,747,963 / 4,747,963` |
| Outcome: Structured Log Data | Done | `events.parquet` (schema_version 2) | `ts, level, component, template_id, label, error_code, resource, event_types` |
| Outcome: Key Metrics & Trends | Done | `windows.csv`, report section *Baselines and trends* | BGL `5,155 windows of 1.0 h` |
| Outcome: Early Anomalies | **Partial** | `anomalies.json`, `early_warnings.json` | BGL 704 episodes, OpenStack 0 (13 transient spikes) |
| Outcome: Findings & Evidence | Done | reports with cited raw lines | `BGL.log:3625955 KERNRTSP ... rts panic! - stopping execution` |

The 2 skipped tests are the whole-sample comparisons: `data/sample/loghub_2k/` is empty.
