"""Common shape of an agent: a role, the tools it may call and one `run` on the shared state."""
from __future__ import annotations

import time
from typing import Any, Callable

from ..state import AnalysisState


class Agent:
    name = "agent"
    role = ""
    tools: dict[str, Callable[..., Any]] = {}
    inputs: list[str] = []  # artifacts this agent reads, shown in the trace

    def __init__(self) -> None:
        self._started = time.time()

    def run(self, state: AnalysisState) -> None:
        self._started = time.time()
        self.work(state)

    def work(self, state: AnalysisState) -> None:
        raise NotImplementedError

    def log(self, state: AnalysisState, action: str, reason: str, tool: str = "",
            outputs: dict[str, Any] | None = None) -> None:
        state.log(self.name, action, reason, tool, outputs, self._started, self.inputs)
        self._started = time.time()
