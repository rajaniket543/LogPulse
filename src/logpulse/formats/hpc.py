"""HPC: `<id> <node> <component> <state> <epoch> <flag> msg`."""
from __future__ import annotations

import re

from .base import LogFormat, ParseContext, Record, latency_from_text


def build(m: re.Match, ctx: ParseContext) -> Record:
    _log_id, node, component, state, secs, _flag, msg = m.groups()
    # `state` (e.g. state_change.unavailable) carries meaning, so keep it in the message
    return Record(f"{state} {msg}", float(secs), component=component, host_or_node=node,
                  entity_id=node, latency_ms=latency_from_text(msg))


FORMAT = LogFormat(
    "hpc",
    re.compile(r"^(\d+) (\S+) (\S+) (\S+) (\d{9,10}) (\d+) (.*)$"),
    build,
    ("HPC",),
)
