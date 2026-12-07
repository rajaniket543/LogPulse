# Log formats

**Verified on the full files: `openstack` (207,820 lines) and `bgl` (4,747,963 lines).** Every line
parses; fields were compared with an independent split-based parse. All other parsers are
`verified=False`: written from memory and tested only on synthetic lines.

## OpenStack

Files (no time overlap; note that the abnormal log is the **earliest**):

| file | lines | first event | last event |
|---|---|---|---|
| openstack_abnormal.log | 18,434 | 2017-05-14 19:39:01 | 2017-05-14 21:56:25 |
| openstack_normal1.log | 52,312 | 2017-05-16 00:00:00 | 2017-05-16 06:25:02 |
| openstack_normal2.log | 137,074 | 2017-05-16 15:15:54 | 2017-05-17 12:02:35 |

- Line: `<rotated file name> <date> <time.ms> <pid> <LEVEL> <module> [<context>] <message>`, CRLF.
  8 `ERROR oslo_service.periodic_task` records have no context and no message.
- Timestamp has **no timezone**; stored as written. Events from all files are placed on one
  timeline by timestamp; `source_file` records the origin. The gaps are empty windows.
- Context: `[req-<uuid> <user> <project> - - -]`, `[req-<uuid> - - - - -]` or `[-]`.
- Instance id: `[instance: <uuid>]`, or `/servers/<uuid>` in API paths.
- Response time: `time: <seconds>` on API request lines, stored as `latency_ms`.
  `Took N seconds to spawn/build` are VM operation durations and are not stored as latency.
- Status: `status: NNN`; `error_code` holds it when >= 400.

### Labels (`anomaly_labels.txt`)

A one-sentence header ("The following VM instances have injected anomalies as observed in
openstack_abnormal.log") and **4 instance UUIDs**. It names no lines and no time ranges.

Mapping used: a line is positive if it names one of the 4 UUIDs (`[instance: ...]`, an API path,
or anywhere in the message); every other line is negative. A window is positive if it holds a
positive line, giving 7 positive windows (60 s) in 3 runs. Each UUID appears only in the abnormal
log (28 lines each). This is an approximation: whatever was injected may affect lines that do not
name the instance. Loader tests use real lines (`tests/test_real_formats.py`).

The labels are **per VM**: the file lists instance UUIDs and nothing else.

### VM-level scoring (primary OpenStack result)

- Population: VMs whose first `[instance:]` line is in held-out data (344: 198 in the abnormal
  log, 146 in the held-out normal slice).
- Positive: the VM is listed. All other VMs are normal.
- Window detector flags a VM if an anomaly episode overlaps the windows between its first and
  last line. Lifecycle timing flags a VM if any phase exceeds its limit.
- Reported as raw counts (TP, FP, FN, TN) because there are only 4 positives, with false positives
  split by source file.

### Lifecycle phases

| phase | from | to | limit (p99 of 1,725 normal fit VMs) |
|---|---|---|---|
| build | `Attempting claim` | `... seconds to build instance` | 22.31 s |
| running | built | `Terminating instance` | 8.39 s |
| delete | `Terminating instance` | `... to deallocate network for instance` | 1.74 s |
| total | `Attempting claim` | network deallocated | 31.64 s |

`running` and `total` depend partly on when the client asks for deletion, so exceeding them is not
necessarily a system fault. One held-out VM had no measurable phase.

Only 4 VMs are labelled, and the timing pattern was noticed by looking at them, so this is a
promising signal, not an accuracy claim.

## BGL

- Line: `<label> <epoch> <yyyy.mm.dd> <node> <local time> <node> <type> <component> <level> <message>`.
- 316 lines have node `-` and a missing or garbled repeat column; the parser anchors on
  `RAS|NULL <component> <level>` to handle them.
- Range 2005-06-03 22:42:50 to 2006-01-04 16:00:05 UTC. The epoch column is UTC and is used for
  `ts`; the readable time column in raw lines is US Pacific local time (7 or 8 hours behind).
- Label: `-` = non-alert, otherwise the alert category. 348,460 alert lines (7.34%), 41 categories.
  Largest: KERNDTLB 152,734; KERNSTOR 63,491; APPSEV 49,651; KERNMNTF 31,531; KERNTERM 23,338.
- Components: KERNEL 4,324,967; APP 228,536; DISCOVERY 97,172; MMCS 88,930; HARDWARE 5,148; others.
- Nodes mostly look like `R02-M1-N0-C:J12-U11` (rack, midplane, node card, card, unit); also
  service locations, `NULL`, `UNKNOWN_LOCATION` and `-`.
- Levels: INFO, WARNING, SEVERE, ERROR, FATAL, FAILURE. SEVERE ranks below ERROR on BlueGene/L
  (from the system's documented severity order) and maps to ERROR; FAILURE maps to FATAL.
- `error_code` is `<type>.<component>` for WARN and above, else null. It never holds the alert
  category, which is only in `label` / `raw_label`.

## All parsers

| parser | datasets | assumed layout | level | entity_id | label |
|---|---|---|---|---|---|
| hdfs | HDFS_v1 (v2, v3) | `081109 203615 148 INFO dfs.X: msg` | field | block id | `anomaly_label.csv` |
| hadoop | Hadoop, HDFS_v2 | `2015-10-18 18:01:47,978 INFO [main] org.apache.X: msg` | field | container/app from path | `abnormal_label.txt` (job level) |
| spark | Spark | `17/06/09 20:10:40 INFO executor.Executor: msg` | field | container from path | none |
| zookeeper | Zookeeper | `2015-07-29 17:41:44,747 - INFO  [thread:Class@1] - msg` | field | first IP | none |
| openstack (verified) | OpenStack | `file.log.x 2017-05-16 00:00:00.008 25746 INFO mod [req-..] msg` | field | instance, else request id | `anomaly_labels.txt` (instance ids) |
| bgl (verified) | BGL | `- 1117838570 2005.06.03 node 2005-06-03-15.42.50.675872 node RAS KERNEL INFO msg` | field | node | first token |
| thunderbird | Thunderbird | `- epoch yyyy.mm.dd node Mon d hh:mm:ss host proc[pid]: msg` | none | node | first token |
| hpc | HPC | `id node component state epoch flag msg` | none | node | none |
| windows | Windows | `2016-09-28 04:30:30, Info    CBS    msg` | field | - | none |
| linux / mac / openssh | Linux, Mac, OpenSSH | `Jun 14 15:16:01 host proc[pid]: msg` (no year) | none | first IP | none |
| android | Android_v1, v2 | `03-17 16:13:38.811  1702  2395 D Tag: msg` (no year) | letter | - | none |
| healthapp | HealthApp | `20171223-22:15:29:606|Component|pid|msg` | none | - | none |
| apache | Apache | `[Sun Dec 04 04:47:44 2005] [notice] msg` | field | client IP | none |
| proxifier | Proxifier | `[10.30 16:49:06] proc.exe - host:port msg` (no year) | none | host:port | none |
| generic | anything else | timestamp pattern + level keyword | keyword | - | none |

HDFS_v3 (TraceBench) is the least certain: its file layout is unknown here. CSV files in that
folder are read line by line with whatever parser auto-detection picks.

## Verifying a parser against a real file

1. Put the dataset in `data/raw/<Name>/` and run `python -m logpulse day1 --dataset <Name> --max-lines 20000`.
2. In `reports/<Name>/report.md` check the format name, unparseable share, time range, components and levels.
3. Compare some rows of `data/processed/<Name>/events.parquet` with the raw lines.
4. Fix the regex if needed, then set `verified=True` in `src/logpulse/formats/<module>.py`
   and update the assertion in `tests/test_formats.py`.

## Adding a format

Create `formats/<name>.py` with a `FORMAT = LogFormat(...)`, add it to `FORMATS` in
`registry.py`, add a renderer in `synthetic.py`.
