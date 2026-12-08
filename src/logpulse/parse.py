"""Stream raw files into the common event schema."""
from __future__ import annotations

import calendar
import re
import time
from collections import Counter
from dataclasses import dataclass
from itertools import islice
from pathlib import Path
from typing import Any, Iterator, Optional

import pandas as pd

from .config import Config
from .discover import Dataset
from .events import clean_line, error_code_from_text, resource_from_text
from .formats import BY_NAME, GENERIC, ParseContext, YearTracker
from .io import EVENT_COLUMNS, EventWriter, iter_lines, progress
from .labels import Labeler, load_labeler

CONTINUATION_RE = re.compile(
    r"^(\s|at |Caused by:|Traceback \(|\.\.\. \d+ more|Suppressed:|"
    r"(?:[a-zA-Z_]\w*\.)+\w*(?:Exception|Error|Throwable)\b)")
HEADER_RE = re.compile(r"^(?:[-\[]|\d{4}[-/.]\d\d|\d{6} )")
MAX_MESSAGE = 4000
DEFAULT_YEAR = 2000  # leap year, so 29 February always parses
PATH_ENTITY_RE = re.compile(r"(container_\w+|application_\d+_\d+)")


@dataclass
class TimeSlice:
    start: Optional[float] = None
    end: Optional[float] = None
    percent: bool = False


def _bound(text: str) -> Optional[tuple[float, bool]]:
    if m := re.fullmatch(r"(\d+(?:\.\d+)?)%", text):
        return float(m.group(1)) / 100, True
    if re.fullmatch(r"\d{9,10}(\.\d+)?", text):
        return float(text), False
    m = re.fullmatch(r"(\d{4})-(\d\d)-(\d\d)(?:[T ](\d\d)(?::(\d\d)(?::(\d\d))?)?)?", text)
    if not m:
        return None
    y, mo, d, h, mi, s = (int(g) if g else 0 for g in m.groups())
    return float(calendar.timegm((y, mo, d, h, mi, s, 0, 0, 0))), False


def parse_time_slice(text: Optional[str]) -> Optional[TimeSlice]:
    """`START:END`, either side optional; ISO times, epoch seconds or line percentages."""
    if not text:
        return None
    for i, char in enumerate(text):
        if char != ":":
            continue
        left, right = text[:i], text[i + 1:]
        lo = _bound(left) if left else None
        hi = _bound(right) if right else None
        if (left and lo is None) or (right and hi is None) or not (left or right):
            continue
        kinds = {b[1] for b in (lo, hi) if b}
        if len(kinds) > 1:
            raise ValueError("--time-slice cannot mix percentages and times")
        return TimeSlice(lo[0] if lo else None, hi[0] if hi else None, kinds.pop())
    raise ValueError(f"cannot parse --time-slice {text!r}; use e.g. 2015-10-18:2015-10-19 "
                     "or 20%:40%")


def line_quotas(line_counts: list[int], max_lines: int) -> list[int]:
    """Split max_lines across files proportionally; each file keeps a contiguous head."""
    total = sum(line_counts)
    if not max_lines or total <= max_lines:
        return line_counts
    return [min(n, max(1, n * max_lines // total)) if n else 0 for n in line_counts]


def _year_from_name(path: Path) -> Optional[int]:
    m = re.search(r"(?<!\d)(19[89]\d|20[0-4]\d)(?!\d)", path.name)
    return int(m.group(1)) if m else None


def _in_trace(record, pending: Optional[dict[str, Any]]) -> bool:
    """A stack-trace line that is a log record of its own (OpenStack writes them that way)."""
    if pending is None or not record.bare:
        return False
    same = (record.ts == pending["ts"] and record.pid == pending["pid"]
            and record.component == pending["component"])
    return same and (pending.get("_trace", False) or record.message.startswith("Traceback ("))


def parse_file(path: Path, rel: str, dataset: str, fmt, cfg: Config, labeler: Labeler,
               stats: Counter, start_line: int, quota: int,
               window: Optional[TimeSlice]) -> Iterator[dict[str, Any]]:
    """Yield event dicts for one file, folding continuation lines into the previous event."""
    year = cfg.assume_year or _year_from_name(path) or DEFAULT_YEAR
    ctx = ParseContext(YearTracker(year))
    path_entity = PATH_ENTITY_RE.findall(rel)
    pending: Optional[dict[str, Any]] = None
    last_ts: Optional[float] = None
    past_end = 0
    lines = islice(iter_lines(path), start_line, start_line + quota)
    for offset, line in enumerate(progress(lines, total=quota, desc=rel[-40:])):
        stats["lines_processed"] += 1
        line = clean_line(line, stats)
        if line is None:
            continue
        record = fmt.parse(line, ctx)
        if record is not None and _in_trace(record, pending):
            if len(pending["message"]) < MAX_MESSAGE:
                part = record.message.strip()
                if part:
                    pending["message"] = (pending["message"] + " | " + part)[:MAX_MESSAGE]
            pending["_trace"] = True
            stats["continuation"] += 1
            continue
        if fmt is GENERIC and record is not None and record.ts is None:
            if pending is not None and pending["ts"] is not None and CONTINUATION_RE.match(line):
                record = None
        if record is None:
            if (pending is not None and CONTINUATION_RE.match(line)
                    and not HEADER_RE.match(line)):
                if len(pending["message"]) < MAX_MESSAGE:
                    pending["message"] = (pending["message"] + " | " + line.strip())[:MAX_MESSAGE]
                stats["continuation"] += 1
                continue
            stats["unparsed"] += 1
            event = dict.fromkeys(EVENT_COLUMNS)
            event.update(message=line.strip()[:MAX_MESSAGE], level="UNKNOWN", ts=last_ts,
                         ts_source="inferred" if last_ts is not None else "line_order")
        else:
            stats["parsed"] += 1
            event = dict.fromkeys(EVENT_COLUMNS)
            event.update(vars(record))
            event["message"] = record.message[:MAX_MESSAGE]
            stats["timestamped"] += record.ts is not None
            if record.ts is None:
                event["ts"] = last_ts
                event["ts_source"] = "inferred" if last_ts is not None else "line_order"
            else:
                last_ts = record.ts
        event.update(dataset=dataset, source_file=rel, line_no=start_line + offset + 1)
        if event["entity_id"] is None and path_entity:
            event["entity_id"] = path_entity[-1]
        if event["error_code"] is None:
            event["error_code"] = error_code_from_text(event["message"])
        if event["resource"] is None:
            event["resource"] = resource_from_text(event["message"], event["host_or_node"])
        if event["label"] is None:
            event["label"], event["raw_label"] = labeler.assign(
                rel, event["message"], event["entity_id"])
        if window and not window.percent and event["ts"] is not None:
            if window.start is not None and event["ts"] < window.start:
                continue
            if window.end is not None and event["ts"] > window.end:
                past_end += 1
                if past_end > 5000:  # logs are near time-ordered; stop early
                    break
                continue
        if pending is not None:
            yield pending
        pending = event
    if pending is not None:
        yield pending


def run_parse(ds: Dataset, profile: dict[str, Any], cfg: Config, out: Path,
              override: Optional[dict[str, str]] = None) -> dict[str, Any]:
    """Parse every file of a dataset into `out`; returns coverage statistics."""
    started = time.time()
    labeler = load_labeler(ds)
    window = parse_time_slice(cfg.time_slice)
    info = profile["files"]
    counts = [f["lines"] for f in info]
    if window and window.percent:
        starts = [int(n * (window.start or 0.0)) for n in counts]
        ends = [int(n * (1.0 if window.end is None else window.end)) for n in counts]
        spans = [max(0, e - s) for s, e in zip(starts, ends)]
    else:
        starts, spans = [0] * len(counts), counts
    large = any(f["bytes"] > cfg.large_file_gb * 1e9 for f in info)
    if window and not window.percent:
        # a time window can sit anywhere in a file, so cap events instead of lines
        quotas, event_cap = spans, cfg.max_lines or None
    else:
        quotas, event_cap = line_quotas(spans, cfg.max_lines), None

    stats: Counter = Counter()
    writer = EventWriter(out)
    buffer: list[dict[str, Any]] = []
    sequence = kept = 0
    all_missing_ts = True
    sources: Counter = Counter()
    for path, meta, start, quota in zip(ds.files, info, starts, quotas):
        if quota <= 0 or (event_cap and kept >= event_cap):
            continue
        fmt = BY_NAME[(override or {}).get(meta["file"], meta["format"])]
        try:
            for event in parse_file(path, meta["file"], ds.name, fmt, cfg, labeler, stats,
                                    start, quota, window):
                sequence += 1
                if cfg.sample_every > 1 and (sequence - 1) % cfg.sample_every:
                    continue
                if event["ts"] is not None:
                    all_missing_ts = False
                else:
                    event["ts"] = float(sequence)  # pseudo-time: global line order
                    event["ts_source"] = "line_order"
                sources[event["ts_source"]] += 1
                stats["labeled"] += event["label"] is not None
                buffer.append(event)
                kept += 1
                if len(buffer) >= cfg.chunk_rows:
                    writer.write(pd.DataFrame(buffer, columns=EVENT_COLUMNS))
                    buffer = []
                if event_cap and kept >= event_cap:
                    break
        except (OSError, EOFError) as error:
            stats["file_errors"] += 1
            print(f"  warning: could not finish reading {meta['file']}: {error}")
    if buffer:
        writer.write(pd.DataFrame(buffer, columns=EVENT_COLUMNS))
    writer.close()

    total = profile["total_lines"]
    processed = stats["lines_processed"]
    non_blank = max(1, stats["parsed"] + stats["unparsed"])
    return {
        "lines_processed": processed,
        "lines_total": total,
        "coverage": processed / total if total else 0.0,
        "events": kept,
        "parsed": stats["parsed"],
        "unparsed": stats["unparsed"],
        "unparsed_share": stats["unparsed"] / non_blank,
        "continuation_lines": stats["continuation"],
        "parse_rate": stats["parsed"] / non_blank,
        "timestamp_rate": stats["timestamped"] / non_blank,
        "cleaning": {k: stats[k] for k in ("removed_empty", "removed_banner",
                                           "cleaned_control", "cleaned_whitespace")},
        "file_errors": stats["file_errors"],
        "ts_sources": dict(sources),
        # pseudo-time is only used for windows when no real timestamp exists at all
        "line_order": all_missing_ts,
        "label_kind": "inline" if labeler.kind == "none" and stats["labeled"] else labeler.kind,
        "label_note": labeler.note or ("inline alert tag per line ('-' = non-alert)"
                                       if stats["labeled"] else ""),
        "contiguous_slice": processed < total,
        "large_file": large,
        "seconds": round(time.time() - started, 1),
    }


__all__ = ["run_parse", "parse_file", "parse_time_slice", "line_quotas", "TimeSlice"]
