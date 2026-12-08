"""Streaming file access, the event schema, chunked event storage and progress bars."""
from __future__ import annotations

import gzip
import sys
from pathlib import Path
from typing import IO, Iterable, Iterator, Optional

import numpy as np
import pandas as pd

try:
    import pyarrow as pa
    import pyarrow.parquet as pq
except ImportError:  # pragma: no cover - depends on environment
    pa = pq = None

try:
    from tqdm import tqdm
except ImportError:  # pragma: no cover
    tqdm = None

# Stable output schema consumed by Day 2.
EVENT_COLUMNS = [
    "dataset", "source_file", "line_no", "ts", "ts_source", "level", "component",
    "host_or_node", "pid", "entity_id", "message", "template_id", "label", "raw_label",
    "latency_ms", "error_code", "resource", "event_types", "request_id",
]
SCHEMA_VERSION = 3
STRING_COLUMNS = ["dataset", "source_file", "ts_source", "level", "component",
                  "host_or_node", "entity_id", "message", "raw_label",
                  "error_code", "resource", "event_types", "request_id"]
MAX_LINE_CHARS = 8000
EVENT_SUFFIX = ".parquet" if pq is not None else ".csv.gz"


def open_text(path: Path) -> IO[str]:
    """Open plain or gzipped logs, replacing bad bytes instead of failing."""
    if path.suffix == ".gz":
        return gzip.open(path, "rt", encoding="utf-8", errors="replace", newline="\n")
    return open(path, "r", encoding="utf-8", errors="replace", newline="\n")


def iter_lines(path: Path) -> Iterator[str]:
    with open_text(path) as handle:
        for line in handle:
            yield line.rstrip("\r\n")[:MAX_LINE_CHARS]


def count_lines(path: Path) -> int:
    """Fast newline count in 1 MB blocks."""
    opener = gzip.open if path.suffix == ".gz" else open
    total, last = 0, b"\n"
    with opener(path, "rb") as handle:
        while block := handle.read(1 << 20):
            total += block.count(b"\n")
            last = block[-1:]
    return total + (last != b"\n")


def progress(iterable: Iterable, total: Optional[int] = None, desc: str = "") -> Iterable:
    if tqdm is not None:
        return tqdm(iterable, total=total, desc=desc, unit="line", unit_scale=True,
                    leave=False, mininterval=1.0, disable=not sys.stderr.isatty())
    return _plain_progress(iterable, total, desc)


def _plain_progress(iterable: Iterable, total: Optional[int], desc: str) -> Iterator:
    for i, item in enumerate(iterable, 1):
        if i % 200_000 == 0:
            pct = f" ({i / total:.0%})" if total else ""
            print(f"  {desc}: {i:,} lines{pct}", file=sys.stderr)
        yield item


def _arrow_schema():
    kinds = {"line_no": pa.int64(), "ts": pa.timestamp("us"), "pid": pa.int64(),
             "template_id": pa.int32(), "label": pa.int8(), "latency_ms": pa.float64()}
    return pa.schema([(c, kinds.get(c, pa.string())) for c in EVENT_COLUMNS],
                     metadata={"schema_version": str(SCHEMA_VERSION)})


def coerce(frame: pd.DataFrame) -> pd.DataFrame:
    """Force a chunk into the schema's dtypes."""
    out = frame.reindex(columns=EVENT_COLUMNS).copy()
    for col in STRING_COLUMNS:
        out[col] = out[col].astype("object").where(out[col].notna(), None)
    if not np.issubdtype(out["ts"].dtype, np.datetime64):
        secs = pd.to_numeric(out["ts"], errors="coerce")
        out["ts"] = pd.to_datetime((secs.astype("float64") * 1_000_000).round(), unit="us")
    out["ts"] = out["ts"].astype("datetime64[us]")
    for col, dtype in (("line_no", "int64"), ("pid", "Int64"), ("template_id", "Int32"),
                       ("label", "Int8"), ("latency_ms", "float64")):
        out[col] = pd.to_numeric(out[col], errors="coerce").astype(dtype)
    return out


def epoch_seconds(ts: pd.Series) -> np.ndarray:
    """datetime column -> float epoch seconds, NaN for missing."""
    return ((ts - pd.Timestamp(0)) / pd.Timedelta(seconds=1)).to_numpy(dtype=float)


class EventWriter:
    """Appends chunks to one Parquet file (gzip CSV when pyarrow is absent)."""

    def __init__(self, path: Path):
        self.path = path
        self.tmp = path.with_name("." + path.name + ".tmp")
        path.parent.mkdir(parents=True, exist_ok=True)
        self.tmp.unlink(missing_ok=True)
        self._writer = None
        self.rows = 0

    def write(self, frame: pd.DataFrame) -> None:
        if frame.empty:
            return
        frame = coerce(frame)
        if pq is not None:
            if self._writer is None:
                self._writer = pq.ParquetWriter(self.tmp, _arrow_schema())
            self._writer.write_table(pa.Table.from_pandas(
                frame, schema=_arrow_schema(), preserve_index=False))
        else:
            frame.to_csv(self.tmp, mode="a", index=False, header=self.rows == 0,
                         compression="gzip")
        self.rows += len(frame)

    def close(self) -> None:
        """Publish the file atomically so a killed run never leaves a partial cache."""
        if self._writer is not None:
            self._writer.close()
        elif self.rows == 0:
            empty = coerce(pd.DataFrame(columns=EVENT_COLUMNS))
            if pq is not None:
                pq.write_table(pa.Table.from_pandas(
                    empty, schema=_arrow_schema(), preserve_index=False), self.tmp)
            else:
                empty.to_csv(self.tmp, index=False, compression="gzip")
        self.tmp.replace(self.path)


def iter_events(path: Path, columns: Optional[list[str]] = None,
                chunk_rows: int = 50_000) -> Iterator[pd.DataFrame]:
    if path.name.endswith(".parquet"):
        for batch in pq.ParquetFile(path).iter_batches(batch_size=chunk_rows, columns=columns):
            frame = batch.to_pandas()
            if "ts" in frame:
                frame["ts"] = frame["ts"].astype("datetime64[us]")
            yield frame
        return
    parse_dates = ["ts"] if columns is None or "ts" in columns else False
    for frame in pd.read_csv(path, usecols=columns, chunksize=chunk_rows,
                             compression="gzip", parse_dates=parse_dates):
        yield frame
