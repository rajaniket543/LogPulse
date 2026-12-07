"""Thunderbird: BGL-style alert tag and epoch followed by a syslog line."""
from __future__ import annotations

import re

from .base import LogFormat, ParseContext, Record, latency_from_text

PROC_RE = re.compile(r"^([^\[:\s]+)(?:\[(\d+)\])?: ?(.*)$")


def build(m: re.Match, ctx: ParseContext) -> Record:
    tag, secs, node, rest = m.groups()
    proc = PROC_RE.match(rest)
    component, pid, msg = None, None, rest
    if proc:
        component, pid_s, msg = proc.groups()
        pid = int(pid_s) if pid_s else None
    return Record(msg, float(secs), component=component, host_or_node=node, entity_id=node,
                  pid=pid, label=0 if tag == "-" else 1, raw_label=tag,
                  latency_ms=latency_from_text(msg))


FORMAT = LogFormat(
    "thunderbird",
    re.compile(r"^(\S+) (\d{9,10}) \d{4}\.\d\d\.\d\d (\S+) "
               r"[A-Z][a-z]{2} +\d{1,2} \d\d:\d\d:\d\d \S+ (.*)$"),
    build,
    ("Thunderbird",),
)
