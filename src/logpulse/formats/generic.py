"""Fallback parser for unknown formats: find a timestamp and a level keyword."""
from __future__ import annotations

import re
from typing import Optional

from .base import MONTHS, ParseContext, Record, epoch, latency_from_text, norm_level

ISO_RE = re.compile(r"(\d{4})[-/](\d\d)[-/](\d\d)[T _-](\d\d):(\d\d):(\d\d(?:[.,]\d+)?)Z?")
SYSLOG_RE = re.compile(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) +(\d{1,2}) "
                       r"(\d\d):(\d\d):(\d\d)\b")
EPOCH_RE = re.compile(r"(?<![\w.])(1\d{9})(?:\.\d+)?(?![\w.])")
LEVEL_RE = re.compile(r"\b(TRACE|DEBUG|INFO|NOTICE|WARNING|WARN|ERROR|ERR|SEVERE|CRITICAL|FATAL)\b"
                      r"|\[(trace|debug|info|notice|warn|warning|error|crit|alert|emerg)\]")


class GenericFormat:
    name = "generic"
    datasets: tuple[str, ...] = ()
    verified = False

    def parse(self, line: str, ctx: ParseContext) -> Optional[Record]:
        """Never fails on a non-blank line; ts stays None when none is found."""
        if not line.strip():
            return None
        ts, source, span = None, "parsed", (0, 0)
        try:
            if m := ISO_RE.search(line, 0, 120):
                y, mo, d, h, mi, s = m.groups()
                ts = epoch(int(y), int(mo), int(d), int(h), int(mi), float(s.replace(",", ".")))
                span = m.span()
            elif m := SYSLOG_RE.search(line, 0, 80):
                mon, d, h, mi, s = m.groups()
                month = MONTHS[mon]
                ts = epoch(ctx.years.resolve(month), month, int(d), int(h), int(mi), int(s))
                source, span = "inferred", m.span()
            elif m := EPOCH_RE.search(line, 0, 80):
                ts, span = float(m.group(1)), m.span()
        except ValueError:
            ts = None
        level_m = LEVEL_RE.search(line, 0, 200)
        level = norm_level(level_m.group(1) or level_m.group(2)) if level_m else "UNKNOWN"
        message = (line[:span[0]] + line[span[1]:]).strip(" -|:[]") if ts is not None else line
        return Record(message or line, ts, ts_source=source, level=level,
                      latency_ms=latency_from_text(line))


FORMAT = GenericFormat()
