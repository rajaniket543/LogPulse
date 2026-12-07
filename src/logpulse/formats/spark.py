"""Spark: `17/06/09 20:10:40 INFO executor.Executor: msg`."""
from __future__ import annotations

import re

from .base import LogFormat, ParseContext, Record, epoch, latency_from_text, norm_level


def build(m: re.Match, ctx: ParseContext) -> Record:
    y, mo, d, h, mi, s, level, component, msg = m.groups()
    ts = epoch(2000 + int(y), int(mo), int(d), int(h), int(mi), int(s))
    return Record(msg, ts, level=norm_level(level), component=component,
                  latency_ms=latency_from_text(msg))


FORMAT = LogFormat(
    "spark",
    re.compile(r"^(\d\d)/(\d\d)/(\d\d) (\d\d):(\d\d):(\d\d) ([A-Z]+) ([^:\s]+): ?(.*)$"),
    build,
    ("Spark",),
)
