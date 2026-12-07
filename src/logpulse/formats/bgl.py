"""BlueGene/L: first token `-` means non-alert, anything else is the alert category."""
from __future__ import annotations

import re

from .base import LogFormat, ParseContext, Record, latency_from_text, norm_level


def build(m: re.Match, ctx: ParseContext) -> Record:
    tag, secs, node, micro, _repeat, kind, component, level, msg = m.groups()
    msg = msg or ""
    frac = float("0." + micro) if micro else 0.0
    severity = "ERROR" if level == "SEVERE" else norm_level(level)
    # error_code is derived from facility and severity only; the alert tag stays in the label
    code = f"{kind}.{component}" if severity in ("WARN", "ERROR", "FATAL") else None
    return Record(msg, int(secs) + frac, level=severity, component=component,
                  host_or_node=node, entity_id=node, label=0 if tag == "-" else 1,
                  raw_label=tag, latency_ms=latency_from_text(msg), error_code=code,
                  resource=node)


# The epoch column is used for ts; the human-readable columns only identify the format.
FORMAT = LogFormat(
    "bgl",
    # A few hundred lines have node "-" and a missing or garbled repeat column, so the
    # layout is anchored on `RAS|NULL <component> <LEVEL>` instead of counting columns.
    re.compile(r"^(\S+) (\d{9,10}) \d{4}\.\d\d\.\d\d (\S+) "
               r"\d{4}-\d\d-\d\d-\d\d\.\d\d\.\d\d\.(\d+) (?:(.*?) )??(RAS|NULL) (\S+) "
               r"(INFO|WARNING|SEVERE|ERROR|FATAL|FAILURE)(?: (.*))?$"),
    build,
    ("BGL",),
    verified=True,  # all fields match the Loghub 2k reference parse
)
