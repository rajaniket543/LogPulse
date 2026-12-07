"""Checks against REAL Loghub lines (copied verbatim from the public 2k samples).

Tests never read data/raw. The full-sample comparison runs only when the Loghub 2k
files and their *_structured.csv are in data/sample/loghub_2k/.
"""
from __future__ import annotations

import calendar
import csv
from pathlib import Path

import pytest

from logpulse.formats import BY_NAME, ParseContext
from logpulse.io import iter_lines

SAMPLES = Path(__file__).resolve().parents[1] / "data" / "sample" / "loghub_2k"

OPENSTACK_LINE = (
    'nova-api.log.1.2017-05-16_13:53:08 2017-05-16 00:00:00.008 25746 INFO '
    'nova.osapi_compute.wsgi.server [req-38101a0b-2096-447d-96ea-a692162415ae '
    '113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] 10.11.10.1 '
    '"GET /v2/54fadb412c4e40cdbaed9335e4c35a9e/servers/detail HTTP/1.1" status: 200 '
    'len: 1893 time: 0.2477829')
BGL_LINE = ("- 1117838570 2005.06.03 R02-M1-N0-C:J12-U11 2005-06-03-15.42.50.675872 "
            "R02-M1-N0-C:J12-U11 RAS KERNEL INFO instruction cache parity error corrected")


def test_openstack_real_line():
    r = BY_NAME["openstack"].parse(OPENSTACK_LINE, ParseContext())
    assert r.ts == pytest.approx(calendar.timegm((2017, 5, 16, 0, 0, 0, 0, 0, 0)) + 0.008)
    assert (r.level, r.pid, r.component) == ("INFO", 25746, "nova.osapi_compute.wsgi.server")
    assert r.latency_ms == pytest.approx(247.7829)
    assert r.entity_id == "req-38101a0b-2096-447d-96ea-a692162415ae"
    assert r.resource == "/v2/54fadb412c4e40cdbaed9335e4c35a9e/servers/detail"
    assert r.error_code is None and r.label is None


def test_bgl_real_line():
    r = BY_NAME["bgl"].parse(BGL_LINE, ParseContext())
    assert r.ts == pytest.approx(1117838570.675872)
    assert (r.level, r.component, r.label, r.raw_label) == ("INFO", "KERNEL", 0, "-")
    assert r.host_or_node == r.resource == "R02-M1-N0-C:J12-U11"
    assert r.message == "instruction cache parity error corrected"
    assert r.error_code is None


def test_bgl_severity_and_error_codes():
    base = BGL_LINE.replace(" INFO ", " {level} ")
    fmt = BY_NAME["bgl"]
    severe = fmt.parse(base.format(level="SEVERE"), ParseContext())
    assert (severe.level, severe.error_code) == ("ERROR", "RAS.KERNEL")
    alert = fmt.parse("KERNDTLB" + base.format(level="FATAL")[1:], ParseContext())
    # the alert category is the label and must not leak into error_code
    assert (alert.label, alert.raw_label, alert.error_code) == (1, "KERNDTLB", "RAS.KERNEL")


@pytest.mark.parametrize("dataset,name", [("OpenStack", "openstack"), ("BGL", "bgl"),
                                          ("HDFS", "hdfs"), ("Apache", "apache"),
                                          ("Hadoop", "hadoop")])
def test_whole_sample_matches_loghub_reference(dataset, name):
    log = SAMPLES / f"{dataset}_2k.log"
    reference = SAMPLES / f"{dataset}_2k.log_structured.csv"
    if not (log.is_file() and reference.is_file()):
        pytest.skip("Loghub sample not present")
    with open(reference, newline="") as handle:
        rows = list(csv.DictReader(handle))
    lines = list(iter_lines(log))
    assert len(lines) == len(rows)
    ctx = ParseContext()
    for line, row in zip(lines, rows):
        r = BY_NAME[name].parse(line, ctx)
        assert r is not None, line
        assert r.message.split() == row["Content"].split()
        if "Component" in row:
            assert r.component == row["Component"]
        if dataset == "OpenStack":
            assert str(r.pid) == row["Pid"]
        elif dataset == "BGL":
            assert (r.raw_label, r.host_or_node) == (row["Label"], row["Node"])
            assert int(r.ts) == int(row["Timestamp"])


# Real lines from the full files for the irregular layouts.
BGL_NO_REPEAT = ("- 1119415930 2005.06.21 - 2005-06-21-21.52.10.214285 RAS KERNEL FATAL "
                 "Kill job 20251 timed out. Block freed.")
OPENSTACK_NO_MESSAGE = ("nova-compute.log.1.2017-05-16_13:55:31 2017-05-16 03:19:45.356 2931 "
                        "ERROR oslo_service.periodic_task")


def test_irregular_real_lines():
    r = BY_NAME["bgl"].parse(BGL_NO_REPEAT, ParseContext())
    assert (r.level, r.component, r.host_or_node) == ("FATAL", "KERNEL", "-")
    assert r.message == "Kill job 20251 timed out. Block freed."
    r = BY_NAME["openstack"].parse(OPENSTACK_NO_MESSAGE, ParseContext())
    assert (r.level, r.component, r.message) == ("ERROR", "oslo_service.periodic_task", "")


# anomaly_labels.txt, verbatim from the full OpenStack download (CRLF endings).
LABEL_FILE = ("The following VM instances have injected anomalies as observed in "
              "openstack_abnormal.log.\r\n\r\n"
              "544fd51c-4edc-4780-baae-ba1d80a0acfc\r\n"
              "ae651dff-c7ad-43d6-ac96-bbcd820ccca8\r\n"
              "a445709b-6ad0-40ec-8860-bec60b6ca0c2\r\n"
              "1643649d-2f42-4303-bfcd-7798baec19f9")
LABELLED_LINE = ("nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:07:37.102 2931 INFO "
                 "nova.compute.claims [req-d6143bd4-9784-4e95-a0c8-83fba00530b6 "
                 "113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] "
                 "[instance: 544fd51c-4edc-4780-baae-ba1d80a0acfc] Attempting claim: memory "
                 "2048 MB, disk 20 GB, vcpus 1 CPU")
API_PATH_LINE = (
    "nova-api.log.2017-05-14_21:27:04 2017-05-14 21:07:37.372 25746 INFO "
    "nova.osapi_compute.wsgi.server [req-208eff6b-ef32-420e-b22d-8943e1e71fee "
    "113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] 10.11.10.1 "
    '"GET /v2/54fadb412c4e40cdbaed9335e4c35a9e/servers/544fd51c-4edc-4780-baae-ba1d80a0acfc '
    'HTTP/1.1" status: 200 len: 1708 time: 0.2008200')


def test_openstack_label_loader(tmp_path):
    from logpulse.discover import scan_folder
    from logpulse.labels import load_labeler

    folder = tmp_path / "OpenStack"
    folder.mkdir()
    (folder / "anomaly_labels.txt").write_bytes(LABEL_FILE.encode())
    (folder / "openstack_abnormal.log").write_text(LABELLED_LINE)
    labeler = load_labeler(scan_folder(folder))
    assert labeler.kind == "openstack_instance" and len(labeler.instances) == 4

    fmt = BY_NAME["openstack"]
    def label(line):
        r = fmt.parse(line, ParseContext())
        return labeler.assign("openstack_abnormal.log", r.message, r.entity_id)

    # case 1: [instance: <labelled id>]
    assert label(LABELLED_LINE) == (1, "anomalous_instance")
    # case 2: labelled id only inside an API path
    assert label(API_PATH_LINE) == (1, "anomalous_instance")
    # case 3: any other line is negative
    assert label(OPENSTACK_LINE) == (0, "normal")
