# LogPulse Day 1 report: Hadoop

> SAMPLE ONLY: the input is the Loghub 2k-line excerpt, not the full dataset.

Hadoop: 2,000 events from 2,000 of 2,000 lines, grouped into 102 templates and 549 windows of 1 s. 3 anomaly episode(s) were detected. The most severe (high) starts at 2015-10-18 18:06:26, driven by volume [E1] [E2] [E3]. 10 transient spike(s) returned to baseline and were not counted as anomalies.

Scenario tags: burst, root-cause

## What the system is

MapReduce application logs, with some jobs run under injected failures.

## Coverage

| item | value |
|---|---|
| lines processed / total | 2,000 / 2,000 (100.0%) |
| events | 2,000 |
| parse rate | 100.00% |
| removed by cleaning | 0 empty, 0 banner |
| modified by cleaning | 0 control/ANSI, 335 whitespace |
| levels | ERROR: 150, FATAL: 2, INFO: 1,040, WARN: 808 |
| top components | org.apache.hadoop.ipc.Client: 622, org.apache.hadoop.mapreduce.v2.app.rm.RMContainerAllocator: 457, org.apache.hadoop.hdfs.LeaseRenewer: 326, org.apache.hadoop.mapred.TaskAttemptListenerImpl: 314, org.apache.hadoop.mapreduce.v2.app.job.impl.TaskAttemptImpl: 60, org.apache.hadoop.yarn.util.RackResolver: 39, org.apache.hadoop.mapreduce.v2.app.launcher.ContainerLauncherImpl: 37, org.apache.hadoop.mapreduce.v2.app.job.impl.TaskImpl: 24 |
| unparseable lines | 0 (0.00%) |
| continuation lines folded | 0 |
| formats | hadoop (verified) |
| timestamp sources | parsed: 2,000 |
| time range | 2015-10-18 18:01:47 to 2015-10-18 18:10:56 |
| windows | 549 of 1 s |
| templates | 102 (drain3) |
| components | 31 |
| labels | none |
| runtime / peak memory | 0.7 s / 308 MB |

### Files

| file | lines | first event | last event |
|---|---|---|---|
| Hadoop_2k.log | 2,000 | 2015-10-18 18:01:47 | 2015-10-18 18:10:55 |

## Event types

Counts of events by type. `resource_pressure` is a log keyword proxy for CPU/memory/disk trouble, not a measurement. `slow_request` means slower than the p95 of the same endpoint on fit data.

| event type | count |
|---|---|
| error | 152 |
| warning | 808 |
| restart | 0 |
| timeout | 6 |
| retry | 472 |
| connection_failure | 6 |
| slow_request | 0 |
| resource_pressure | 0 |

## Key events

Templates containing failure keywords, most frequent first.

| template | count | error share | first seen | text |
|---|---|---|---|---|
| T89 | 326 | 0% | 2015-10-18 18:05:27.570000 | Failed to renew lease for [DFSClient_NONMAPREDUCE_<*>_<*>] for <*> seconds. Will retry shortly ... |
| T95 | 146 | 0% | 2015-10-18 18:06:03.856000 | Retrying connect to server: msra-sa-<*>:<*>. Already tried <*> time(s); retry policy is RetryUpToMaximumCountWithFixedSl |
| T97 | 4 | 0% | 2015-10-18 18:06:26.029000 | Diagnostics report from attempt_<*>_<*>_m_<*>_<*>: Error: java.net.NoRouteToHostException: No Route to Host from MININT- |
| T79 | 3 | 0% | 2015-10-18 18:04:50.208000 | KILLING attempt_<*>_<*>_m_<*>_<*> |
| T102 | 2 | 0% | 2015-10-18 18:06:26.139000 | Added attempt_<*>_<*>_m_<*>_<*> to list of failed maps |
| T96 | 2 | 100% | 2015-10-18 18:06:26.029000 | Task: attempt_<*>_<*>_m_<*>_<*> - exited : java.net.NoRouteToHostException: No Route to Host from MININT-FNANLI5/<*> to  |
| T98 | 2 | 0% | 2015-10-18 18:06:26.139000 | Task cleanup failed for attempt attempt_<*>_<*>_m_<*>_<*> |
| T101 | 2 | 0% | 2015-10-18 18:06:26.139000 | <*> failures on node MININT-FNANLI5.fareast.corp.microsoft.com |
| T93 | 1 | 0% | 2015-10-18 18:05:57.024000 | DataStreamer Exception |
| T100 | 1 | 100% | 2015-10-18 18:06:26.139000 | Thread Thread[eventHandlingThread,<*>,main] threw an Exception. |

## Baselines and trends

All signals are **log-derived proxies**; no CPU, memory or request metrics are available.

| signal | median per window | first quarter mean | last quarter mean |
|---|---|---|---|
| volume | 3.000 | 4.307 | 3.467 |
| error_rate | 0.000 | 0.000 | 0.126 |
| warn_rate | 0.500 | 0.000 | 0.748 |
| key_rate | 0.333 | 0.000 | 0.414 |
| new_templates | 0.000 | 0.540 | 0.000 |
| restarts | 0.000 | 0.000 | 0.000 |
| timeouts | 0.000 | 0.000 | 0.000 |
| retries | 1.000 | 0.000 | 1.482 |
| connection_failures | 0.000 | 0.000 | 0.000 |
| slow_requests | 0.000 | 0.000 | 0.000 |
| resource_pressure | 0.000 | 0.000 | 0.000 |
| latency_p95 | 65020.000 | n/a | n/a |
| latency_ratio_p95 | 1.000 | n/a | n/a |

![Events over time](charts/events.png)

![Error rate with anomaly markers](charts/error_rate.png)

![New-template rate](charts/new_templates.png)

![Latency](charts/latency.png)

![Top templates](charts/templates.png)

![Level distribution](charts/levels.png)

## Anomalies

3 anomaly episode(s); 10 transient spike(s) not counted. Confidence is a heuristic score, not a probability.

| type | episodes |
|---|---|
| error spike | 2 |
| response-time increase | 0 |
| resource-pressure (proxy) | 0 |
| volume/novelty change | 1 |

### error spike: strongest 2 of 2

#### 2015-10-18 18:06:26: high (confidence 0.87), driven by volume

Signals: errors, novelty, volume; 1 window(s); IsolationForest agrees: yes.

- Window: 2015-10-18 18:06:26 to 2015-10-18 18:06:27
- Above baseline: errors: baseline 0, observed 4; warns: baseline 2, observed 4; key_events: baseline 1, observed 14; error_rate: baseline 0, observed 0.174; key_rate: baseline 0.333, observed 0.609; volume: baseline 3, observed 23; new_templates: baseline 0, observed 7; timeouts: baseline 0, observed 3; retries: baseline 1, observed 2; connection_failures: baseline 0, observed 3
- Components: org.apache.hadoop.mapreduce.v2.app.job.impl.TaskAttemptImpl, org.apache.hadoop.ipc.Client, org.apache.hadoop.mapred.TaskAttemptListenerImpl, org.apache.hadoop.mapreduce.v2.app.rm.RMContainerAllocator, org.apache.hadoop.mapreduce.v2.app.commit.CommitterEventHandler
- Top contributing templates:
- T49 x4: `attempt_<*>_<*>_m_<*>_<*> TaskAttempt Transitioned from <*> to <*>`
- T97 x2: `Diagnostics report from attempt_<*>_<*>_m_<*>_<*>: Error: java.net.NoRouteToHostException: No Route to Host from MININT-FNANLI5/<*> to msra-sa-<*>:<*> failed on socket timeout exception: java.net.NoRo`
- T46 x2: `Resolved <*> to /default-rack`
- T99 x1: `Error writing History Event: org.apache.hadoop.mapreduce.jobhistory.TaskAttemptUnsuccessfulCompletionEvent@<*>`
- T100 x1: `Thread Thread[eventHandlingThread,<*>,main] threw an Exception.`

```
[E1] Hadoop_2k.log:1020  2015-10-18 18:06:26,029 FATAL [IPC Server handler 13 on 62270] org.apache.hadoop.mapred.TaskAttemptListenerImpl: Task: attempt_1445144423722_0020_m_000002_0 - exited : java.net.NoRouteToHostException: No Route to Host from  MININT-FNANLI5/127.0.0.1 to msra-sa-41:9000 failed on socket timeout exception: java.net.NoRouteToHostException: No route to host: no further information; For more details see:  http://wiki.apache.org/hadoop/NoRouteToHost
[E2] Hadoop_2k.log:1028  2015-10-18 18:06:26,061 WARN [LeaseRenewer:msrabi@msra-sa-41:9000] org.apache.hadoop.hdfs.LeaseRenewer: Failed to renew lease for [DFSClient_NONMAPREDUCE_1537864556_1] for 88 seconds.  Will retry shortly ...
[E3] Hadoop_2k.log:1040  2015-10-18 18:06:26,139 ERROR [eventHandlingThread] org.apache.hadoop.yarn.YarnUncaughtExceptionHandler: Thread Thread[eventHandlingThread,5,main] threw an Exception.
```

#### 2015-10-18 18:06:28: high (confidence 0.72), driven by volume

Signals: errors, volume; 1 window(s); IsolationForest agrees: yes.

- Window: 2015-10-18 18:06:28 to 2015-10-18 18:06:29
- Above baseline: errors: baseline 0, observed 2; warns: baseline 2, observed 4; key_events: baseline 1, observed 13; error_rate: baseline 0, observed 0.087; key_rate: baseline 0.333, observed 0.565; volume: baseline 3, observed 23; timeouts: baseline 0, observed 3; retries: baseline 1, observed 2; connection_failures: baseline 0, observed 3
- Components: org.apache.hadoop.mapreduce.v2.app.job.impl.TaskAttemptImpl, org.apache.hadoop.ipc.Client, org.apache.hadoop.mapreduce.v2.app.rm.RMContainerAllocator, org.apache.hadoop.mapred.TaskAttemptListenerImpl, org.apache.hadoop.mapreduce.v2.app.commit.CommitterEventHandler
- Top contributing templates:
- T49 x4: `attempt_<*>_<*>_m_<*>_<*> TaskAttempt Transitioned from <*> to <*>`
- T97 x2: `Diagnostics report from attempt_<*>_<*>_m_<*>_<*>: Error: java.net.NoRouteToHostException: No Route to Host from MININT-FNANLI5/<*> to msra-sa-<*>:<*> failed on socket timeout exception: java.net.NoRo`
- T46 x2: `Resolved <*> to /default-rack`
- T96 x1: `Task: attempt_<*>_<*>_m_<*>_<*> - exited : java.net.NoRouteToHostException: No Route to Host from MININT-FNANLI5/<*> to msra-sa-<*>:<*> failed on socket timeout exception: java.net.NoRouteToHostExcept`
- T98 x1: `Task cleanup failed for attempt attempt_<*>_<*>_m_<*>_<*>`

```
[E4] Hadoop_2k.log:1048  2015-10-18 18:06:28,092 WARN [LeaseRenewer:msrabi@msra-sa-41:9000] org.apache.hadoop.hdfs.LeaseRenewer: Failed to renew lease for [DFSClient_NONMAPREDUCE_1537864556_1] for 90 seconds.  Will retry shortly ...
[E5] Hadoop_2k.log:1053  2015-10-18 18:06:28,217 FATAL [IPC Server handler 4 on 62270] org.apache.hadoop.mapred.TaskAttemptListenerImpl: Task: attempt_1445144423722_0020_m_000001_0 - exited : java.net.NoRouteToHostException: No Route to Host from  MININT-FNANLI5/127.0.0.1 to msra-sa-41:9000 failed on socket timeout exception: java.net.NoRouteToHostException: No route to host: no further information; For more details see:  http://wiki.apache.org/hadoop/NoRouteToHost
[E6] Hadoop_2k.log:1063  2015-10-18 18:06:28,248 WARN [CommitterEvent Processor #2] org.apache.hadoop.mapreduce.v2.app.commit.CommitterEventHandler: Task cleanup failed for attempt attempt_1445144423722_0020_m_000001_0
```

### volume/novelty change: strongest 1 of 1

#### 2015-10-18 18:04:50: medium (confidence 0.78), driven by volume

Signals: novelty, volume; 2 window(s); IsolationForest agrees: yes.

- Window: 2015-10-18 18:04:50 to 2015-10-18 18:04:52
- Above baseline: volume: baseline 3, observed 14; new_templates: baseline 0, observed 5
- Components: org.apache.hadoop.mapreduce.v2.app.launcher.ContainerLauncherImpl
- Top contributing templates:
- T49 x3: `attempt_<*>_<*>_m_<*>_<*> TaskAttempt Transitioned from <*> to <*>`
- T74 x6: `Progress of TaskAttempt attempt_<*>_<*>_m_<*>_<*> is : <*>`
- T46 x2: `Resolved <*> to /default-rack`
- T78 x1: `Done acknowledgement from attempt_<*>_<*>_m_<*>_<*>`
- T80 x1: `Task succeeded with attempt attempt_<*>_<*>_m_<*>_<*>`

```
[E7] Hadoop_2k.log:797  2015-10-18 18:04:50,208 INFO [IPC Server handler 11 on 62270] org.apache.hadoop.mapred.TaskAttemptListenerImpl: Progress of TaskAttempt attempt_1445144423722_0020_m_000001_0 is : 0.36319977
[E8] Hadoop_2k.log:798  2015-10-18 18:04:50,208 INFO [IPC Server handler 26 on 62270] org.apache.hadoop.mapred.TaskAttemptListenerImpl: Done acknowledgement from attempt_1445144423722_0020_m_000003_0
[E9] Hadoop_2k.log:801  2015-10-18 18:04:50,208 INFO [ContainerLauncher #0] org.apache.hadoop.mapreduce.v2.app.launcher.ContainerLauncherImpl: KILLING attempt_1445144423722_0020_m_000003_0
```

All episodes are in `anomalies.json`.

## Strongest transient spikes (not counted as anomalies)

One window, one signal group, then back to baseline.

### 2015-10-18 18:01:53: volume/novelty change, driven by volume

- Window: 2015-10-18 18:01:53 to 2015-10-18 18:01:54
- Above baseline: volume: baseline 3, observed 62; new_templates: baseline 0, observed 19
- Components: org.apache.hadoop.mapreduce.v2.app.rm.RMContainerRequestor
- Top contributing templates:
- T46 x20: `Resolved <*> to /default-rack`
- T47 x10: `task_<*>_<*>_m_<*> Task Transitioned from <*> to <*>`
- T49 x10: `attempt_<*>_<*>_m_<*>_<*> TaskAttempt Transitioned from <*> to <*>`
- T17 x2: `job_<*>_<*>Job Transitioned from <*> to <*>`
- T35 x1: `Registered webapp guice modules`

```
[E10] Hadoop_2k.log:47  2015-10-18 18:01:53,400 INFO [main] org.apache.hadoop.yarn.webapp.WebApps: Registered webapp guice modules
[E11] Hadoop_2k.log:48  2015-10-18 18:01:53,400 INFO [main] org.apache.hadoop.ipc.CallQueueManager: Using callQueue class java.util.concurrent.LinkedBlockingQueue
[E12] Hadoop_2k.log:51  2015-10-18 18:01:53,447 INFO [main] org.apache.hadoop.mapreduce.v2.app.rm.RMContainerRequestor: maxTaskFailuresPerNode is 3
```

### 2015-10-18 18:03:55: volume/novelty change, driven by volume

- Window: 2015-10-18 18:03:55 to 2015-10-18 18:03:57
- Above baseline: volume: baseline 3, observed 27
- Components: org.apache.hadoop.mapreduce.v2.app.rm.RMContainerAllocator, org.apache.hadoop.mapreduce.v2.app.job.impl.TaskAttemptImpl, org.apache.hadoop.mapreduce.v2.app.launcher.ContainerLauncherImpl, org.apache.hadoop.mapred.TaskAttemptListenerImpl, org.apache.hadoop.yarn.util.RackResolver
- Top contributing templates:
- T49 x6: `attempt_<*>_<*>_m_<*>_<*> TaskAttempt Transitioned from <*> to <*>`
- T59 x3: `Assigned container container_<*>_<*>_<*>_<*> to attempt_<*>_<*>_m_<*>_<*>`
- T66 x3: `Launching attempt_<*>_<*>_m_<*>_<*>`
- T68 x3: `Shuffle port returned by ContainerManager for attempt_<*>_<*>_m_<*>_<*> : <*>`
- T69 x3: `TaskAttempt: [attempt_<*>_<*>_m_<*>_<*>] using containerId: [container_<*>_<*>_<*>_<*> on NM: <*>`

```
[E13] Hadoop_2k.log:513  2015-10-18 18:03:55,408 INFO [RMCommunicator Allocator] org.apache.hadoop.mapreduce.v2.app.rm.RMContainerAllocator: Got allocated containers 2
[E14] Hadoop_2k.log:514  2015-10-18 18:03:55,408 INFO [RMCommunicator Allocator] org.apache.hadoop.mapreduce.v2.app.rm.RMContainerAllocator: Assigned container container_1445144423722_0020_01_000006 to attempt_1445144423722_0020_m_000004_0
[E15] Hadoop_2k.log:516  2015-10-18 18:03:55,408 INFO [RMCommunicator Allocator] org.apache.hadoop.mapreduce.v2.app.rm.RMContainerAllocator: Recalculating schedule, headroom=<memory:0, vCores:-27>
```

### 2015-10-18 18:01:50: volume/novelty change, driven by volume

- Window: 2015-10-18 18:01:50 to 2015-10-18 18:01:52
- Above baseline: volume: baseline 3, observed 24; new_templates: baseline 0, observed 22
- Components: org.apache.hadoop.yarn.event.AsyncDispatcher, org.apache.hadoop.http.HttpServer2, org.apache.hadoop.mapreduce.v2.app.job.impl.JobImpl, org.apache.hadoop.mapreduce.v2.app.MRAppMaster, org.apache.hadoop.mapreduce.v2.jobhistory.JobHistoryUtils
- Top contributing templates:
- T7 x9: `Registering class <*> for class <*>`
- T8 x3: `Default file system [hdfs://msra-sa-<*>:<*>]`
- T28 x2: `Added filter AM_PROXY_FILTER (class=org.apache.hadoop.yarn.server.webproxy.amfilter.AmIpFilter) to context <*>`
- T29 x2: `adding path spec: <*>`
- T5 x1: `OutputCommitter set in config null`

```
[E16] Hadoop_2k.log:5  2015-10-18 18:01:50,353 INFO [main] org.apache.hadoop.mapreduce.v2.app.MRAppMaster: OutputCommitter set in config null
[E17] Hadoop_2k.log:6  2015-10-18 18:01:50,509 INFO [main] org.apache.hadoop.mapreduce.v2.app.MRAppMaster: OutputCommitter is org.apache.hadoop.mapreduce.lib.output.FileOutputCommitter
[E18] Hadoop_2k.log:7  2015-10-18 18:01:50,556 INFO [main] org.apache.hadoop.yarn.event.AsyncDispatcher: Registering class org.apache.hadoop.mapreduce.jobhistory.EventType for class org.apache.hadoop.mapreduce.jobhistory.JobHistoryEventHandler
```

## Early warnings

0 rising-trend warning(s). Trends are tested on many windows, so some are expected by chance.

## Affected components

| component | anomaly episodes involved |
|---|---|
| org.apache.hadoop.mapreduce.v2.app.job.impl.TaskAttemptImpl | 2 |
| org.apache.hadoop.ipc.Client | 2 |
| org.apache.hadoop.mapred.TaskAttemptListenerImpl | 2 |
| org.apache.hadoop.mapreduce.v2.app.rm.RMContainerAllocator | 2 |
| org.apache.hadoop.mapreduce.v2.app.commit.CommitterEventHandler | 2 |
| org.apache.hadoop.mapreduce.v2.app.launcher.ContainerLauncherImpl | 1 |

## Validation (window level)

> SYNTHETIC validation: this dataset has no labels. Failures were injected into a copy of the data; these numbers do not measure accuracy on real incidents.

| synthetic scenario | detected | timing |
|---|---|---|
| error burst (+30/window, 3 windows) | yes | delay 0 window(s) |
| gradual ramp (24 windows) as anomaly | yes | 21 windows before peak |
| gradual ramp early warning | no | n/a |

## Limitations

- Input is only the Loghub 2k-line sample. Results do not describe the full system.
- Signals are derived from logs only; there are no CPU, memory or traffic metrics. 'Resource pressure' is a keyword proxy.
- An episode is classified after it ends or persists, so detection is not instantaneous.

## Inputs for Day 2

- `data/processed/Hadoop/events.parquet`
- `data/processed/Hadoop/templates.csv`
- `data/processed/Hadoop/windows.csv`
- `data/processed/Hadoop/component_windows.csv`
- `data/processed/Hadoop/anomalies.json`
- `data/processed/Hadoop/early_warnings.json`
