"""Apache error log: `[Sun Dec 04 04:47:44 2005] [notice] msg`."""
from __future__ import annotations

import re

from .base import (IP_RE, LogFormat, MONTHS, ParseContext, Record, epoch, latency_from_text,
                   norm_level)


def build(m: re.Match, ctx: ParseContext) -> Record:
    mon, d, h, mi, s, y, level, msg = m.groups()
    ts = epoch(int(y), MONTHS[mon], int(d), int(h), int(mi), float(s))
    first = msg.split(" ", 1)[0].rstrip(":()")
    component = first if first.startswith(("mod_", "jk", "workerEnv", "config")) else "apache"
    ip = IP_RE.search(msg)
    return Record(msg, ts, level=norm_level(level), component=component,
                  entity_id=ip.group(0) if ip else None, latency_ms=latency_from_text(msg))


FORMAT = LogFormat(
    "apache",
    re.compile(r"^\[\w{3} (\w{3}) +(\d{1,2}) (\d\d):(\d\d):(\d\d(?:\.\d+)?) (\d{4})\] "
               r"\[(?:[\w]*:)?(\w+)\] (.*)$"),
    build,
    ("Apache",),
    verified=True,  # every line of the Loghub 2k sample matches its reference parse
)
