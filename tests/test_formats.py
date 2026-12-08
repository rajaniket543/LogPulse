from __future__ import annotations

import calendar

import pytest

from logpulse.formats import BY_NAME, FORMATS, GENERIC, ParseContext, YearTracker, detect
from logpulse.synthetic import RENDERERS

HINTS = {"hdfs": "HDFS_v1", "hadoop": "Hadoop", "spark": "Spark", "zookeeper": "Zookeeper",
         "openstack": "OpenStack", "bgl": "BGL", "thunderbird": "Thunderbird", "hpc": "HPC",
         "windows": "Windows", "linux": "Linux", "mac": "Mac", "openssh": "OpenSSH",
         "android": "Android_v1", "healthapp": "HealthApp", "apache": "Apache",
         "proxifier": "Proxifier"}
SYSLOG = {"linux", "mac", "openssh"}


def read(fixtures, name):
    return (fixtures / f"synthetic_{name}.log").read_text().splitlines()


def test_every_format_has_a_fixture_and_only_checked_ones_claim_verification():
    assert {f.name for f in FORMATS} == set(RENDERERS) == set(HINTS)
    assert {f.name for f in FORMATS if f.verified} == {"openstack", "bgl", "hdfs", "apache", "hadoop"}


@pytest.mark.parametrize("name", sorted(HINTS))
def test_parser_and_detection(fixtures, name):
    lines = read(fixtures, name)
    assert 50 <= len(lines) <= 200
    fmt, score = detect(lines, HINTS[name])
    assert (fmt.name, score) == (name, 1.0)
    unhinted, _ = detect(lines)
    assert unhinted.name == ("linux" if name in SYSLOG else name)
    ctx = ParseContext()
    records = [fmt.parse(line, ctx) for line in lines]
    assert all(r is not None and r.ts is not None and r.message for r in records)
    stamps = [r.ts for r in records]
    assert stamps == sorted(stamps)


def parse_one(name, line, ctx=None):
    record = BY_NAME[name].parse(line, ctx or ParseContext())
    assert record is not None, line
    return record


def test_spec_example_fields():
    r = parse_one("hdfs", "081109 203615 148 INFO dfs.DataNode$PacketResponder: "
                          "PacketResponder 1 for block blk_-38 terminating")
    assert (r.level, r.pid, r.entity_id) == ("INFO", 148, "blk_-38")
    assert r.component == "dfs.DataNode$PacketResponder"
    assert r.ts == calendar.timegm((2008, 11, 9, 20, 36, 15, 0, 0, 0))

    r = parse_one("openstack", "nova-api.log.1.2017-05-16_13:53:08 2017-05-16 00:00:00.008 25746 "
                  "INFO nova.osapi_compute.wsgi.server [req-38101a0b-2096-447d-96ea-a692162415ae "
                  "a b - - -] 10.11.10.1 \"GET /v2/x HTTP/1.1\" status: 200 len: 1893 "
                  "time: 0.2657971")
    assert r.latency_ms == pytest.approx(265.7971)
    assert r.entity_id == "req-38101a0b-2096-447d-96ea-a692162415ae"

    r = parse_one("bgl", "- 1117838570 2005.06.03 R02-M1-N0-C:J12-U11 "
                  "2005-06-03-15.42.50.675872 R02-M1-N0-C:J12-U11 RAS KERNEL INFO parity ok")
    assert (r.label, r.component, r.host_or_node) == (0, "KERNEL", "R02-M1-N0-C:J12-U11")
    r = parse_one("bgl", "APPREAD 1117838570 2005.06.03 N1 2005-06-03-15.42.50.675872 N1 "
                  "RAS APP FATAL boom")
    assert (r.label, r.raw_label, r.level) == (1, "APPREAD", "FATAL")

    r = parse_one("zookeeper", "2015-07-29 17:41:44,747 - INFO  [QuorumPeer[myid=1]/0:0:0:0:2181:"
                  "FastLeaderElection@774] - Notification time out: 3200")
    assert r.component == "FastLeaderElection"

    r = parse_one("linux", "Jun 14 15:16:01 combo sshd(pam_unix)[19939]: authentication failure")
    assert (r.component, r.pid, r.host_or_node, r.ts_source) == ("sshd", 19939, "combo", "inferred")

    r = parse_one("android", "03-17 16:13:38.811  1702  2395 D WindowManager: printFreezing")
    assert (r.level, r.component, r.pid) == ("DEBUG", "WindowManager", 1702)

    r = parse_one("windows", "2016-09-28 04:30:30, Info                  CBS    Loaded")
    assert (r.level, r.component, r.message) == ("INFO", "CBS", "Loaded")

    r = parse_one("healthapp", "20171223-22:15:29:606|Step_LSC|30002312|onStandStepChanged 3579")
    assert (r.component, r.pid) == ("Step_LSC", 30002312)

    r = parse_one("apache", "[Sun Dec 04 04:47:44 2005] [notice] workerEnv.init() ok")
    assert r.level == "INFO"

    r = parse_one("proxifier", "[10.30 16:49:06] chrome.exe - proxy.cse.cuhk.edu.hk:5070 close, "
                  "0 bytes sent")
    assert (r.component, r.entity_id) == ("chrome.exe", "proxy.cse.cuhk.edu.hk:5070")


def test_wrong_format_is_rejected(fixtures):
    lines = read(fixtures, "apache")
    assert all(BY_NAME["bgl"].parse(line, ParseContext()) is None for line in lines)
    fmt, _ = detect(lines, "BGL")  # a misleading folder name must not force the parser
    assert fmt.name == "apache"


def test_garbage_falls_back_to_generic():
    lines = ["\x00\x01 ??? nonsense", "lorem ipsum dolor", "%%%%", "ERROR something broke"]
    fmt, score = detect(lines, "Hadoop")
    assert fmt is GENERIC and score < 0.5
    records = [fmt.parse(line, ParseContext()) for line in lines]
    assert all(r is not None and r.ts is None for r in records)
    assert records[-1].level == "ERROR"


def test_generic_finds_timestamp_and_level():
    r = GENERIC.parse("2024-02-03T04:05:06.500Z [error] disk full", ParseContext())
    assert r.level == "ERROR"
    assert r.ts == calendar.timegm((2024, 2, 3, 4, 5, 6, 0, 0, 0)) + 0.5


def test_impossible_date_is_unparsed_not_a_crash():
    assert BY_NAME["spark"].parse("17/13/40 99:99:99 INFO a.B: x", ParseContext()) is None


def test_year_rollover_is_monotonic():
    tracker = YearTracker(2005)
    assert [tracker.resolve(m) for m in (11, 12, 1, 2)] == [2005, 2005, 2006, 2006]
    assert tracker.resolve(12) == 2005  # a late line from before the rollover
    assert tracker.resolve(3) == 2006
    ctx = ParseContext(YearTracker(2005))
    first = parse_one("linux", "Dec 31 23:59:59 h p: a", ctx)
    second = parse_one("linux", "Jan  1 00:00:01 h p: b", ctx)
    assert second.ts - first.ts == 2
