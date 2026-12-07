from __future__ import annotations

import calendar
import json

import pandas as pd
import pytest

from logpulse.agent import run_dataset
from logpulse.cli import main
from logpulse.config import Config
from logpulse.discover import discover, profile
from logpulse.io import EVENT_COLUMNS, iter_events
from logpulse.labels import load_labeler
from logpulse.parse import line_quotas, parse_time_slice, run_parse
from logpulse.synthetic import render, stream, write_demo


def config(tmp_path, **kwargs):
    return Config(raw_dir=str(tmp_path / "raw"), processed_dir=str(tmp_path / "processed"),
                  reports_dir=str(tmp_path / "reports"), **kwargs)


def put(tmp_path, dataset, filename, data):
    folder = tmp_path / "raw" / dataset
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / filename
    path.write_bytes(data if isinstance(data, bytes) else data.encode())
    return path


def parse(tmp_path, dataset, **kwargs):
    cfg = config(tmp_path, **kwargs)
    ds = discover(cfg.raw_dir)[dataset]
    out = tmp_path / "events.parquet"
    stats = run_parse(ds, profile(ds), cfg, out)
    return stats, pd.concat(iter_events(out), ignore_index=True)


def test_continuations_bad_bytes_and_unparseable_lines(tmp_path):
    head = "2015-10-18 18:01:47,978 INFO [main] org.apache.A: fine\n"
    body = (head * 20).encode() + (
        b"2015-10-18 18:01:48,000 ERROR [main] org.apache.A: failed\n"
        b"java.io.IOException: broken \xff\xfe\n\tat org.apache.A.run(A.java:1)\n"
        b"Caused by: x\n???garbage???\n\n")
    put(tmp_path, "Hadoop", "synthetic_a.log", body)
    stats, events = parse(tmp_path, "Hadoop")
    assert list(events.columns) == EVENT_COLUMNS
    assert (stats["events"], stats["continuation_lines"], stats["unparsed"]) == (22, 3, 1)
    assert "IOException" in events.iloc[20]["message"]
    assert events.iloc[21]["level"] == "UNKNOWN" and events.iloc[21]["ts_source"] == "inferred"
    assert stats["lines_processed"] == stats["lines_total"] == 26


def test_no_timestamps_uses_line_order(tmp_path):
    put(tmp_path, "Mystery", "synthetic_x.log", "alpha\nbeta ERROR\n" * 30)
    stats, events = parse(tmp_path, "Mystery")
    assert stats["line_order"] and set(events["ts_source"]) == {"line_order"}


def test_assume_year_and_limits(tmp_path):
    put(tmp_path, "Linux", "synthetic_l.log", render("linux", stream(40, 60, 2)))
    stats, events = parse(tmp_path, "Linux", assume_year=2019, max_lines=50)
    assert stats["lines_processed"] == 50 < stats["lines_total"]
    assert set(events["ts"].dt.year) == {2019}
    _, sampled = parse(tmp_path, "Linux", sample_every=5, max_lines=50)
    assert len(sampled) == 10


def test_time_slice(tmp_path):
    iso = parse_time_slice("2023-11-14T22:20:2023-11-14T22:30")
    assert iso.start == calendar.timegm((2023, 11, 14, 22, 20, 0, 0, 0, 0))
    assert iso.end - iso.start == 600
    assert parse_time_slice("20%:40%").percent
    assert parse_time_slice("2023-11-14:").end is None
    for bad in ("nonsense", "10%:2023-01-01", ":"):
        with pytest.raises(ValueError):
            parse_time_slice(bad)
    put(tmp_path, "Spark", "synthetic_s.log", render("spark", stream(40, 60, 2)))
    _, events = parse(tmp_path, "Spark", time_slice="2023-11-14T22:20:2023-11-14T22:30")
    assert len(events) and events["ts"].min() >= pd.Timestamp("2023-11-14 22:20")
    assert events["ts"].max() <= pd.Timestamp("2023-11-14 22:30")
    stats, events = parse(tmp_path, "Spark", time_slice="50%:60%")
    assert events["line_no"].min() == stats["lines_total"] // 2 + 1


def test_line_quotas():
    assert line_quotas([10, 20], 100) == [10, 20]
    assert line_quotas([1000, 3000], 400) == [100, 300]


def test_external_labels(tmp_path):
    put(tmp_path, "HDFS_v1", "synthetic_h.log", "x\n")
    put(tmp_path, "HDFS_v1", "anomaly_label.csv", "BlockId,Label\nblk_1,Anomaly\nblk_2,Normal\n")
    put(tmp_path, "Hadoop", "synthetic_h.log", "x\n")
    put(tmp_path, "Hadoop", "abnormal_label.txt",
        "### WordCount\nNormal:\n+ application_1_0001\n\nMachine down:\n+ application_1_0002\n")
    found = discover(tmp_path / "raw")
    hdfs = load_labeler(found["HDFS_v1"])
    assert hdfs.assign("a", "block blk_1 x", None) == (1, "Anomaly")
    assert hdfs.assign("a", "block blk_2 x", None) == (0, "Normal")
    assert hdfs.assign("a", "no block", None) == (None, None)
    hadoop = load_labeler(found["Hadoop"])
    assert hadoop.assign("application_1_0002/c.log", "m", None) == (1, "Machine down")
    assert hadoop.assign("application_1_0001/c.log", "m", None) == (0, "Normal")
    assert "CAVEAT" in hadoop.note


def test_discover_names_and_archives(tmp_path):
    put(tmp_path, "hdfs", "synthetic.log", "x\n")
    put(tmp_path, "Spark", "Spark.tar.gz", b"zz")
    found = discover(tmp_path / "raw")
    assert "HDFS_v1" in found and not found["Spark"].files and found["Spark"].archives


def test_end_to_end_labelled_and_injected(tmp_path, capsys):
    write_demo(tmp_path / "raw")
    cfg = config(tmp_path)

    labelled = run_dataset("BGL", cfg).summary
    assert labelled["synthetic_data"] and labelled["evaluation"]["mode"] == "labeled"
    assert labelled["parse"]["label_kind"] == "inline"
    assert labelled["evaluation"]["test"]["recall"] > 0.5
    assert (tmp_path / "reports" / "BGL" / "metrics.json").is_file()
    assert labelled["anomalies"] and labelled["anomalies"][0]["evidence"]["lines"]

    plain = run_dataset("Zookeeper", cfg).summary
    injected = plain["evaluation"]
    assert injected["mode"] == "synthetic"
    assert injected["burst"]["detected"]
    # on an error-free baseline the z-score may fire before any trend warning; either is early
    ramp = injected["ramp"]
    assert (ramp["windows_before_peak_detected"] or 0) > 0 or ramp["early_warning"]

    report = (tmp_path / "reports" / "Zookeeper" / "report.md").read_text()
    assert "SYNTHETIC" in report and "[E1]" in report
    events = tmp_path / "processed" / "Zookeeper"
    assert (events / "templates.csv").is_file() and (events / "windows.csv").is_file()
    json.loads((events / "anomalies.json").read_text())

    capsys.readouterr()
    assert run_dataset("Zookeeper", cfg).up_to_date
    assert "skipped" in capsys.readouterr().out


def test_cli_with_missing_data(tmp_path, capsys):
    raw = str(tmp_path / "empty")
    assert main(["list", "--raw-dir", raw]) == 0
    assert main(["day1", "--raw-dir", raw, "--reports-dir", str(tmp_path / "r")]) == 0
    assert main(["day1", "--raw-dir", raw, "--dataset", "BGL"]) == 1
    assert main(["day1", "--raw-dir", raw, "--time-slice", "bad"]) == 2
    assert "missing" in capsys.readouterr().out
