"""HDFS_v1: `081109 203615 148 INFO dfs.DataNode$PacketResponder: msg`."""
from __future__ import annotations

import re

from .base import LogFormat, ParseContext, Record, epoch, latency_from_text, norm_level

BLOCK_RE = re.compile(r"blk_-?\d+")


def build(m: re.Match, ctx: ParseContext) -> Record:
    d, t, pid, level, component, msg = m.groups()
    ts = epoch(2000 + int(d[:2]), int(d[2:4]), int(d[4:6]),
               int(t[:2]), int(t[2:4]), int(t[4:6]))
    blk = BLOCK_RE.search(msg)
    return Record(msg, ts, level=norm_level(level), component=component, pid=int(pid),
                  entity_id=blk.group(0) if blk else None, latency_ms=latency_from_text(msg))


FORMAT = LogFormat(
    "hdfs",
    re.compile(r"^(\d{6}) (\d{6}) (\d+) ([A-Z]+) ([^:\s]+): ?(.*)$"),
    build,
    ("HDFS_v1", "HDFS_v2", "HDFS_v3"),
    verified=True,  # every line of the Loghub 2k sample matches its reference parse
)
