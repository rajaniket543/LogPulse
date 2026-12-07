# LogPulse Day 1 report: OpenStack

OpenStack: 207,820 events from 207,820 of 207,820 lines, grouped into 56 templates and 3,864 windows of 1.0 min. No anomaly passed the corroboration rule. 13 transient spike(s) returned to baseline and were not counted as anomalies. 2 rising-trend warning(s) were raised, 0 followed by an anomaly.

Scenario tags: steady

## What the system is

OpenStack Nova cloud controller logs (the full download includes injected VM anomalies).

## Coverage

| item | value |
|---|---|
| lines processed / total | 207,820 / 207,820 (100.0%) |
| events | 207,820 |
| parse rate | 100.00% |
| removed by cleaning | 0 empty, 0 banner |
| modified by cleaning | 0 control/ANSI, 128 whitespace |
| levels | ERROR: 194, FATAL: 2, INFO: 204,506, WARN: 3,118 |
| top components | nova.osapi_compute.wsgi.server: 78,330, nova.virt.libvirt.imagecache: 45,298, nova.compute.manager: 24,784, nova.metadata.wsgi.server: 20,403, nova.compute.claims: 16,520, nova.virt.libvirt.driver: 10,336, nova.compute.resource_tracker: 6,956, nova.api.openstack.compute.server_external_events: 2,065 |
| unparseable lines | 0 (0.00%) |
| continuation lines folded | 0 |
| formats | openstack (verified) |
| timestamp sources | parsed: 207,820 |
| time range | 2017-05-14 19:39:00 to 2017-05-17 12:03:00 |
| windows | 3,864 of 1.0 min |
| templates | 56 (drain3) |
| components | 12 |
| labels | lines naming an injected-anomaly VM instance are positive |
| runtime / peak memory | 17.1 s / 720 MB |

### Files

| file | lines | first event | last event |
|---|---|---|---|
| openstack_abnormal.log | 18,434 | 2017-05-14 19:39:01 | 2017-05-14 21:56:25 |
| openstack_normal1.log | 52,312 | 2017-05-16 00:00:00 | 2017-05-16 06:25:02 |
| openstack_normal2.log | 137,074 | 2017-05-16 15:15:54 | 2017-05-17 12:02:35 |

## Event types

Counts of events by type. `resource_pressure` is a log keyword proxy for CPU/memory/disk trouble, not a measurement. `slow_request` means slower than the p95 of the same endpoint on fit data.

| event type | count |
|---|---|
| error | 198 |
| warning | 3,118 |
| restart | 0 |
| timeout | 0 |
| retry | 0 |
| connection_failure | 0 |
| slow_request | 4,911 |
| resource_pressure | 0 |

## Latency baselines per endpoint (fit data)

| endpoint | requests | median ms | p95 ms |
|---|---|---|---|
| GET /v2/<id>/servers/detail | 61,147 | 264.6 | 365.6 |
| POST /v2/<id>/os-server-external-events | 3,737 | 92.6 | 106.0 |
| GET /openstack/2013-10-17/vendor_data.json | 3,686 | 220.4 | 324.3 |
| GET /openstack/2013-10-17/meta_data.json | 3,023 | 212.6 | 277.9 |
| GET /v2/<id>/servers/<id> | 1,869 | 196.0 | 355.4 |
| POST /v2/<id>/servers | 1,869 | 503.4 | 652.0 |
| DELETE /v2/<id>/servers/<id> | 1,868 | 260.6 | 297.1 |
| GET /openstack/2012-08-10/meta_data.json | 1,868 | 229.1 | 370.4 |
| GET /openstack/2013-10-17 | 1,867 | 214.3 | 252.2 |
| GET /openstack/2013-10-17/user_data | 1,732 | 214.4 | 263.7 |

## Key events

Templates containing failure keywords, most frequent first.

| template | count | error share | first seen | text |
|---|---|---|---|---|
| T24 | 2,064 | 0% | 2017-05-14 19:39:33.233000 | HTTP exception thrown: No instances found for any event |
| T36 | 12 | 0% | 2017-05-14 19:51:01.501000 | couldn't obtain the vcpu count from domain id: <*>, exception: Requested operation is not valid: cpu affinity is not sup |
| T48 | 8 | 100% | 2017-05-16 03:19:45.356000 | InvalidDiskInfo: Disk info file is invalid: qemu-img failed to execute on <*><*>/disk : Unexpected error while running c |
| T47 | 8 | 100% | 2017-05-16 03:19:45.356000 | raise exception.InvalidDiskInfo(reason=msg) |
| T56 | 2 | 100% | 2017-05-16 06:25:02.869000 | Unable to validate token: Failed to fetch token data from identity server |

## Baselines and trends

All signals are **log-derived proxies**; no CPU, memory or request metrics are available.

| signal | median per window | first quarter mean | last quarter mean |
|---|---|---|---|
| volume | 134.500 | 19.083 | 102.514 |
| error_rate | 0.000 | 0.000 | 0.001 |
| warn_rate | 0.015 | 0.002 | 0.011 |
| key_rate | 0.008 | 0.002 | 0.007 |
| new_templates | 0.000 | 0.000 | 0.000 |
| restarts | 0.000 | 0.000 | 0.000 |
| timeouts | 0.000 | 0.000 | 0.000 |
| retries | 0.000 | 0.000 | 0.000 |
| connection_failures | 0.000 | 0.000 | 0.000 |
| slow_requests | 3.000 | 0.450 | 2.326 |
| resource_pressure | 0.000 | 0.000 | 0.000 |
| latency_p95 | 369.798 | 363.631 | 354.523 |
| latency_ratio_p95 | 0.977 | 0.975 | 0.947 |

![Events over time](charts/events.png)

![Error rate with anomaly markers](charts/error_rate.png)

![New-template rate](charts/new_templates.png)

![Latency](charts/latency.png)

![Top templates](charts/templates.png)

![Level distribution](charts/levels.png)

## Anomalies

0 anomaly episode(s); 13 transient spike(s) not counted. Confidence is a heuristic score, not a probability.

| type | episodes |
|---|---|
| error spike | 0 |
| response-time increase | 0 |
| resource-pressure (proxy) | 0 |
| volume/novelty change | 0 |

All episodes are in `anomalies.json`.

## Strongest transient spikes (not counted as anomalies)

One window, one signal group, then back to baseline.

### 2017-05-17 06:25:00: response-time increase, driven by latency_ratio_p95

- Window: 2017-05-17 06:25:00 to 2017-05-17 06:26:00
- Above baseline: errors: baseline 0, observed 2; error_rate: baseline 0, observed 0.023; key_rate: baseline 0.008, observed 0.012; latency_ratio_p95: baseline 0.977, observed 8.25; slow_requests: baseline 3, observed 5
- Components: keystonemiddleware.auth_token, nova.metadata.wsgi.server, nova.osapi_compute.wsgi.server
- Top contributing templates:
- T6 x12: `Active base files: <*>`
- T4 x12: `image <*> at (<*>): checking`
- T5 x12: `image <*> at (<*>): in use: on this node <*> local, <*> on other nodes sharing this instance storage`
- T54 x1: `Bad response code while validating token: <*>`
- T55 x1: `Identity response: <!DOCTYPE HTML PUBLIC "-//IETF//DTD HTML <*>//EN">`

```
[E1] openstack_normal2.log:123316  nova-api.log.1.2017-05-17_12:02:19 2017-05-17 06:25:03.044 25749 ERROR keystonemiddleware.auth_token [req-abcdb287-429c-40a5-8e79-d490d4fb7410 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] Bad response code while validating token: 503
[E2] openstack_normal2.log:123318  nova-api.log.1.2017-05-17_12:02:19 2017-05-17 06:25:03.046 25749 CRITICAL keystonemiddleware.auth_token [req-abcdb287-429c-40a5-8e79-d490d4fb7410 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] Unable to validate token: Failed to fetch token data from identity server
[E3] openstack_normal2.log:123343  nova-api.log.2017-05-17_12:02:19 2017-05-17 06:25:15.882 25740 INFO nova.osapi_compute.wsgi.server [req-619608b8-2fea-43bb-beb0-20c535932f6c d16a600c5e2a47fe98aee00ee4cb9743 e9746973ac574c6b8a9e8857f56a7608 - - -] 10.11.10.2 "GET /v2/e9746973ac574c6b8a9e8857f56a7608/servers/detail?all_tenants=True&changes-since=2017-05-17T12%3A15%3A11.716629%2B00%3A00&host=cp-1.slowvm1.tcloud-pg0.utah.cloudlab.us HTTP/1.1" status: 200 len: 23387 time: 4.1644719
```

### 2017-05-16 03:19:00: error spike, driven by errors

- Window: 2017-05-16 03:19:00 to 2017-05-16 03:20:00
- Above baseline: errors: baseline 0, observed 24; warns: baseline 2, observed 3; key_events: baseline 1, observed 4; error_rate: baseline 0, observed 0.153; warn_rate: baseline 0.015, observed 0.019; key_rate: baseline 0.008, observed 0.025; volume: baseline 134.5, observed 157; latency_ratio_p95: baseline 0.977, observed 1.005; slow_requests: baseline 3, observed 4
- Components: oslo_service.periodic_task, nova.virt.libvirt.imagecache, nova.metadata.wsgi.server, nova.api.openstack.wsgi, nova.osapi_compute.wsgi.server
- Top contributing templates:
- T39 x8: `File "<*>", line <*>, in <*>`
- T17 x6: `[instance: <*>] <*> <*>`
- T37 x1: `Error during ComputeManager._run_image_cache_manager_pass`
- T38 x1: `Traceback (most recent call last):`
- T40 x1: `task(self, context)`

```
[E4] openstack_normal1.log:27179  nova-compute.log.1.2017-05-16_13:55:31 2017-05-16 03:19:45.356 2931 ERROR oslo_service.periodic_task [req-addc1839-2ed5-4778-b57e-5854eb7b8b09 - - - - -] Error during ComputeManager._run_image_cache_manager_pass
[E5] openstack_normal1.log:27196  nova-compute.log.1.2017-05-16_13:55:31 2017-05-16 03:19:45.356 2931 ERROR oslo_service.periodic_task     raise exception.InvalidDiskInfo(reason=msg)
[E6] openstack_normal1.log:27197  nova-compute.log.1.2017-05-16_13:55:31 2017-05-16 03:19:45.356 2931 ERROR oslo_service.periodic_task InvalidDiskInfo: Disk info file is invalid: qemu-img failed to execute on /var/lib/nova/instances/16797a0f-32fb-494c-8f36-38588148c35d/disk : Unexpected error while running command.
```

### 2017-05-16 16:30:00: error spike, driven by errors

- Window: 2017-05-16 16:30:00 to 2017-05-16 16:31:00
- Above baseline: errors: baseline 0, observed 24; key_events: baseline 1, observed 3; error_rate: baseline 0, observed 0.161; key_rate: baseline 0.008, observed 0.02; volume: baseline 134.5, observed 149; latency_ratio_p95: baseline 0.977, observed 1.059; slow_requests: baseline 3, observed 5
- Components: oslo_service.periodic_task, nova.osapi_compute.wsgi.server, nova.metadata.wsgi.server, nova.api.openstack.wsgi, nova.virt.libvirt.imagecache
- Top contributing templates:
- T39 x8: `File "<*>", line <*>, in <*>`
- T29 x4: `[instance: <*>] <*> limit not specified, defaulting to unlimited`
- T37 x1: `Error during ComputeManager._run_image_cache_manager_pass`
- T38 x1: `Traceback (most recent call last):`
- T40 x1: `task(self, context)`

```
[E7] openstack_normal2.log:10142  nova-compute.log.1.2017-05-17_12:02:35 2017-05-16 16:30:35.360 2931 ERROR oslo_service.periodic_task [req-addc1839-2ed5-4778-b57e-5854eb7b8b09 - - - - -] Error during ComputeManager._run_image_cache_manager_pass
[E8] openstack_normal2.log:10159  nova-compute.log.1.2017-05-17_12:02:35 2017-05-16 16:30:35.360 2931 ERROR oslo_service.periodic_task     raise exception.InvalidDiskInfo(reason=msg)
[E9] openstack_normal2.log:10160  nova-compute.log.1.2017-05-17_12:02:35 2017-05-16 16:30:35.360 2931 ERROR oslo_service.periodic_task InvalidDiskInfo: Disk info file is invalid: qemu-img failed to execute on /var/lib/nova/instances/daf38630-e1ca-42b1-8b71-4df078076a47/disk : Unexpected error while running command.
```

## Early warnings

2 rising-trend warning(s). Trends are tested on many windows, so some are expected by chance.

### W1: rising slow_requests (no anomaly followed)

- Window: 2017-05-16 19:04:00 to 2017-05-16 19:16:00
- Above baseline: warns: baseline 2, observed 3; key_events: baseline 1, observed 2; warn_rate: baseline 0.015, observed 0.024; key_rate: baseline 0.008, observed 0.016; volume: baseline 134.5, observed 144; latency_ratio_p95: baseline 0.977, observed 1.407; slow_requests: baseline 3, observed 9
- Components: nova.osapi_compute.wsgi.server, nova.virt.libvirt.imagecache, nova.metadata.wsgi.server, nova.api.openstack.wsgi, nova.compute.manager
- Top contributing templates:
- T1 x720: `<*> "GET <*> HTTP/<*>" status: <*> len: <*> time: <*>`
- T2 x86: `[instance: <*>] VM <*> (Lifecycle Event)`
- T17 x53: `[instance: <*>] <*> <*>`
- T8 x52: `<*> "POST <*> HTTP/<*>" status: <*> len: <*> time: <*>`
- T29 x36: `[instance: <*>] <*> limit not specified, defaulting to unlimited`

```
[E31] openstack_normal2.log:31345  nova-api.log.1.2017-05-17_12:02:19 2017-05-16 19:07:18.145 25749 INFO nova.osapi_compute.wsgi.server [req-8be149c4-1db3-4abf-9f6e-ffdb77f2a527 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] 10.11.10.1 "DELETE /v2/54fadb412c4e40cdbaed9335e4c35a9e/servers/9cf3f0d6-60b7-4ca4-b34b-d556b3aaf086 HTTP/1.1" status: 204 len: 203 time: 0.4192569
[E32] openstack_normal2.log:32374  nova-api.log.1.2017-05-17_12:02:19 2017-05-16 19:15:09.496 25749 INFO nova.osapi_compute.wsgi.server [req-2ebe7f39-1290-4c9e-8218-dec4adf104b2 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] 10.11.10.1 "POST /v2/54fadb412c4e40cdbaed9335e4c35a9e/servers HTTP/1.1" status: 202 len: 733 time: 0.9174261
[E33] openstack_normal2.log:32456  nova-api.log.1.2017-05-17_12:02:19 2017-05-16 19:15:40.178 25790 INFO nova.metadata.wsgi.server [req-e0d6b1d0-236b-4efc-aa5d-e5e20f746c63 - - - - -] 10.11.25.2,10.11.10.1 "GET /openstack/2013-10-17/meta_data.json HTTP/1.1" status: 200 len: 967 time: 0.5961380
```

### W2: rising latency_ratio_p95 (no anomaly followed)

- Window: 2017-05-17 11:44:00 to 2017-05-17 11:56:00
- Above baseline: latency_ratio_p95: baseline 0.977, observed 2.644
- Components: nova.osapi_compute.wsgi.server
- Top contributing templates:
- T6 x144: `Active base files: <*>`
- T4 x144: `image <*> at (<*>): checking`
- T5 x144: `image <*> at (<*>): in use: on this node <*> local, <*> on other nodes sharing this instance storage`
- T12 x11: `Auditing locally available compute resources for node cp-<*>.slowvm1.tcloud-pg0.utah.cloudlab.us`
- T13 x11: `Total usable vcpus: <*>, total allocated vcpus: <*>`

```
[E34] openstack_normal2.log:136317  nova-compute.log.2017-05-17_12:02:35 2017-05-17 11:44:00.621 2931 INFO nova.virt.libvirt.imagecache [req-addc1839-2ed5-4778-b57e-5854eb7b8b09 - - - - -] image 0673dd71-34c5-4fbb-86c4-40623fbe45b4 at (/var/lib/nova/instances/_base/a489c868f0c37da93b76227c91bb03908ac0e742): checking
[E35] openstack_normal2.log:136318  nova-compute.log.2017-05-17_12:02:35 2017-05-17 11:44:00.622 2931 INFO nova.virt.libvirt.imagecache [req-addc1839-2ed5-4778-b57e-5854eb7b8b09 - - - - -] image 0673dd71-34c5-4fbb-86c4-40623fbe45b4 at (/var/lib/nova/instances/_base/a489c868f0c37da93b76227c91bb03908ac0e742): in use: on this node 1 local, 0 on other nodes sharing this instance storage
[E36] openstack_normal2.log:136763  nova-api.log.2017-05-17_12:02:19 2017-05-17 11:55:01.004 25751 INFO nova.osapi_compute.wsgi.server [req-bf61e32a-7827-442f-85e3-708bfb56fc7d d16a600c5e2a47fe98aee00ee4cb9743 e9746973ac574c6b8a9e8857f56a7608 - - -] 10.11.10.1 "GET /v2/e9746973ac574c6b8a9e8857f56a7608/servers/detail?all_tenants=True&changes-since=2017-05-17T17%3A44%3A58.484989%2B00%3A00 HTTP/1.1" status: 200 len: 211 time: 1.0105650
```

## Affected components

No component was implicated.

## Validation

Split: fit on openstack_normal1.log, openstack_normal2.log before 2017-05-17 07:53:15; test on openstack_abnormal.log plus openstack_normal2.log from 2017-05-17 07:53:15.

1,384 fit windows; 387 test windows, 7 positive. thresholds NOT tuned (no positive labels in the fit data): z>3.5, k=3, min events 3.

| method (held-out) | precision | recall | F1 | false-alarm rate |
|---|---|---|---|---|
| LogPulse | n/a | 0.000 | 0.000 | 0.000 |
| flag everything | 0.018 | 1.000 | 0.036 | 1.000 |
| random, same flag rate | n/a | 0.000 | 0.000 | 0.000 |

Confusion: TP 0, FP 0, FN 7, TN 380. Baseline rows are expected values.

Recall by how many positive lines a window holds: 1-2 positive lines: 0/0; 3 or more: 0/7.

Detection (z-score/EWMA): 0 of 3 runs of positive windows were flagged.

Trend-based early warning (separate from detection): 1 warnings in the test part; 0 of 3 positive runs had one in the 10.0 min before (median lead n/a). 0 warnings were followed by a positive window; a randomly placed warning would be with probability 0.07.

| labelled instance | starts | windows | overlaps a detection |
|---|---|---|---|
| 544fd51c-4edc-4780-baae-ba1d80a0acfc | 2017-05-14 21:07:00 | 2 | no |
| ae651dff-c7ad-43d6-ac96-bbcd820ccca8 | 2017-05-14 21:08:00 | 2 | no |
| a445709b-6ad0-40ec-8860-bec60b6ca0c2 | 2017-05-14 21:42:00 | 2 | no |
| 1643649d-2f42-4303-bfcd-7798baec19f9 | 2017-05-14 21:46:00 | 2 | no |

lines naming an injected-anomaly VM instance are positive

## Limitations

- Signals are derived from logs only; there are no CPU, memory or traffic metrics. 'Resource pressure' is a keyword proxy.
- An episode is classified after it ends or persists, so detection is not instantaneous.
- OpenStack labels name 4 VM instances, so there are very few positive windows and the scores are statistically weak. The abnormal log is older than the normal logs used for fitting.

## Inputs for Day 2

- `data/processed/OpenStack/events.parquet`
- `data/processed/OpenStack/templates.csv`
- `data/processed/OpenStack/windows.csv`
- `data/processed/OpenStack/component_windows.csv`
- `data/processed/OpenStack/anomalies.json`
- `data/processed/OpenStack/early_warnings.json`
