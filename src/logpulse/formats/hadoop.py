"""Hadoop log4j: `2015-10-18 18:01:47,978 INFO [main] org.apache.X: msg`."""
from __future__ import annotations

import re

from .base import LogFormat, ParseContext, Record, epoch, latency_from_text, norm_level

BLOCK_RE = re.compile(r"blk_-?\d+")


def build(m: re.Match, ctx: ParseContext) -> Record:
    y, mo, d, h, mi, s, ms, level, _thread, component, msg = m.groups()
    ts = epoch(int(y), int(mo), int(d), int(h), int(mi), int(s) + int(ms) / 1000)
    blk = BLOCK_RE.search(msg)
    return Record(msg, ts, level=norm_level(level), component=component,
                  entity_id=blk.group(0) if blk else None, latency_ms=latency_from_text(msg))


FORMAT = LogFormat(
    "hadoop",
    re.compile(r"^(\d{4})-(\d\d)-(\d\d) (\d\d):(\d\d):(\d\d),(\d{3}) ([A-Z]+)\s+"
               r"(?:\[(.*?)\] )?([\w.$\-]+): ?(.*)$"),
    build,
    ("Hadoop", "HDFS_v2"),
    verified=True,  # every line of the Loghub 2k sample matches its reference parse
)
