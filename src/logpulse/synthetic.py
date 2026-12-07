"""SYNTHETIC log generator for tests and the demo. None of this is real log data.

Every stream has steady background traffic, a planted error burst and a gradual error ramp.
`python -m logpulse.synthetic tests/fixtures` regenerates the fixtures.
"""
from __future__ import annotations

import random
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

BASE_EPOCH = 1_700_000_000  # 2023-11-14, deliberately not the date of any Loghub dataset


@dataclass
class Event:
    ts: float
    error: bool
    alert: bool  # ground-truth label for formats that carry one
    i: int


def stream(steps: int, step_seconds: float, rate: int, bursts: tuple[float, ...] = (0.45,),
           ramps: tuple[float, ...] = (0.7,), burst_len: int = 3, ramp_len: int = 0,
           spikes: tuple[float, ...] = (), seed: int = 1) -> list[Event]:
    rng = random.Random(seed)
    ramp_len = ramp_len or max(6, steps // 5)
    events: list[Event] = []
    for step in range(steps):
        batch = [(False, False)] * max(1, rate + rng.choice((-1, 0, 0, 1)))
        for position in bursts:
            if 0 <= step - int(steps * position) < burst_len:
                batch += [(True, True)] * (rate * 4)
        for position in ramps:
            offset = step - int(steps * position)
            if 0 <= offset < ramp_len:
                batch += [(True, True)] * round(rate * 3 * (offset + 1) / ramp_len)
        if any(step == int(steps * p) for p in spikes):
            batch += [(True, False)] * (rate * 3)
        for slot, (error, alert) in enumerate(batch):
            ts = BASE_EPOCH + (step + slot / len(batch)) * step_seconds
            events.append(Event(ts, error, alert, len(events)))
    return events


def _t(ts: float, pattern: str) -> str:
    return time.strftime(pattern, time.gmtime(ts))


def _ms(ts: float) -> str:
    return f"{int(ts % 1 * 1000):03d}"


def _msg(e: Event) -> str:
    if e.error:
        return (f"Connection refused to worker {e.i % 3}, retry failed" if e.i % 2 else
                f"Timeout waiting for response from node {e.i % 5}")
    return (f"Received request {e.i} from client 10.0.0.{e.i % 9}",
            f"Completed task {e.i} in {20 + e.i % 15} ms",
            f"Heartbeat ok, queue depth {e.i % 4}")[e.i % 3]


def _uuid(n: int) -> str:
    return f"{n:08x}-0000-4000-8000-{n:012x}"


def hdfs(e: Event) -> str:
    level = "WARN" if e.error else "INFO"
    msg = (f"Got exception while serving blk_{1000 + e.i % 7} to /10.0.0.{e.i % 9}" if e.error
           else f"Receiving block blk_{2000 + e.i % 40} src: /10.0.0.{e.i % 9}:50010")
    return f"{_t(e.ts, '%y%m%d %H%M%S')} {100 + e.i % 50} {level} dfs.DataNode$DataXceiver: {msg}"


def hadoop(e: Event) -> str:
    level = "ERROR" if e.error else "INFO"
    return (f"{_t(e.ts, '%Y-%m-%d %H:%M:%S')},{_ms(e.ts)} {level} [main] "
            f"org.apache.hadoop.mapred.Task{e.i % 3}: {_msg(e)}")


def spark(e: Event) -> str:
    level = "ERROR" if e.error else "INFO"
    return f"{_t(e.ts, '%y/%m/%d %H:%M:%S')} {level} executor.Executor: {_msg(e)}"


def zookeeper(e: Event) -> str:
    level = "ERROR" if e.error else "INFO"
    return (f"{_t(e.ts, '%Y-%m-%d %H:%M:%S')},{_ms(e.ts)} - {level:<5} "
            f"[QuorumPeer[myid=1]/0.0.0.0:2181:Follower@{80 + e.i % 3}] - {_msg(e)}")


def openstack(e: Event) -> str:
    level = "ERROR" if e.error else "INFO"
    instance = _uuid(9000 + (e.i % 4 if e.alert else 10 + e.i % 30))
    status = 500 if e.error else 200
    latency = (2.5 if e.error else 0.2) + (e.i % 7) / 100
    return (f"nova-api.log.1.synthetic {_t(e.ts, '%Y-%m-%d %H:%M:%S')}.{_ms(e.ts)} 2931 {level} "
            f"nova.osapi_compute.wsgi.server [req-{_uuid(e.i)} u t - - -] 10.0.0.1 "
            f"\"GET /v2/t/servers/{instance} HTTP/1.1\" status: {status} len: 1893 "
            f"time: {latency:.7f}")


def bgl(e: Event) -> str:
    node = f"R{e.i % 4:02d}-M1-N0-C:J12-U11"
    tag = "KERNSYN" if e.alert else "-"
    level = "FATAL" if e.error else "INFO"
    msg = (f"data storage interrupt failure at address 0x{e.i % 255:08x}" if e.error
           else f"instruction cache parity error corrected, count {e.i % 9}" if e.i % 11 == 0
           else f"generating core.{e.i % 500}")
    micro = f"{int(e.ts % 1 * 1_000_000):06d}"
    return (f"{tag} {int(e.ts)} {_t(e.ts, '%Y.%m.%d')} {node} "
            f"{_t(e.ts, '%Y-%m-%d-%H.%M.%S')}.{micro} {node} RAS KERNEL {level} {msg}")


def thunderbird(e: Event) -> str:
    node = f"dn{e.i % 6}"
    tag = "VAPI" if e.alert else "-"
    return (f"{tag} {int(e.ts)} {_t(e.ts, '%Y.%m.%d')} {node} {_t(e.ts, '%b %d %H:%M:%S')} "
            f"{node}/{node} kernel[{200 + e.i % 5}]: {_msg(e)}")


def hpc(e: Event) -> str:
    state = "state_change.unavailable" if e.error else "status"
    msg = "Link error, component failed" if e.error else f"running {e.i % 4}"
    return f"{100000 + e.i} node-{e.i % 8} unix.hw {state} {int(e.ts)} 1 {msg}"


def windows(e: Event) -> str:
    level = "Error" if e.error else "Info"
    return f"{_t(e.ts, '%Y-%m-%d %H:%M:%S')}, {level:<22}CBS    {_msg(e)}"


def linux(e: Event) -> str:
    msg = (f"authentication failure; rhost=10.0.0.{e.i % 9}" if e.error
           else f"session opened for user u{e.i % 3}")
    return f"{_t(e.ts, '%b %e %H:%M:%S')} combo sshd(pam_unix)[{300 + e.i % 40}]: {msg}"


def mac(e: Event) -> str:
    return f"{_t(e.ts, '%b %e %H:%M:%S')} host-mac kernel[0]: {_msg(e)}"


def openssh(e: Event) -> str:
    msg = (f"Failed password for invalid user admin from 10.0.0.{e.i % 9} port {4000 + e.i} ssh2"
           if e.error else f"Accepted publickey for dev from 10.0.1.{e.i % 9} port {4000 + e.i}")
    return f"{_t(e.ts, '%b %e %H:%M:%S')} LabSZ sshd[{24000 + e.i % 99}]: {msg}"


def android(e: Event) -> str:
    level = "E" if e.error else "D"
    return (f"{_t(e.ts, '%m-%d %H:%M:%S')}.{_ms(e.ts)}  1702  {2000 + e.i % 99} {level} "
            f"WindowManager: {_msg(e)}")


def healthapp(e: Event) -> str:
    return (f"{_t(e.ts, '%Y%m%d-%H:%M:%S')}:{_ms(e.ts)}|Step_LSC|30002312|{_msg(e)}")


def apache(e: Event) -> str:
    level = "error" if e.error else "notice"
    msg = (f"mod_jk child workerEnv in error state {e.i % 7}" if e.error
           else f"jk2_init() Found child {e.i} in scoreboard slot {e.i % 9}")
    return f"[{_t(e.ts, '%a %b %d %H:%M:%S %Y')}] [{level}] {msg}"


def proxifier(e: Event) -> str:
    msg = ("error : Could not connect, connection refused" if e.error
           else f"close, {500 + e.i} bytes sent, {900 + e.i} bytes received, lifetime 00:01")
    return f"[{_t(e.ts, '%m.%d %H:%M:%S')}] chrome.exe - proxy.example.test:{5000 + e.i % 3} {msg}"


RENDERERS: dict[str, Callable[[Event], str]] = {f.__name__: f for f in (
    hdfs, hadoop, spark, zookeeper, openstack, bgl, thunderbird, hpc, windows, linux, mac,
    openssh, android, healthapp, apache, proxifier)}


def render(fmt: str, events: list[Event]) -> str:
    return "".join(RENDERERS[fmt](e) + "\n" for e in events)


def write_fixtures(folder: Path) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    events = stream(steps=40, step_seconds=60, rate=2, ramp_len=8)
    for name in RENDERERS:
        path = folder / f"synthetic_{name}.log"
        path.write_text(render(name, events), encoding="utf-8")
        paths.append(path)
    return paths


def write_demo(raw: Path) -> None:
    """One labelled and one unlabelled SYNTHETIC dataset, long enough to exercise every stage."""
    labelled = stream(steps=960, step_seconds=30, rate=8, bursts=(0.25, 0.75),
                      ramps=(0.42, 0.86), burst_len=4, ramp_len=40, spikes=(0.12, 0.66))
    plain = stream(steps=720, step_seconds=60, rate=6, bursts=(0.3,), ramps=(), burst_len=4,
                   spikes=(0.15,), seed=2)
    for dataset, fmt, events in (("BGL", "bgl", labelled), ("Zookeeper", "zookeeper", plain)):
        folder = raw / dataset
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"synthetic_{dataset}.log").write_text(render(fmt, events), encoding="utf-8")


def vm_lifecycle_lines(start: float, number: int, slow: bool) -> list[tuple[float, str]]:
    """One SYNTHETIC OpenStack VM from claim to network release."""
    uuid = _uuid(500000 + number)
    jitter = (number % 7) * 0.05
    boot = 34.0 if slow else 13.0 + jitter
    marks = [(0, "nova.compute.claims", "Attempting claim: memory 2048 MB"),
             (0.6, "nova.virt.libvirt.driver", "Creating image"),
             (boot, "nova.compute.manager", "VM Started (Lifecycle Event)"),
             (boot + 6, "nova.compute.manager", "VM Resumed (Lifecycle Event)"),
             (boot + 6.2, "nova.compute.manager", "Took 20.00 seconds to build instance."),
             (boot + 14, "nova.compute.manager", "Terminating instance"),
             (boot + 14.3, "nova.virt.libvirt.driver", "Instance destroyed successfully."),
             (boot + 15.5 + jitter, "nova.compute.manager",
              "Took 0.50 seconds to deallocate network for instance.")]
    out = []
    for offset, module, message in marks:
        ts = start + offset
        out.append((ts, f"nova-compute.log.synthetic {_t(ts, '%Y-%m-%d %H:%M:%S')}.{_ms(ts)} 2931 "
                        f"INFO {module} [req-{_uuid(number)} - - - - -] [instance: {uuid}] {message}"))
    return out


def write_openstack_vms(raw: Path, normal: int = 240, abnormal: int = 40) -> None:
    """SYNTHETIC OpenStack folder: two normal logs, one with two slow, labelled VMs."""
    folder = raw / "OpenStack"
    folder.mkdir(parents=True, exist_ok=True)
    slow = {10, 25}
    for name, first, count in (("synthetic_openstack_abnormal.log", 0, abnormal),
                               ("synthetic_openstack_normal1.log", 100_000, normal),
                               ("synthetic_openstack_normal2.log", 200_000, normal)):
        lines = []
        for i in range(count):
            lines += vm_lifecycle_lines(BASE_EPOCH + first + i * 45, first + i,
                                        "abnormal" in name and i in slow)
        (folder / name).write_text("".join(f"{x}\n" for _, x in sorted(lines)), encoding="utf-8")
    (folder / "anomaly_labels.txt").write_text(
        "".join(f"{_uuid(500000 + i)}\n" for i in sorted(slow)))


if __name__ == "__main__":
    for written in write_fixtures(Path(sys.argv[1] if len(sys.argv) > 1 else "tests/fixtures")):
        print(written)
