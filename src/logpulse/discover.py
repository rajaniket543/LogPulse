"""Find datasets under data/raw and profile their files."""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from itertools import islice
from pathlib import Path
from typing import Any

from .formats import ParseContext, detect
from .io import count_lines, iter_lines

KNOWN_DATASETS = [
    "HDFS_v1", "HDFS_v2", "HDFS_v3", "Hadoop", "Spark", "Zookeeper", "OpenStack", "BGL",
    "HPC", "Thunderbird", "Windows", "Linux", "Mac", "Android_v1", "Android_v2",
    "HealthApp", "Apache", "OpenSSH", "Proxifier",
]
ALIASES = {"hdfs": "HDFS_v1", "hdfs1": "HDFS_v1", "hdfs2": "HDFS_v2", "hdfs3": "HDFS_v3",
           "hdfsv3tracebench": "HDFS_v3", "tracebench": "HDFS_v3", "android": "Android_v1",
           "ssh": "OpenSSH", "openssh2k": "OpenSSH"}
ROLES = {"OpenStack": "primary", "BGL": "secondary"}
ARCHIVE_SUFFIXES = (".zip", ".tar", ".tar.gz", ".tgz", ".7z", ".rar", ".bz2", ".xz")
NON_LOG_SUFFIXES = (".csv", ".md", ".json", ".yaml", ".yml", ".py", ".sh", ".pdf", ".png",
                    ".jpg", ".parquet", ".html", ".xlsx", ".npz", ".pkl")
LABEL_NAME_RE = re.compile(r"label", re.IGNORECASE)


@dataclass
class Dataset:
    name: str
    path: Path
    files: list[Path] = field(default_factory=list)
    label_files: list[Path] = field(default_factory=list)
    archives: list[Path] = field(default_factory=list)
    role: str = "other"
    manifest: dict[str, Any] = field(default_factory=dict)


def _squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def canonical_name(folder: str) -> str:
    """Map a folder name to a known dataset name; unknown folders keep their own name."""
    key = _squash(folder)
    for name in KNOWN_DATASETS:
        if _squash(name) == key:
            return name
    return ALIASES.get(key, folder)


def _is_log_file(path: Path, dataset: str) -> bool:
    name = path.name.lower()
    if name.startswith(".") or LABEL_NAME_RE.search(name) or name.startswith("readme"):
        return False
    if name.endswith(ARCHIVE_SUFFIXES):
        return False
    if name.endswith(".csv"):
        # TraceBench (HDFS_v3) ships its traces as CSV
        return dataset == "HDFS_v3"
    return not name.endswith(NON_LOG_SUFFIXES)


def scan_folder(folder: Path) -> Dataset:
    ds = Dataset(canonical_name(folder.name), folder)
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        rel = path.relative_to(folder)
        if any(part.startswith(".") or part == "__MACOSX" for part in rel.parts):
            continue
        name = path.name.lower()
        if LABEL_NAME_RE.search(name) and not name.endswith(ARCHIVE_SUFFIXES):
            ds.label_files.append(path)
        elif name.endswith(ARCHIVE_SUFFIXES):
            ds.archives.append(path)
        elif "preprocessed" in (p.lower() for p in rel.parts[:-1]):
            continue
        elif _is_log_file(path, ds.name):
            ds.files.append(path)
    return ds


def manifest_path(raw_dir: str | Path) -> Path:
    return Path(raw_dir).parent / "manifest.json"


def _read_manifest(raw_dir: str | Path) -> dict[str, Any]:
    try:
        data = json.loads(manifest_path(raw_dir).read_text())
        return data["datasets"] if data.get("raw_dir") == str(raw_dir) else {}
    except (OSError, ValueError, KeyError):
        return {}


def discover(raw_dir: str | Path) -> dict[str, Dataset]:
    root = Path(raw_dir)
    if not root.is_dir():
        return {}
    found: dict[str, Dataset] = {}
    manifest = _read_manifest(raw_dir)
    for folder in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith(".")):
        ds = scan_folder(folder)
        ds.role = ROLES.get(ds.name, "other")
        ds.manifest = manifest.get(ds.name, {})
        if ds.files or ds.archives:
            found[ds.name] = ds
    return found


def missing(found: dict[str, Dataset]) -> list[str]:
    return [n for n in KNOWN_DATASETS if n not in found or not found[n].files]


def _tail_lines(path: Path, size: int = 65536) -> list[str]:
    if path.suffix == ".gz":
        return []
    with open(path, "rb") as handle:
        handle.seek(max(0, path.stat().st_size - size))
        return handle.read().decode("utf-8", errors="replace").splitlines()[1:]


def profile(ds: Dataset, quiet: bool = False) -> dict[str, Any]:
    """Cheap per-file facts: sizes, line counts, detected format, head/tail time range."""
    files, previous = [], None
    known = {item["file"]: item for item in ds.manifest.get("files", [])}
    for path in ds.files:
        item = known.get(str(path.relative_to(ds.path)))
        stat = path.stat()
        if item and (item.get("bytes"), item.get("mtime_ns")) == (stat.st_size, stat.st_mtime_ns):
            files.append(dict(item))  # unchanged since `datasets verify`
            continue
        head = list(islice(iter_lines(path), 2000))
        fmt, score = detect(head, ds.name)
        ctx = ParseContext()
        stamps = [r.ts for r in (fmt.parse(ln, ctx) for ln in head[:50] + _tail_lines(path)[-50:])
                  if r is not None and r.ts is not None]
        files.append({
            "file": str(path.relative_to(ds.path)),
            "bytes": path.stat().st_size,
            "lines": count_lines(path),
            "format": fmt.name,
            "format_score": round(score, 3),
            "format_verified": fmt.verified,
            "ts_min": min(stamps) if stamps else None,
            "ts_max": max(stamps) if stamps else None,
        })
        if fmt.name != previous and not quiet:
            print(f"  format for {files[-1]['file']}: {fmt.name} (score {score:.2f})")
            previous = fmt.name
    stamps_lo = [f["ts_min"] for f in files if f["ts_min"] is not None]
    stamps_hi = [f["ts_max"] for f in files if f["ts_max"] is not None]
    return {
        "dataset": ds.name,
        "files": files,
        "total_bytes": sum(f["bytes"] for f in files),
        "total_lines": sum(f["lines"] for f in files),
        "formats": sorted({f["format"] for f in files}),
        "ts_min_estimate": min(stamps_lo) if stamps_lo else None,
        "ts_max_estimate": max(stamps_hi) if stamps_hi else None,
        "label_files": [str(p.relative_to(ds.path)) for p in ds.label_files],
        "archives": [str(p.relative_to(ds.path)) for p in ds.archives],
    }


def as_dict(ds: Dataset) -> dict[str, Any]:
    return asdict(ds)
