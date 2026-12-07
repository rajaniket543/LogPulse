"""Line cleaning, event types, error codes and resources."""
from __future__ import annotations

import re
from collections import Counter
from typing import Optional, Union

import numpy as np
import pandas as pd

ANSI_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
CONTROL_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
SPACES_RE = re.compile(r"(?<=\S)(?:[ \t]{2,}|\t)")  # leading indent is kept for stack traces
BANNER_RE = re.compile(r"^\s*(?:[=*#_~+\-]{3,}|[=*#_~+\-]{3,}.*[=*#_~+\-]{3,})\s*$")

EVENT_TYPES = ["error", "warning", "restart", "timeout", "retry", "connection_failure",
               "slow_request", "resource_pressure"]

TEXT_PATTERNS = {
    "restart": r"(?i)(?:restart|reboot|shut(?:ting)? ?down|starting up|\bstartup\b)",
    "timeout": r"(?i)(?:time[ \-]?out|timed[ \-]out)",
    "retry": r"(?i)(?:\bretry|\bretries|\bretrying|re-?attempt)",
    "connection_failure": (
        r"(?i)(?:\b(?:connection|socket|link)\b.{0,40}?(?:refused|reset|lost|fail|broken|"
        r"timed out|error)|(?:refused|failed|unable|could not|cannot)\s.{0,20}?\bconnect|"
        r"broken pipe|no route to host)"),
}
# Unambiguous exhaustion messages count on their own.
PRESSURE_STRONG = (r"(?i)(?:out of memory|outofmemory|\boom\b|oom[- ]killer|cannot allocate|"
                   r"disk (?:is )?full|no space left|low (?:on )?memory)")
# A memory/CPU/swap/disk mention counts only together with exhaustion wording. A mere error is
# not enough: "bad message header: invalid cpu" or "cpu affinity is not supported" are not
# resource pressure, and routine capacity reports ("Total memory: 64172 MB") are not either.
PRESSURE_WEAK = r"(?i)(?:memory|\bcpu\b|\bswap|\bdisk\b)"
PRESSURE_CUE = (r"(?i)(?:exhaust|\bfull\b|insufficient|shortage|not enough|overload|throttl|"
                r"pressure|leak|fail\w* to allocate|unable to allocate|allocat\w* fail)")
ERRNO_RE = re.compile(r"\[?\b[Ee]rrno\b[ :=]*(\d+)\]?")
EXIT_RE = re.compile(r"\bexit(?:ed)?(?: with)?(?: code| status)[ :=]*(-?\d+)", re.IGNORECASE)
BLOCK_RE = re.compile(r"blk_-?\d+")


def clean_line(line: str, stats: Counter) -> Optional[str]:
    """Strip ANSI/control characters and collapse inner whitespace; None drops the line."""
    text = ANSI_RE.sub("", line)
    text = CONTROL_RE.sub("", text)
    if text != line:
        stats["cleaned_control"] += 1
    collapsed = SPACES_RE.sub(" ", text).rstrip()
    if collapsed != text.rstrip():
        stats["cleaned_whitespace"] += 1
    if not collapsed.strip():
        stats["removed_empty"] += 1
        return None
    if BANNER_RE.match(collapsed):
        stats["removed_banner"] += 1
        return None
    return collapsed


def error_code_from_text(message: str) -> Optional[str]:
    if m := ERRNO_RE.search(message):
        return f"errno {m.group(1)}"
    if (m := EXIT_RE.search(message)) and m.group(1) != "0":
        return f"exit {m.group(1)}"
    return None


def resource_from_text(message: str, host: Optional[str]) -> Optional[str]:
    block = BLOCK_RE.search(message)
    return block.group(0) if block else host


def classify(frame: pd.DataFrame, slow: Union[np.ndarray, float, None]) -> list[str]:
    """Comma-joined event types per row ("" when none)."""
    message = frame["message"].fillna("")

    def has(pattern: str) -> np.ndarray:
        return message.str.contains(pattern, regex=True).to_numpy(dtype=bool)

    level = frame["level"].fillna("UNKNOWN")
    server_error = frame["error_code"].fillna("").str.match(r"5\d\d$").to_numpy(dtype=bool)
    latency = pd.to_numeric(frame["latency_ms"], errors="coerce").to_numpy(dtype=float,
                                                                           na_value=np.nan)
    cue = has(PRESSURE_CUE)
    flags = {
        "error": level.isin(["ERROR", "FATAL"]).to_numpy(dtype=bool) | server_error,
        "warning": (level == "WARN").to_numpy(dtype=bool),
        **{name: has(pattern) for name, pattern in TEXT_PATTERNS.items()},
        "slow_request": slow if isinstance(slow, np.ndarray) else (
            np.zeros(len(frame), dtype=bool) if slow is None else latency > slow),
        "resource_pressure": has(PRESSURE_STRONG) | (has(PRESSURE_WEAK) & cue),
    }
    matrix = np.column_stack([flags[name] for name in EVENT_TYPES])
    names = np.array(EVENT_TYPES)
    return [",".join(names[row]) for row in matrix]
