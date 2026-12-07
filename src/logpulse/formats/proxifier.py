"""Proxifier (no year): `[10.30 16:49:06] process.exe - host:port close, N bytes sent...`."""
from __future__ import annotations

import re

from .base import LogFormat, ParseContext, Record, epoch

TARGET_RE = re.compile(r"^([\w.\-]+:\d+)")


def build(m: re.Match, ctx: ParseContext) -> Record:
    mo, d, h, mi, s, process, msg = m.groups()
    month = int(mo)
    ts = epoch(ctx.years.resolve(month), month, int(d), int(h), int(mi), int(s))
    target = TARGET_RE.match(msg)
    return Record(msg, ts, ts_source="inferred", component=process.split()[0],
                  entity_id=target.group(1) if target else None)


FORMAT = LogFormat(
    "proxifier",
    re.compile(r"^\[(\d\d)\.(\d\d) (\d\d):(\d\d):(\d\d)\] (.+?) - (.*)$"),
    build,
    ("Proxifier",),
)
