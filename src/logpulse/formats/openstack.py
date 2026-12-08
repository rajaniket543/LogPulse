"""OpenStack nova logs, optionally prefixed with the rotated file name."""
from __future__ import annotations

import re

from .base import LogFormat, ParseContext, Record, epoch, norm_level

INSTANCE_RE = re.compile(r"\[instance: ([0-9a-f\-]{36})\]")
SERVER_RE = re.compile(r"/servers/([0-9a-f\-]{36})")
REQ_RE = re.compile(r"req-[0-9a-f\-]{36}")
TIME_RE = re.compile(r"\btime: (\d+(?:\.\d+)?)")
STATUS_RE = re.compile(r"\bstatus: (\d{3})\b")
URL_RE = re.compile(r'"(?:GET|POST|PUT|DELETE|PATCH|HEAD) (\S+) HTTP')
FILE_RE = re.compile(r"(?<![\w.])(/(?:var|etc|usr|opt|tmp)/[\w./\-]+)")


def build(m: re.Match, ctx: ParseContext) -> Record:
    y, mo, d, h, mi, s, pid, level, component, context, msg = m.groups()
    msg = msg or ""
    ts = epoch(int(y), int(mo), int(d), int(h), int(mi), float(s))
    ent = INSTANCE_RE.search(msg) or SERVER_RE.search(msg)
    entity = ent.group(1) if ent else None
    if entity is None:
        req = REQ_RE.search(context or "")
        entity = req.group(0) if req else None
    lat = TIME_RE.search(msg)
    status = STATUS_RE.search(msg)
    path = URL_RE.search(msg) or FILE_RE.search(msg)
    resource = ent.group(1) if ent else path.group(1) if path else None
    return Record(msg, ts, level=norm_level(level), component=component, pid=int(pid),
                  entity_id=entity, latency_ms=float(lat.group(1)) * 1000 if lat else None,
                  error_code=status.group(1) if status and status.group(1) >= "400" else None,
                  resource=resource,
                  request_id=req.group(0) if (req := REQ_RE.search(context or "")) else None,
                  bare=context is None)


FORMAT = LogFormat(
    "openstack",
    re.compile(r"^(?:\S+\.log\S* )?(\d{4})-(\d\d)-(\d\d) (\d\d):(\d\d):(\d\d\.\d+) "
               r"(\d+) ([A-Z]+) (\S+)(?: (?:\[(.*?)\] )?(.*))?$"),
    build,
    ("OpenStack",),
    verified=True,  # all fields match the Loghub 2k reference parse
)
