# Final checklist

Done = actually run. "Done" means it works as described, not that the result is good.

## Expected deliverables

| # | deliverable | status | proof | sample of real output |
|---|---|---|---|---|
| 1a | Working prototype (web) | Done | `make demo-bundle && make demo` | `wrote demo/bundle: 4.7 MB`; pages load in under 3 s in headless Chrome |
| 1b | Working prototype (Docker) | **Partial** | [Dockerfile](../Dockerfile), [docker-compose.yml](../docker-compose.yml) | Docker is not installed here: image never built. Its requirements and files were run in a clean Python 3.14 environment (all pages ok) |
| 1c | Static backup | Done | `make viewer-static` | `wrote reports/day1_viewer.html (0.9 MB)` |
| 2 | Multi-agent implementation (6 agents, LangGraph) | Done | `python -m logpulse analyze --dataset BGL`; [trace](../reports/BGL/agent_trace.md) | `[Supervisor] start analysis of BGL (orchestrated with LangGraph)` |
| 3 | Dashboard with events, predictions, risks | Done | `make viewer`; [screenshot](screenshots/summary_bgl.png) | `Lines processed 4,747,963 · Anomalies 407 · Predictions 63 · F1 0.561` |
| 4 | Prediction with explanation (why, what next) | Done; **BGL prediction is unreliable** (calibration defect) | page *Predictions*; [screenshot](screenshots/predictions_openstack.png) | `explained 63 predictions` (BGL), `13` (OpenStack); `verified 182 of 182 cited lines` |
| 5 | Presentation of 5 minutes or less | Done; slides not reviewed by eye | [presentation.md](presentation.md), [presentation.pptx](presentation.pptx), [DEMO_SCRIPT.md](DEMO_SCRIPT.md) | `wrote docs/presentation.pptx (7 slides)` |

## Stretch goals

| | goal | status | proof | sample of real output |
|---|---|---|---|---|
| A | Root cause analysis with evidence graph | Done; adds little over a simple rule on BGL | page *Root Cause*; [screenshot](screenshots/rootcause_openstack.png) | BGL top-1 correct `225 of 303` (most-errors rule `223`); 4 of 4 listed VMs slow in `image to hypervisor start` |
| B | Trend forecasting (time to failure) | Done; **does not work on this data** | page *Predictions* (BGL), [RESULTS.md](RESULTS.md) | `damped Holt got 16 of 202 time-to-threshold estimates right within 2 windows` |
| C | Natural language query | Done (offline router); LLM routing not run with a key | page *Ask*, `analyze --ask "..."`, `tests/test_query.py` | `intent: evidence \| citations: 3` |
| D | Interactive dashboard with service health and risk | Done | pages *Overview*, *Replay*; [screenshot](screenshots/overview_openstack.png) | `nova-compute 47/100 health, risk 53% ▲ high` |
| E | LLM / agentic frameworks | Done for LangGraph; the optional LLM path was **not run** (no key) | `src/logpulse/agents/supervisor.py`; `recommend.grounded` tests | `144 passed` |
