"""Intent routing and cited answers of the Query Agent (SYNTHETIC artifacts)."""
from __future__ import annotations

import pytest

from logpulse import query
from logpulse.agents.supervisor import run_analysis
from logpulse.state import AnalysisState
from logpulse.synthetic import write_demo


@pytest.mark.parametrize("question,intent,arg", [
    ("what's with your logs?", "overview", ""),
    ("top errors", "top_errors", ""),
    ("which service is at risk", "service_risk", ""),
    ("why was A3 flagged", "why", "A3"),
    ("why was 544fd51c flagged?", "why", "544fd51c"),
    ("what happens next", "what_next", ""),
    ("show evidence for A1", "evidence", "A1"),
    ("compare datasets", "compare", ""),
    ("how long until failure", "forecast", ""),
    ("what is the root cause of A2", "root_cause", "A2"),
])
def test_intent_router(question, intent, arg):
    assert query.route_keywords(question) == (intent, arg)


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    root = tmp_path_factory.mktemp("query")
    write_demo(root / "raw")
    for name in ("BGL", "Zookeeper"):
        run_analysis(AnalysisState(name, str(root / "raw"), str(root / "processed"),
                                   str(root / "reports")))
    return query.Store(root / "reports", root / "processed")


@pytest.mark.parametrize("question", [
    "what's with your logs?", "top errors", "which service is at risk", "why was A1 flagged",
    "what happens next", "show evidence for A1", "compare datasets"])
def test_every_answer_cites_real_lines(store, question):
    answer = query.ask(question, "BGL", store)
    assert answer["answer"] and answer["citations"], answer
    for citation in answer["citations"]:
        assert query.REF_RE.fullmatch(citation)
    assert answer["routed_by"].startswith("keyword")


def test_dataset_named_in_the_question_wins(store):
    assert query.ask("top errors in zookeeper", "BGL", store)["dataset"] == "Zookeeper"
