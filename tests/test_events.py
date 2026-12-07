from __future__ import annotations

from collections import Counter

import numpy as np
import pandas as pd

from logpulse import anomaly
from logpulse.agent import run_dataset
from logpulse.config import Config
from logpulse.datasets import verify
from logpulse.discover import discover, profile
from logpulse.events import classify, clean_line, error_code_from_text
from logpulse.io import EVENT_SUFFIX, EventWriter
from logpulse.latency import LatencyBaseline, endpoints
from logpulse.split import make_split
from logpulse.metrics import choose_window
from logpulse.synthetic import render, stream


def test_cleaning():
    stats: Counter = Counter()
    assert clean_line("\x1b[31mERROR\x1b[0m   bad\x00 thing", stats) == "ERROR bad thing"
    assert clean_line("\tat a.B.run(B.java:1)", stats) == "\tat a.B.run(B.java:1)"
    assert clean_line("   ", stats) is None
    assert clean_line("==========", stats) is None
    assert clean_line("--- log rotated ---", stats) is None
    assert clean_line("- 1117838570 x", stats) == "- 1117838570 x"
    assert (stats["removed_empty"], stats["removed_banner"]) == (1, 2)


def test_event_types():
    cases = {
        "Connection refused, retrying": ("INFO", "retry,connection_failure"),
        "request timed out": ("WARN", "warning,timeout"),
        "service restarting": ("INFO", "restart"),
        "Out of memory: kill process 1": ("INFO", "resource_pressure"),
        "failed to allocate memory": ("ERROR", "error,resource_pressure"),
        "Total memory: 64172 MB, used: 512 MB": ("INFO", ""),
        "VM Started (Lifecycle Event)": ("INFO", ""),
        "rts: bad message header: invalid cpu, type=3": ("FATAL", "error"),
        "couldn't obtain the vcpu count: cpu affinity is not supported": ("WARN", "warning"),
        "memory allocation failure": ("INFO", "resource_pressure"),
    }
    frame = pd.DataFrame({"message": list(cases), "level": [v[0] for v in cases.values()],
                          "latency_ms": None, "error_code": None})
    assert classify(frame, 100.0) == [v[1] for v in cases.values()]
    slow = pd.DataFrame({"message": ["a", "b"], "level": "INFO", "latency_ms": [50.0, 500.0],
                         "error_code": [None, "503"]})
    assert classify(slow, 100.0) == ["", "error,slow_request"]


def test_error_codes():
    assert error_code_from_text("OSError [Errno 111] refused") == "errno 111"
    assert error_code_from_text("process exited with status 137") == "exit 137"
    assert error_code_from_text("exit code 0") is None


def test_categories():
    assert anomaly.categorize({"errors"}) == ["error spike"]
    assert anomaly.categorize({"errors", "slow_requests"})[0] == "response-time increase"
    assert anomaly.categorize({"latency_ratio_p95", "resource_pressure"})[0].startswith("resource")
    assert anomaly.categorize({"volume"}) == ["volume/novelty change"]


def test_sparse_data_gets_wider_windows():
    assert choose_window(887, Config(), 2000) == 2
    assert choose_window(887, Config(), 1_000_000) == 1


def put(tmp_path, dataset, name, text):
    folder = tmp_path / "raw" / dataset
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(text)


def test_verify_statuses_and_manifest(tmp_path):
    events = stream(40, 60, 2)
    put(tmp_path, "BGL", "synthetic_BGL_2k.log", render("bgl", events))
    put(tmp_path, "Spark", "synthetic_Spark.log", render("apache", events))
    put(tmp_path, "Apache", "synthetic_Apache.log", render("apache", events))
    manifest = verify(str(tmp_path / "raw"))
    status = {name: entry["status"] for name, entry in manifest["datasets"].items()}
    assert status == {"BGL": "partial", "Spark": "mismatch", "Apache": "found"}
    assert manifest["datasets"]["BGL"]["role"] == "secondary"
    assert (tmp_path / "manifest.json").is_file()
    ds = discover(str(tmp_path / "raw"))["Apache"]
    assert ds.manifest["files"] and profile(ds)["total_lines"] == len(events)


def test_selfcheck_retries_with_a_better_parser(tmp_path):
    head = render("apache", stream(40, 60, 40))  # > 2,000 lines, so detection picks apache
    tail = "".join(f"2023-11-15 10:{i // 60:02d}:{i % 60:02d} ERROR other {i}\n"
                   for i in range(3000)) * 3
    put(tmp_path, "Mystery", "synthetic_mixed.log", head + tail)
    cfg = Config(raw_dir=str(tmp_path / "raw"), processed_dir=str(tmp_path / "processed"),
                 reports_dir=str(tmp_path / "reports"))
    state = run_dataset("Mystery", cfg)
    assert any(t["decision"] == "accept parser 'generic'" for t in state.trace)
    assert state.parse["timestamp_rate"] > 0.99
    assert (tmp_path / "reports" / "Mystery" / "pipeline_trace.md").is_file()


def test_latency_baseline_is_robust_to_bimodal_endpoints():
    names = np.array(['GET /meta'] * 100 + ['POST /servers'] * 100, dtype=object)
    values = np.array([1.0] * 60 + [250.0] * 40 + [500.0] * 100)
    base = LatencyBaseline.learn(names, values)
    probe = np.array(['GET /meta', 'POST /servers', 'POST /servers'], dtype=object)
    latency = np.array([250.0, 500.0, 5000.0])
    assert base.ratio(probe, latency).tolist() == [1.0, 1.0, 10.0]
    assert base.slow(probe, latency).tolist() == [False, False, True]
    messages = pd.Series(['1.2.3.4 "GET /v2/54fadb412c4e40cdbaed9335e4c35a9e/servers/'
                          '544fd51c-4edc-4780-baae-ba1d80a0acfc HTTP/1.1" status: 200', "no call"])
    assert endpoints(messages).tolist() == ["GET /v2/<id>/servers/<id>", ""]


def test_file_split_holds_out_a_share_of_events_not_of_time(tmp_path):
    frame = pd.DataFrame({"source_file": ["normal.log"] * 100 + ["abnormal.log"],
                          "ts": list(range(90)) + [10_000 + i for i in range(10)] + [5]})
    frame["ts"] = pd.to_datetime(frame["ts"], unit="s")
    frame["line_no"] = range(1, len(frame) + 1)
    writer = EventWriter(tmp_path / f"events{EVENT_SUFFIX}")
    writer.write(frame)
    writer.close()
    ranges = {"normal.log": (0.0, 10_009.0), "abnormal.log": (5.0, 5.0)}
    split = make_split(ranges, True, Config(), tmp_path / f"events{EVENT_SUFFIX}")
    assert split.kind == "files" and split.cutoff < 100  # time-based would be about 8,000
