"""Streaming replay: events in, window by window, with only what has already happened.

The engine loads what training produced (baselines, pattern limits, level thresholds, the
fitted model, VM limits, the templates seen before) and then consumes events in order. It never
reads ahead: a decision at time t depends only on events up to t.
"""
from __future__ import annotations

import re
import time as clock
from collections import Counter
from pathlib import Path
from typing import Any, Iterator, Optional

import numpy as np
import pandas as pd

from . import recommend, risk
from .aggregate import service_of
from .anomaly import METRICS
from .artifacts import load_json
from .latency import LatencyBaseline, endpoints
from .templates import KEY_EVENT_PATTERN, mask

HISTORY = 1100  # windows kept for the model's features (its longest memory is 1000)
KEY_EVENT_RE = re.compile(KEY_EVENT_PATTERN)
INSTANCE_RE = re.compile(r"\[instance: ([0-9a-f]{8}-[0-9a-f\-]{27})\]")
COUNTS = ["volume", "errors", "fatals", "warns", "key_events", "restarts", "timeouts", "retries",
          "connection_failures", "slow_requests", "resource_pressure", "new_templates"]
TYPE_COLUMNS = {"restart": "restarts", "timeout": "timeouts", "retry": "retries",
                "connection_failure": "connection_failures", "slow_request": "slow_requests",
                "resource_pressure": "resource_pressure"}


class Engine:
    def __init__(self, reports: Path, processed: Path, dataset: str,
                 start: Optional[pd.Timestamp] = None) -> None:
        self.dataset = dataset
        self.summary = load_json(reports / dataset / "summary.json")
        folder = processed / dataset
        grid = self.summary["grid"]
        self.width = float(grid["width"])
        history = pd.read_csv(folder / "windows.csv", parse_dates=["start"])
        self.origin = float((history["start"].iloc[0] - pd.Timestamp(0)).total_seconds())
        self.detector = load_json(folder / "detector.json")
        self.bounds = (load_json(folder / "predictions.json") or {}).get("pattern_limits", {})
        self.levels = load_json(folder / "levels.json") or {}
        self.latency = LatencyBaseline.from_dict(self.summary["templates"]["latency"])
        meta = load_json(folder / "stream_meta.json") or {}
        self.template_map: dict[str, int] = {}
        self.patterns_of: list[tuple[re.Pattern, int]] = []
        if (folder / "templates.csv").is_file():  # shapes learned in training, for raw lines
            known = pd.read_csv(folder / "templates.csv", keep_default_na=False)
            for r in known.itertuples():
                self.template_map.setdefault(mask(str(r.example)), int(r.template_id))
                shape = re.escape(str(r.template)).replace(re.escape("<*>"), r"\S+?")
                self.patterns_of.append((re.compile(shape + r"$"), int(r.template_id)))
        self.seen = set(meta.get("known_templates", []))
        self.next_template = int(meta.get("next_template", 1))
        self.model = None
        self.vm_model = None
        if (folder / "model.joblib").is_file():
            import joblib

            self.model = joblib.load(folder / "model.joblib")
        vm = load_json(folder / "vm_risk.json")
        if vm:
            self.vm_model = vm["model"]
            self.vm_states = self.levels.get("states", {})
        # everything strictly before the replay starts is history
        self.index = None
        first = start if start is not None else None
        if first is not None:
            first_index = int(((first - pd.Timestamp(0)).total_seconds() - self.origin) // self.width)
        else:
            first_index = len(history)
        past = history.iloc[:first_index].tail(HISTORY)
        self.history = past[[*COUNTS, "unique_templates", "error_rate", "warn_rate",
                             "latency_ratio_p95"]].to_dict("records")
        self.first_index = first_index
        comp = folder / "agg_components.parquet"
        self.components: list[dict] = []
        if comp.is_file():
            table = pd.read_parquet(comp, columns=["window", "component", "events", "errors"])
            table = table[(table["window"] < first_index) & (table["window"] >= first_index - HISTORY)]
            self.components = table.to_dict("records")
        self.ewma = {name: [self.detector["baseline"][name][0],
                            self.detector["baseline"][name][1] ** 2] for name in METRICS}
        for row in self.history:
            self._elevated(row)  # warm the moving averages on the past
        self.run_length = 0
        self.level = "Low"
        self.first_warning: Optional[float] = None
        self.now: Optional[float] = None
        self.feed: list[dict] = []
        self.cards: list[dict] = []
        self.vms: dict[str, dict] = {}
        self.processed_events = 0
        self.warning_count = 0
        self._reset_window()

    # ------------------------------------------------------------ events

    def _reset_window(self) -> None:
        self.counts: Counter = Counter()
        self.templates: set[int] = set()
        self.by_component: dict[str, list[int]] = {}
        self.ratios: list[float] = []
        self.lines: list[tuple[int, str, str]] = []  # (severity, file:line, text)

    def template_of(self, message: str) -> int:
        """For raw lines (the log tailer): a known shape, else a new template."""
        key = mask(message)
        if key not in self.template_map:
            found = next((t for pattern, t in self.patterns_of if pattern.match(key)), None)
            if found is None:
                found, self.next_template = self.next_template, self.next_template + 1
            self.template_map[key] = found
        return self.template_map[key]

    def push(self, event: dict[str, Any]) -> list[dict]:
        """Consume one event (in time order); returns what happened because of it."""
        before = len(self.feed)
        ts = float(event["ts"])
        window = int((ts - self.origin) // self.width)
        if self.index is None:
            self.index = window
        if window - self.index > HISTORY:  # a very long silence: do not walk through it
            self.history, self.components, self.run_length = [], [], 0
            self.index = window
            self._reset_window()
        while window > self.index:  # every window that ended before this event
            self._close_window()
        self.now = ts
        self.processed_events += 1
        level = event.get("level") or "UNKNOWN"
        message = event.get("message") or ""
        template = event.get("template_id")
        if template is None or pd.isna(template):
            template = self.template_of(message)
        template = int(template)
        error = level in ("ERROR", "FATAL")
        self.counts.update(volume=1, errors=int(error), fatals=int(level == "FATAL"),
                           warns=int(level == "WARN"),
                           key_events=int(bool(KEY_EVENT_RE.search(message))))
        for name in str(event.get("event_types") or "").split(","):
            if name in TYPE_COLUMNS:
                self.counts[TYPE_COLUMNS[name]] += 1
        if template not in self.seen:
            self.seen.add(template)
            self.counts["new_templates"] += 1
        self.templates.add(template)
        service = service_of(event.get("component") or "(none)")
        entry = self.by_component.setdefault(service, [0, 0])
        entry[0] += 1
        entry[1] += int(error)
        latency = event.get("latency_ms")
        if latency is not None and not pd.isna(latency):
            name = endpoints(pd.Series([message]))
            self.ratios.append(float(self.latency.ratio(name, np.array([float(latency)]))[0]))
        where = f"{event.get('source_file')}:{event.get('line_no')}"
        severity = 2 if error else 1 if level == "WARN" else 0
        if severity or len(self.lines) < 3:
            self.lines.append((severity, where, message[:200]))
            self.lines = sorted(self.lines, key=lambda r: -r[0])[:3]
        if self.vm_model:
            self._vm(ts, message, where)
        return self.feed[before:]

    def finish(self) -> None:
        if self.index is not None:
            self._close_window()

    # ------------------------------------------------------------ windows

    def _row(self) -> dict[str, float]:
        row = {name: float(self.counts[name]) for name in COUNTS}
        volume = max(row["volume"], 1.0)
        row["error_rate"] = row["errors"] / volume
        row["warn_rate"] = row["warns"] / volume
        row["key_rate"] = row["key_events"] / volume
        row["unique_templates"] = float(len(self.templates))
        row["latency_n"] = float(len(self.ratios))
        row["latency_ratio_p95"] = float(np.quantile(self.ratios, 0.95)) if self.ratios else np.nan
        return row

    def _elevated(self, row: dict) -> set[str]:
        """Which signal groups are elevated now, by robust z-score or the moving average."""
        det, groups = self.detector, set()
        volume = row.get("volume", 0) or 0
        for name, (group, _, support) in METRICS.items():
            value = row.get(name)
            if name == "key_rate" and value is None:
                value = (row.get("key_events", 0) or 0) / max(volume, 1)
            if value is None or pd.isna(value) or not volume:
                continue
            median, scale = det["baseline"][name]
            if name == "volume":
                supported = value - median >= det["min_events"]
            else:
                supported = (row.get(support, volume) or 0) >= det["min_events"]
            mean, var = self.ewma[name]
            limit = mean + 4.0 * max(var ** 0.5, scale)
            if supported and (value > limit or (value - median) / scale > det["z_threshold"]):
                groups.add(group)
            clipped = min(value, limit) if supported else value
            delta = clipped - mean
            self.ewma[name] = [mean + 0.1 * delta, 0.9 * (var + 0.1 * delta * delta)]
        return groups

    def _emit(self, kind: str, text: str, when: float, **extra: Any) -> None:
        stamp = str(pd.Timestamp(int(when * 1000), unit="ms"))
        self.feed.append({"time": stamp, "type": kind, "text": text, **extra})
        if kind in ("anomaly", "vm_alarm") or (kind == "level" and extra.get("level") != "Low"):
            self.warning_count += 1
            self.first_warning = when if self.first_warning is None else self.first_warning

    def since_first_warning(self) -> Optional[float]:
        if self.first_warning is None or self.now is None:
            return None
        return max(0.0, self.now - self.first_warning)

    def _close_window(self) -> None:
        index = self.index
        end = self.origin + (index + 1) * self.width
        row = self._row()
        self.history.append(row)
        del self.history[:-HISTORY]
        self.components += [{"window": index, "component": c, "events": e, "errors": x}
                            for c, (e, x) in self.by_component.items()]
        groups = self._elevated(row)
        self.run_length = self.run_length + 1 if groups else 0
        k, needed = self.detector["consecutive_k"], self.detector["min_signals"]
        started = groups and (self.run_length == k or (len(groups) >= needed and self.run_length < k))
        patterns = []
        if self.bounds:
            frame = pd.DataFrame(self.history[-30:])
            values = risk.signals(frame)
            patterns = risk.active(values, self.bounds, len(values) - 1)
        if started:
            self._emit("anomaly", f"anomaly: {', '.join(sorted(groups))} elevated", end,
                       window=index)
        probability, level = self._score(index)
        changed = level != self.level
        if changed:
            self._emit("level", f"risk level {self.level} -> {level}", end, level=level,
                       probability=probability)
            self.level = level
        if started or (changed and level != "Low"):
            self._advise(end, patterns, level)
        self.last = {"index": index, "time": str(pd.Timestamp(int(end), unit="s")), "row": row,
                     "probability": probability, "level": level, "patterns": patterns,
                     "components": dict(self.by_component), "groups": sorted(groups)}
        self.index = index + 1
        self._reset_window()

    def _score(self, index: int) -> tuple[Optional[float], str]:
        if not self.model:
            return None, self._vm_level()
        from . import predict

        rows = pd.DataFrame(self.history)
        offset = index - len(rows) + 1
        parts = pd.DataFrame(self.components, columns=["window", "component", "events", "errors"])
        parts = parts[parts["window"] >= offset].assign(window=lambda f: f["window"] - offset)
        x = predict.features(rows, parts, self.model["burst_level"], self.model["top"])
        probability = float(self.model["model"].risk(x.iloc[[-1]])[0])
        return probability, risk.level_of(probability, self.levels["thresholds"])

    def _advise(self, when: float, patterns: list[dict], level: str) -> None:
        evidence = [{"ref": where, "text": text} for _, where, text in self.lines]
        top = max(self.by_component, key=lambda c: self.by_component[c][1], default="")
        fake = {"id": f"S{len(self.cards) + 1}", "patterns": patterns, "evidence": evidence,
                "level": level}
        for item in recommend.recommend(fake, self.dataset, top, "unknown", weak=True, limit=1):
            self._card(item, when)

    def _card(self, item: dict, when: float) -> None:
        item["time"] = str(pd.Timestamp(int(when), unit="s"))
        if not self.cards or self.cards[-1]["rule"] != item["rule"]:
            self.cards.append(item)
            self._emit("recommendation", f"{item['title']}: {item['steps'][0]}", when,
                       rule=item["rule"])

    # ------------------------------------------------------------ VMs

    def _vm_level(self) -> str:
        levels = [v.get("level", "Low") for v in self.vms.values() if not v.get("built")]
        return "High" if "High" in levels else "Medium" if "Medium" in levels else "Low"

    def _vm(self, ts: float, message: str, where: str) -> None:
        match = INSTANCE_RE.search(message)
        if match:
            vm = self.vms.get(match.group(1))
            if vm is None and "Attempting claim" in message:
                vm = self.vms[match.group(1)] = {"claim": ts, "line": where, "text": message}
            if vm is not None and "VM Started" in message:
                vm["started"] = ts
            if vm is not None and "seconds to build instance" in message and not vm.get("built"):
                vm["built"] = ts
                if vm.get("rule"):
                    self._emit("vm_done", f"VM {match.group(1)[:8]} finished building after "
                                          f"{ts - vm['claim']:.1f} s", ts)
        model = self.vm_model
        for instance, vm in self.vms.items():
            if vm.get("built") or vm.get("rule") == "build still running":
                continue
            elapsed = ts - vm["claim"]
            rule = None
            if elapsed > model["crossing"]:
                rule = "build still running"
            elif elapsed > model["limit_start"] and "started" not in vm and not vm.get("rule"):
                rule = "no 'VM Started' event yet"
            if rule is None:
                continue
            probability = self.vm_states.get(rule, {}).get("probability", 0.0)
            level = risk.vm_level(probability, self.levels.get("base_rate", 0.01))
            first = not vm.get("rule")
            vm.update(rule=rule, level=level)
            if first:
                self._emit("vm_alarm", f"VM {instance[:8]}: {rule} after {elapsed:.1f} s "
                                       f"({level}, {probability:.0%})", ts, level=level,
                           instance=instance)
                fake = {"id": f"S{len(self.cards) + 1}", "level": level,
                        "patterns": [{"pattern": "stalled_lifecycle"}],
                        "evidence": [{"ref": vm["line"], "text": vm["text"]}]}
                for item in recommend.recommend(fake, self.dataset, "nova-compute", "unknown",
                                                weak=False, limit=1):
                    self._card(item, ts)


def events_of(path: Path) -> Iterator[dict]:
    """The replay slice as event dicts, in time order."""
    frame = pd.read_parquet(path)
    seconds = (frame["ts"] - pd.Timestamp(0)).dt.total_seconds()
    for row, ts in zip(frame.to_dict("records"), seconds):
        row["ts"] = ts
        yield row


def engine_for(reports: Path, processed: Path, dataset: str) -> tuple[Engine, Path]:
    path = processed / dataset / "stream_slice.parquet"
    if not path.is_file():
        raise FileNotFoundError(f"no replay slice for {dataset}: run `make analyze` first")
    start = pd.read_parquet(path, columns=["ts"])["ts"].iloc[0]
    return Engine(reports, processed, dataset, start), path


def replay(reports: Path, processed: Path, dataset: str, speed: float = 0.0,
           limit: Optional[int] = None) -> Engine:
    """Print what happens while replaying. speed: windows per second, 0 = as fast as possible."""
    engine, path = engine_for(reports, processed, dataset)
    shown = windows = 0
    index = None
    for number, event in enumerate(events_of(path)):
        if limit and number >= limit:
            break
        engine.push(event)
        if speed and index is not None and engine.index != index:
            clock.sleep(min(engine.index - index, speed) / speed)
        index = engine.index
        for item in engine.feed[shown:]:
            since = engine.since_first_warning()
            tail = "" if since is None else f"  [{since:,.0f} s since first warning]"
            print(f"{item['time']}  {item['type']:<14} {item['text'][:120]}{tail}")
        shown = len(engine.feed)
    engine.finish()
    windows = (engine.index or 0) - engine.first_index
    print(f"replayed {engine.processed_events:,} events in {windows:,} windows: "
          f"{engine.warning_count} warnings, {len(engine.cards)} recommendation cards")
    return engine


__all__ = ["Engine", "events_of", "engine_for", "replay"]
