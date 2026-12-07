"""Windows CBS: `2016-09-28 04:30:30, Info                  CBS    msg`."""
from __future__ import annotations

import re

from .base import LogFormat, ParseContext, Record, epoch, latency_from_text, norm_level


def build(m: re.Match, ctx: ParseContext) -> Record:
    y, mo, d, h, mi, s, level, component, msg = m.groups()
    ts = epoch(int(y), int(mo), int(d), int(h), int(mi), int(s))
    return Record(msg, ts, level=norm_level(level), component=component,
                  latency_ms=latency_from_text(msg))


FORMAT = LogFormat(
    "windows",
    re.compile(r"^(\d{4})-(\d\d)-(\d\d) (\d\d):(\d\d):(\d\d), (\w+)\s+(\S+)\s+(.*)$"),
    build,
    ("Windows",),
)
