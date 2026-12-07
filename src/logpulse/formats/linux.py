"""Syslog (no year): `Jun 14 15:16:01 host proc(module)[pid]: msg`."""
from __future__ import annotations

import re

from .base import IP_RE, LogFormat, ParseContext, Record, MONTHS, epoch, latency_from_text

SYSLOG_RE = re.compile(
    r"^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) +(\d{1,2}) "
    r"(\d\d):(\d\d):(\d\d) (\S+) (.*)$")
PROC_RE = re.compile(r"^([^\[\]:]+?)(?:\(([^)]*)\))?(?:\[(\d+)\])?(?: \([^)]*\))?: ?(.*)$")


def build(m: re.Match, ctx: ParseContext) -> Record:
    mon, day, h, mi, s, host, rest = m.groups()
    month = MONTHS[mon]
    ts = epoch(ctx.years.resolve(month), month, int(day), int(h), int(mi), int(s))
    component, pid, msg = None, None, rest
    proc = PROC_RE.match(rest)
    if proc:
        component, _module, pid_s, msg = proc.groups()
        pid = int(pid_s) if pid_s else None
    ip = IP_RE.search(msg)
    return Record(msg, ts, ts_source="inferred", component=component, host_or_node=host,
                  pid=pid, entity_id=ip.group(0) if ip else None,
                  latency_ms=latency_from_text(msg))


FORMAT = LogFormat("linux", SYSLOG_RE, build, ("Linux",))
