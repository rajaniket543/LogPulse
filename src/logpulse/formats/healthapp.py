"""HealthApp: `20171223-22:15:29:606|Component|pid|msg`."""
from __future__ import annotations

import re

from .base import LogFormat, ParseContext, Record, epoch, latency_from_text


def build(m: re.Match, ctx: ParseContext) -> Record:
    y, mo, d, h, mi, s, ms, component, pid, msg = m.groups()
    ts = epoch(int(y), int(mo), int(d), int(h), int(mi), int(s) + int(ms) / 1000)
    return Record(msg, ts, component=component, pid=int(pid) if pid.isdigit() else None,
                  latency_ms=latency_from_text(msg))


FORMAT = LogFormat(
    "healthapp",
    re.compile(r"^(\d{4})(\d\d)(\d\d)-(\d{1,2}):(\d{1,2}):(\d{1,2}):(\d{1,3})"
               r"\|([^|]*)\|([^|]*)\|(.*)$"),
    build,
    ("HealthApp",),
)
