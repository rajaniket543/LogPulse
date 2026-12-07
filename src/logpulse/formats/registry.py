"""Format registry and auto-detection."""
from __future__ import annotations

import logging
from typing import Iterable, Optional, Union

from . import (android, apache, bgl, hadoop, hdfs, healthapp, hpc, linux, mac, openssh,
               openstack, proxifier, spark, thunderbird, windows, zookeeper)
from .base import LogFormat, ParseContext
from .generic import FORMAT as GENERIC, GenericFormat

log = logging.getLogger("logpulse")

AnyFormat = Union[LogFormat, GenericFormat]

# Order matters for ties: more specific layouts come first.
FORMATS: list[LogFormat] = [m.FORMAT for m in (
    bgl, thunderbird, openstack, zookeeper, hadoop, windows, hdfs, spark, android,
    healthapp, apache, proxifier, linux, mac, openssh, hpc)]

BY_NAME: dict[str, AnyFormat] = {f.name: f for f in FORMATS}
BY_NAME[GENERIC.name] = GENERIC

DETECT_LINES = 2000
MIN_SCORE = 0.5


def preferred_for(dataset: str) -> list[str]:
    return [f.name for f in FORMATS if dataset in f.datasets]


def score_formats(lines: Iterable[str]) -> dict[str, float]:
    """Share of non-blank, non-indented lines that each format parses."""
    sample = [ln.rstrip("\r\n") for ln in lines]
    sample = [ln for ln in sample if ln.strip() and not ln[0].isspace()][:DETECT_LINES]
    if not sample:
        return {f.name: 0.0 for f in FORMATS}
    scores = {}
    for fmt in FORMATS:
        ctx = ParseContext()
        scores[fmt.name] = sum(fmt.parse(ln, ctx) is not None for ln in sample) / len(sample)
    return scores


def detect(lines: Iterable[str], hint: Optional[str] = None) -> tuple[AnyFormat, float]:
    """Pick the best format; a dataset-name hint breaks near-ties."""
    scores = score_formats(lines)
    best = max(FORMATS, key=lambda f: scores[f.name])
    best_score = scores[best.name]
    for name in preferred_for(hint or ""):
        if scores[name] >= best_score - 0.02 and scores[name] >= MIN_SCORE:
            return BY_NAME[name], scores[name]
    if best_score < MIN_SCORE:
        return GENERIC, best_score
    return best, best_score
