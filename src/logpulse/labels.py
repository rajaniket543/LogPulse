"""External ground-truth labels (BGL/Thunderbird labels are inline and need nothing here)."""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .discover import Dataset

APP_RE = re.compile(r"application_\d+_\d+")
UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
BLOCK_RE = re.compile(r"blk_-?\d+")


@dataclass
class Labeler:
    """Assigns (label, raw_label) to an event; label stays None when nothing is known."""

    kind: str = "none"
    blocks: dict[str, str] = field(default_factory=dict)
    apps: dict[str, str] = field(default_factory=dict)
    instances: set[str] = field(default_factory=set)
    note: str = ""

    def assign(self, rel_path: str, message: str,
               entity: Optional[str]) -> tuple[Optional[int], Optional[str]]:
        if self.kind == "hdfs_block":
            blk = BLOCK_RE.search(message)
            raw = self.blocks.get(blk.group(0)) if blk else None
            return (None, None) if raw is None else (int(raw.lower() != "normal"), raw)
        if self.kind == "hadoop_app":
            app = APP_RE.search(rel_path)
            raw = self.apps.get(app.group(0)) if app else None
            return (None, None) if raw is None else (int(raw.lower() != "normal"), raw)
        if self.kind == "openstack_instance":
            if entity in self.instances or any(u in self.instances
                                               for u in UUID_RE.findall(message)):
                return 1, "anomalous_instance"
            return 0, "normal"
        if self.kind == "filename":
            name = rel_path.lower()
            if re.search(r"abnormal|anomal|fail|fault|error", name):
                return 1, "abnormal_file"
            if "normal" in name:
                return 0, "normal_file"
        return None, None


def _hdfs_blocks(path: Path) -> dict[str, str]:
    with open(path, newline="", errors="replace") as handle:
        return {row[0]: row[1] for row in csv.reader(handle)
                if len(row) >= 2 and row[0].startswith("blk_")}


def _hadoop_apps(path: Path) -> dict[str, str]:
    """Parses sections such as `Normal:` / `Machine down:` followed by `+ application_...`."""
    apps, category = {}, "Normal"
    for line in path.read_text(errors="replace").splitlines():
        text = line.strip()
        if text.endswith(":"):
            category = text[:-1].strip()
        elif app := APP_RE.search(text):
            apps[app.group(0)] = category
    return apps


def load_labeler(ds: Dataset) -> Labeler:
    by_name = {p.name.lower(): p for p in ds.label_files}
    if ds.name in ("HDFS_v1", "HDFS_v2") and "anomaly_label.csv" in by_name:
        return Labeler("hdfs_block", blocks=_hdfs_blocks(by_name["anomaly_label.csv"]),
                       note="block-level labels propagated to every line naming the block")
    if ds.name == "Hadoop":
        for name, path in by_name.items():
            if name.endswith(".txt") and (apps := _hadoop_apps(path)):
                return Labeler("hadoop_app", apps=apps,
                               note="CAVEAT: job-level labels; every line of a failed job "
                                    "counts as positive, including healthy ones")
    if ds.name == "OpenStack":
        for path in ds.label_files:
            ids = set(UUID_RE.findall(path.read_text(errors="replace")))
            if ids:
                return Labeler("openstack_instance", instances=ids,
                               note="lines naming an injected-anomaly VM instance are positive")
        if any("abnormal" in p.name.lower() for p in ds.files):
            return Labeler("filename", note="CAVEAT: labels derived from file names only")
    if ds.name == "HDFS_v3":
        if any(re.search(r"normal|fail|fault", str(p.relative_to(ds.path)).lower())
               for p in ds.files):
            return Labeler("filename", note="CAVEAT: labels derived from file/folder names")
    return Labeler()
