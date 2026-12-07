"""Shared types and helpers for per-format parsers."""
from __future__ import annotations

import calendar
import re
from dataclasses import dataclass, field
from typing import Callable, Optional

MONTHS = {m: i for i, m in enumerate(
    "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), start=1)}

LEVEL_MAP = {
    "TRACE": "DEBUG", "VERBOSE": "DEBUG", "DEBUG": "DEBUG", "V": "DEBUG", "D": "DEBUG",
    "INFO": "INFO", "NOTICE": "INFO", "I": "INFO",
    "WARN": "WARN", "WARNING": "WARN", "W": "WARN",
    "ERROR": "ERROR", "ERR": "ERROR", "E": "ERROR",
    "FATAL": "FATAL", "FAILURE": "FATAL", "CRITICAL": "FATAL", "CRIT": "FATAL",
    "SEVERE": "FATAL", "ALERT": "FATAL", "EMERG": "FATAL", "F": "FATAL", "A": "FATAL",
}

IP_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
LATENCY_RE = re.compile(
    r"\b(?:latency|elapsed|duration|took|response[ _]time)\b[ =:]{0,3}(\d+(?:\.\d+)?) ?(ms|s)\b",
    re.IGNORECASE)


def norm_level(raw: Optional[str]) -> str:
    if not raw:
        return "UNKNOWN"
    return LEVEL_MAP.get(raw.strip().upper(), "UNKNOWN")


def epoch(year: int, month: int, day: int, hour: int = 0, minute: int = 0,
          second: float = 0.0) -> float:
    """Naive timestamp to epoch seconds (treated as UTC). Raises on impossible dates."""
    if not (1 <= month <= 12 and 1 <= day <= calendar.monthrange(year, month)[1]
            and 0 <= hour < 24 and 0 <= minute < 60 and 0 <= second < 61):
        raise ValueError("invalid timestamp")
    return calendar.timegm((year, month, day, hour, minute, 0, 0, 0, 0)) + second


def latency_from_text(message: str) -> Optional[float]:
    m = LATENCY_RE.search(message)
    if not m:
        return None
    value = float(m.group(1))
    return value if m.group(2).lower() == "ms" else value * 1000.0


@dataclass
class YearTracker:
    """Fills in the missing year, rolling over when the month wraps (Dec -> Jan)."""

    year: int
    last_month: int = 0

    def resolve(self, month: int) -> int:
        if self.last_month and self.last_month - month >= 6:
            self.year += 1
        elif self.last_month and month - self.last_month >= 6:
            # late, out-of-order line from before the rollover
            return self.year - 1
        self.last_month = month
        return self.year


@dataclass
class ParseContext:
    years: YearTracker = field(default_factory=lambda: YearTracker(2000))


@dataclass
class Record:
    message: str
    ts: Optional[float] = None
    ts_source: str = "parsed"
    level: str = "UNKNOWN"
    component: Optional[str] = None
    host_or_node: Optional[str] = None
    pid: Optional[int] = None
    entity_id: Optional[str] = None
    label: Optional[int] = None
    raw_label: Optional[str] = None
    latency_ms: Optional[float] = None
    error_code: Optional[str] = None
    resource: Optional[str] = None
    request_id: Optional[str] = None
    bare: bool = False  # a record without request context, e.g. a stack-trace line


Builder = Callable[[re.Match, ParseContext], Record]


@dataclass(frozen=True)
class LogFormat:
    name: str
    regex: re.Pattern
    build: Builder
    datasets: tuple[str, ...]
    verified: bool = False  # flip only after checking against a real file

    def parse(self, line: str, ctx: ParseContext) -> Optional[Record]:
        m = self.regex.match(line)
        if m is None:
            return None
        try:
            return self.build(m, ctx)
        except (ValueError, KeyError, OverflowError):
            return None
