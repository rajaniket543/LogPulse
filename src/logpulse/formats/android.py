"""Android logcat (no year): `03-17 16:13:38.811  1702  2395 D Tag: msg`."""
from __future__ import annotations

import re

from .base import LogFormat, ParseContext, Record, epoch, latency_from_text, norm_level


def build(m: re.Match, ctx: ParseContext) -> Record:
    mo, d, h, mi, s, pid, _tid, level, component, msg = m.groups()
    month = int(mo)
    ts = epoch(ctx.years.resolve(month), month, int(d), int(h), int(mi), float(s))
    return Record(msg, ts, ts_source="inferred", level=norm_level(level),
                  component=component.strip(), pid=int(pid), latency_ms=latency_from_text(msg))


FORMAT = LogFormat(
    "android",
    re.compile(r"^(\d\d)-(\d\d) (\d\d):(\d\d):(\d\d\.\d{3})\s+(\d+)\s+(\d+)\s+"
               r"([VDIWEFA])\s+(.*?): ?(.*)$"),
    build,
    ("Android_v1", "Android_v2"),
)
