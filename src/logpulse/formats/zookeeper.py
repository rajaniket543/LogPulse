"""Zookeeper: `2015-07-29 17:41:44,747 - INFO  [thread:Class@12] - msg`."""
from __future__ import annotations

import re

from .base import IP_RE, LogFormat, ParseContext, Record, epoch, latency_from_text, norm_level

CLASS_RE = re.compile(r"([A-Za-z_$][\w$]*)@\d+$")


def build(m: re.Match, ctx: ParseContext) -> Record:
    y, mo, d, h, mi, s, ms, level, thread, msg = m.groups()
    ts = epoch(int(y), int(mo), int(d), int(h), int(mi), int(s) + int(ms) / 1000)
    cls = CLASS_RE.search(thread)
    ip = IP_RE.search(msg)
    return Record(msg, ts, level=norm_level(level),
                  component=cls.group(1) if cls else thread[:60],
                  entity_id=ip.group(0) if ip else None, latency_ms=latency_from_text(msg))


FORMAT = LogFormat(
    "zookeeper",
    re.compile(r"^(\d{4})-(\d\d)-(\d\d) (\d\d):(\d\d):(\d\d),(\d{3}) - ([A-Z]+)\s+"
               r"\[(.*)\] - (.*)$"),
    build,
    ("Zookeeper",),
)
