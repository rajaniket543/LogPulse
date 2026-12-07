"""`datasets verify`: check what is on disk by content and write data/manifest.json."""
from __future__ import annotations

import json
import re
import time
from typing import Any

from .discover import (KNOWN_DATASETS, ROLES, Dataset, discover, manifest_path, profile)
from .formats import preferred_for
from .io import SCHEMA_VERSION
from .labels import load_labeler

SAMPLE_RE = re.compile(r"_2k\.log$", re.IGNORECASE)
INLINE_LABELS = {"BGL": "inline: first token ('-' = non-alert)",
                 "Thunderbird": "inline: first token ('-' = non-alert)"}


def is_sample_only(ds: Dataset) -> bool:
    """Loghub publishes 2,000-line excerpts named *_2k.log next to the full downloads."""
    return bool(ds.files) and all(SAMPLE_RE.search(p.name) for p in ds.files)


def label_source(ds: Dataset) -> str:
    if ds.name in INLINE_LABELS:
        return INLINE_LABELS[ds.name]
    kind = load_labeler(ds).kind
    if kind == "none":
        return "none found"
    files = ", ".join(p.name for p in ds.label_files)
    return f"{kind}" + (f" ({files})" if files else "")


def _entry(ds: Dataset) -> dict[str, Any]:
    info = profile(ds, quiet=True)
    for item, path in zip(info["files"], ds.files):
        item["mtime_ns"] = path.stat().st_mtime_ns
    expected = preferred_for(ds.name)
    notes = []
    labels = label_source(ds)
    wrong = [f for f in info["files"] if expected and f["format"] not in expected]
    if not ds.files:
        status = "partial" if ds.archives else "missing"
        notes.append("only archives; extract them" if ds.archives else "no log files")
    elif wrong:
        status = "mismatch"
        notes += [f"{f['file']}: content looks like {f['format']}, expected "
                  f"{'/'.join(expected)}" for f in wrong]
    elif is_sample_only(ds):
        status = "partial"
        notes.append("only the Loghub 2k-line sample, not the full dataset")
        if labels == "none found" and ds.name == "OpenStack":
            notes.append("no anomaly labels, so no labelled validation is possible")
    else:
        status = "found"
    return {"status": status, "role": ROLES.get(ds.name, "other"), "path": str(ds.path),
            "label_source": labels, "notes": notes, "files": info["files"]}


def verify(raw_dir: str) -> dict[str, Any]:
    found = discover(raw_dir)
    entries = {name: _entry(found[name]) for name in found}
    manifest = {"schema_version": SCHEMA_VERSION, "raw_dir": str(raw_dir),
                "generated": time.strftime("%Y-%m-%d %H:%M:%S"), "datasets": entries,
                "missing": [n for n in KNOWN_DATASETS if n not in entries]}
    path = manifest_path(raw_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=1))
    return manifest


def show(manifest: dict[str, Any]) -> None:
    order = {"primary": 0, "secondary": 1, "other": 2}
    entries = sorted(manifest["datasets"].items(), key=lambda kv: (order[kv[1]["role"]], kv[0]))
    print(f"{'dataset':<11}{'status':<10}{'role':<11}{'file':<22}{'bytes':>12}{'lines':>10}  "
          f"{'detected format':<18}label source")
    for name, entry in entries:
        for i, item in enumerate(entry["files"] or [{}]):
            head = (f"{name:<11}{entry['status']:<10}{entry['role']:<11}" if i == 0
                    else " " * 32)
            detected = (f"{item['format']} ({item['format_score']:.2f})" if item else "-")
            print(f"{head}{item.get('file', '-'):<22}{item.get('bytes', 0):>12,}"
                  f"{item.get('lines', 0):>10,}  {detected:<18}"
                  f"{entry['label_source'] if i == 0 else ''}")
        print(f"{'':<11}path: {entry['path']}")
        for note in entry["notes"]:
            print(f"{'':<11}note: {note}")
    if manifest["missing"]:
        print(f"\nmissing: {', '.join(manifest['missing'])}")
    print(f"manifest: {manifest_path(manifest['raw_dir'])}")
