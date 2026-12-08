# Final checklist

Done = run on real data here. Weak results are marked weak; they are still "done" as software.

## Day 2

| slide item | status | where | honest note |
|---|---|---|---|
| 1 Correlate and enrich | Done | `enrich.py`, `correlate.py`; *Incident View* | strong with ids (OpenStack), barely beats time grouping on BGL; no version field exists |
| 2 Predict incidents and failures | Done; **BGL weak** | `risk.py`, `predict.py`, `vmrisk.py`; *Evaluation* | BGL no reliable skill; OpenStack rests on 4 labelled VMs |
| 3 Actionable recommendations | Done | `config/playbooks/`, `recommend.py` | untried suggestions; recovery time mostly unknown |
| 4 Advisor agent | Done; LLM path **partial** | `advisor.py`; *Advisor*, `make advisor` | LLM tested with a mock only |
| 5 End-to-end demonstration | Done | *Command Center*, `make stream` | real time is a replay |
| Milestone 3 Predict and recommend | Done, with the limits above | `predictions.json`, `recommendations.json` | |
| Milestone 4 End-to-end demo | Done | [DEMO_SCRIPT.md](DEMO_SCRIPT.md) | |

## Expected deliverables

| deliverable | status | where |
|---|---|---|
| Working prototype (web) | Done | `make demo` |
| Working prototype (Docker) | **Partial**: never built | [Dockerfile](../Dockerfile), [docker-compose.yml](../docker-compose.yml) |
| Multi-agent (8 agents, LangGraph) | Done | `src/logpulse/agents/` |
| Dashboard: events, predictions, risks | Done | [Command Center](screenshots/command_openstack.png) |
| Prediction with why and what next | Done | [Incident View](screenshots/incident_openstack.png) |
| Presentation, 5 minutes | Done; **not rendered** | [presentation.md](presentation.md), [presentation.pptx](presentation.pptx) |

## Stretch goals

| goal | status | where |
|---|---|---|
| Root cause with evidence graph | Done; weak on BGL | *Root Cause*, *Incident View* |
| Trend forecasting / time to failure | Done; **does not work on BGL** | *Evaluation* |
| Natural language query | Done offline | *Advisor* |
| Interactive dashboard, service health and risk | Done | *Command Center* |
| LLM / agentic framework | LangGraph done; LLM **partial** | `supervisor.py`, `llm.py` |
