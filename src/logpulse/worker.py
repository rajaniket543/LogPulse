"""Tail a log directory (read-only) and run each new line through the streaming engine.

    python -m logpulse.worker --dir /logs --dataset OpenStack

Prints one JSON line per warning or recommendation. It never writes into the log directory and
never executes anything. Artifacts (baselines, model, limits) come from an earlier analysis.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Iterator, Optional

import numpy as np
import pandas as pd

from .events import classify, clean_line, error_code_from_text
from .formats import BY_NAME, ParseContext
from .latency import LatencyBaseline, endpoints
from .parse import _in_trace
from .stream import Engine


class Tail:
    """New complete lines of every *.log file in a folder; restarts a file that shrank."""

    def __init__(self, folder: Path, from_start: bool) -> None:
        self.folder = folder
        self.offsets: dict[Path, int] = {}
        self.numbers: dict[Path, int] = {}
        if not from_start:
            for path in sorted(folder.glob("*.log")):
                with open(path, "rb") as handle:
                    self.numbers[path] = sum(block.count(b"\n")
                                             for block in iter(lambda: handle.read(1 << 20), b""))
                self.offsets[path] = path.stat().st_size

    def read(self) -> Iterator[tuple[str, int, str]]:
        for path in sorted(self.folder.glob("*.log")):
            offset = self.offsets.get(path, 0)
            if path.stat().st_size < offset:  # rotated or truncated
                offset, self.numbers[path] = 0, 0
            with open(path, "rb") as handle:
                handle.seek(offset)
                data = handle.read(8 << 20)
            end = data.rfind(b"\n")
            if end < 0:
                continue
            self.offsets[path] = offset + end + 1
            for raw in data[:end].split(b"\n"):
                self.numbers[path] = self.numbers.get(path, 0) + 1
                yield path.name, self.numbers[path], raw.decode("utf-8", "replace").rstrip("\r")[:8000]


class Parser:
    def __init__(self, format_name: str, latency: LatencyBaseline) -> None:
        self.format = BY_NAME[format_name]
        self.context = ParseContext()
        self.latency = latency
        self.pending: Optional[dict[str, Any]] = None
        self.skipped = 0

    def events(self, lines: list[tuple[str, int, str]]) -> list[dict[str, Any]]:
        out, stats = [], __import__("collections").Counter()
        for source, number, line in lines:
            text = clean_line(line, stats)
            record = None if text is None else self.format.parse(text, self.context)
            if record is None or record.ts is None:
                self.skipped += 1
                continue
            if _in_trace(record, self.pending):
                self.pending["_trace"] = True
                continue
            event = {"source_file": source, "line_no": number, "ts": record.ts,
                     "level": record.level, "component": record.component,
                     "message": record.message[:4000], "pid": record.pid,
                     "latency_ms": record.latency_ms, "error_code": record.error_code
                     or error_code_from_text(record.message), "template_id": None}
            self.pending = event
            out.append(event)
        if out:
            frame = pd.DataFrame(out)
            slow = np.zeros(len(frame), dtype=bool)
            values = pd.to_numeric(frame["latency_ms"], errors="coerce").to_numpy(dtype=float)
            has = np.isfinite(values)
            if has.any():
                slow[has] = self.latency.slow(endpoints(frame["message"][has]), values[has])
            for event, types in zip(out, classify(frame, slow)):
                event["event_types"] = types
        return out


def run(folder: Path, root: Path, dataset: str, from_start: bool = False, once: bool = False,
        interval: float = 1.0, out=sys.stdout) -> Engine:
    engine = Engine(root / "reports", root / "data" / "processed", dataset)
    summary = engine.summary
    parser = Parser(next(iter(summary["formats"])), engine.latency)
    tail = Tail(folder, from_start)
    shown = 0
    print(json.dumps({"type": "started", "watching": str(folder), "dataset": dataset}),
          file=out, flush=True)
    while True:
        for event in parser.events(list(tail.read())):
            engine.push(event)
        for item in engine.feed[shown:]:
            print(json.dumps(item), file=out, flush=True)
        shown = len(engine.feed)
        if once:
            engine.finish()
            for item in engine.feed[shown:]:
                print(json.dumps(item), file=out, flush=True)
            print(json.dumps({"type": "done", "events": engine.processed_events,
                              "unparsed_lines": parser.skipped,
                              "warnings": engine.warning_count}), file=out, flush=True)
            return engine
        time.sleep(interval)


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="logpulse.worker", description=__doc__.split("\n")[0])
    parser.add_argument("--dir", required=True, help="folder with *.log files (read only)")
    parser.add_argument("--dataset", default="OpenStack", help="whose trained artifacts to use")
    parser.add_argument("--root", default=os.environ.get("LOGPULSE_BUNDLE", "."),
                        help="folder holding reports/ and data/processed/")
    parser.add_argument("--from-start", action="store_true", help="read existing content too")
    parser.add_argument("--once", action="store_true", help="read what is there, then exit")
    args = parser.parse_args(argv)
    try:
        run(Path(args.dir), Path(args.root), args.dataset, args.from_start, args.once)
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
