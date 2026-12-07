# LogPulse Day 1 report: OpenStack

OpenStack: 207,636 events from 207,820 of 207,820 lines, grouped into 40 templates and 3,864 windows of 1.0 min. No anomaly passed the corroboration rule. 5 transient spike(s) returned to baseline and were not counted as anomalies. 2 rising-trend warning(s) were raised, 0 followed by an anomaly.

Scenario tags: steady

## What the system is

OpenStack Nova cloud controller logs (the full download includes injected VM anomalies).

## Coverage

| item | value |
|---|---|
| lines processed / total | 207,820 / 207,820 (100.0%) |
| events | 207,636 |
| parse rate | 100.00% |
| removed by cleaning | 0 empty, 0 banner |
| modified by cleaning | 0 control/ANSI, 128 whitespace |
| levels | ERROR: 10, FATAL: 2, INFO: 204,506, WARN: 3,118 |
| top components | nova.osapi_compute.wsgi.server: 78,330, nova.virt.libvirt.imagecache: 45,298, nova.compute.manager: 24,784, nova.metadata.wsgi.server: 20,403, nova.compute.claims: 16,520, nova.virt.libvirt.driver: 10,336, nova.compute.resource_tracker: 6,956, nova.api.openstack.compute.server_external_events: 2,065 |
| unparseable lines | 0 (0.00%) |
| continuation lines folded | 184 |
| formats | openstack (verified) |
| timestamp sources | parsed: 207,636 |
| time range | 2017-05-14 19:39:00 to 2017-05-17 12:03:00 |
| windows | 3,864 of 1.0 min |
| templates | 40 (drain3) |
| components | 12 |
| labels | lines naming an injected-anomaly VM instance are positive |
| runtime / peak memory | 25.7 s / 1,480 MB |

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
| error | 14 |
| warning | 3,118 |
| restart | 0 |
| timeout | 0 |
| retry | 0 |
| connection_failure | 0 |
| slow_request | 4,924 |
| resource_pressure | 0 |

## Latency baselines per endpoint (fit data)

| endpoint | requests | median ms | p95 ms |
|---|---|---|---|
| GET /v2/<id>/servers/detail | 56,360 | 264.6 | 365.6 |
| POST /v2/<id>/os-server-external-events | 3,446 | 92.6 | 106.1 |
| GET /openstack/2013-10-17/vendor_data.json | 3,400 | 220.5 | 325.1 |
| GET /openstack/2013-10-17/meta_data.json | 2,783 | 213.4 | 278.8 |
| POST /v2/<id>/servers | 1,724 | 503.5 | 651.4 |
| DELETE /v2/<id>/servers/<id> | 1,723 | 260.9 | 297.0 |
| GET /v2/<id>/servers/<id> | 1,723 | 195.9 | 319.6 |
| GET /openstack/2012-08-10/meta_data.json | 1,722 | 229.2 | 371.2 |
| GET /openstack/2013-10-17 | 1,721 | 213.8 | 252.5 |
| GET /openstack/2013-10-17/user_data | 1,594 | 215.2 | 264.3 |

## Key events

Templates containing failure keywords, most frequent first.

| template | count | error share | first seen | text |
|---|---|---|---|---|
| T24 | 2,064 | 0% | 2017-05-14 19:39:33.233000 | HTTP exception thrown: No instances found for any event |
| T36 | 12 | 0% | 2017-05-14 19:51:01.501000 | couldn't obtain the vcpu count from domain id: <*>, exception: Requested operation is not valid: cpu affinity is not sup |
| T40 | 2 | 100% | 2017-05-16 06:25:02.869000 | Unable to validate token: Failed to fetch token data from identity server |

## Baselines and trends

All signals are **log-derived proxies**; no CPU, memory or request metrics are available.

| signal | median per window | first quarter mean | last quarter mean |
|---|---|---|---|
| volume | 135.000 | 19.083 | 102.419 |
| error_rate | 0.000 | 0.000 | 0.000 |
| warn_rate | 0.015 | 0.002 | 0.011 |
| key_rate | 0.008 | 0.002 | 0.007 |
| new_templates | 0.000 | 0.000 | 0.000 |
| restarts | 0.000 | 0.000 | 0.000 |
| timeouts | 0.000 | 0.000 | 0.000 |
| retries | 0.000 | 0.000 | 0.000 |
| connection_failures | 0.000 | 0.000 | 0.000 |
| slow_requests | 3.000 | 0.449 | 2.340 |
| resource_pressure | 0.000 | 0.000 | 0.000 |
| latency_p95 | 369.798 | 363.631 | 354.523 |
| latency_ratio_p95 | 0.978 | 0.974 | 0.949 |

![Events over time](charts/events.png)

![Error rate with anomaly markers](charts/error_rate.png)

![New-template rate](charts/new_templates.png)

![Latency](charts/latency.png)

![Top templates](charts/templates.png)

![Level distribution](charts/levels.png)

## Anomalies

0 anomaly episode(s); 5 transient spike(s) not counted. Confidence is a heuristic score, not a probability.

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
- Above baseline: errors: baseline 0, observed 2; error_rate: baseline 0, observed 0.023; key_rate: baseline 0.008, observed 0.012; latency_ratio_p95: baseline 0.978, observed 8.237; slow_requests: baseline 3, observed 5
- Components: keystonemiddleware.auth_token, nova.metadata.wsgi.server, nova.osapi_compute.wsgi.server
- Top contributing templates:
- T6 x12: `Active base files: <*>`
- T4 x12: `image <*> at (<*>): checking`
- T5 x12: `image <*> at (<*>): in use: on this node <*> local, <*> on other nodes sharing this instance storage`
- T38 x1: `Bad response code while validating token: <*>`
- T39 x1: `Identity response: <!DOCTYPE HTML PUBLIC "-//IETF//DTD HTML <*>//EN">`

```
[E1] openstack_normal2.log:123316  nova-api.log.1.2017-05-17_12:02:19 2017-05-17 06:25:03.044 25749 ERROR keystonemiddleware.auth_token [req-abcdb287-429c-40a5-8e79-d490d4fb7410 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] Bad response code while validating token: 503
[E2] openstack_normal2.log:123318  nova-api.log.1.2017-05-17_12:02:19 2017-05-17 06:25:03.046 25749 CRITICAL keystonemiddleware.auth_token [req-abcdb287-429c-40a5-8e79-d490d4fb7410 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] Unable to validate token: Failed to fetch token data from identity server
[E3] openstack_normal2.log:123343  nova-api.log.2017-05-17_12:02:19 2017-05-17 06:25:15.882 25740 INFO nova.osapi_compute.wsgi.server [req-619608b8-2fea-43bb-beb0-20c535932f6c d16a600c5e2a47fe98aee00ee4cb9743 e9746973ac574c6b8a9e8857f56a7608 - - -] 10.11.10.2 "GET /v2/e9746973ac574c6b8a9e8857f56a7608/servers/detail?all_tenants=True&changes-since=2017-05-17T12%3A15%3A11.716629%2B00%3A00&host=cp-1.slowvm1.tcloud-pg0.utah.cloudlab.us HTTP/1.1" status: 200 len: 23387 time: 4.1644719
```

### 2017-05-17 03:31:00: response-time increase, driven by latency_ratio_p95

- Window: 2017-05-17 03:31:00 to 2017-05-17 03:32:00
- Above baseline: volume: baseline 135, observed 143; latency_ratio_p95: baseline 0.978, observed 2.16; slow_requests: baseline 3, observed 8
- Components: nova.osapi_compute.wsgi.server, nova.metadata.wsgi.server, nova.virt.libvirt.imagecache, nova.api.openstack.wsgi
- Top contributing templates:
- T2 x9: `[instance: <*>] VM <*> (Lifecycle Event)`
- T3 x4: `[instance: <*>] During sync_power_state the instance has a pending task <*> Skip.`
- T9 x4: `[instance: <*>] Instance <*> successfully.`
- T10 x4: `[instance: <*>] Took <*> seconds to <*> the instance on the hypervisor.`
- T1 x63: `<*> "GET <*> HTTP/<*>" status: <*> len: <*> time: <*>`

```
[E4] openstack_normal2.log:99824  nova-api.log.1.2017-05-17_12:02:19 2017-05-17 03:31:16.927 25749 INFO nova.osapi_compute.wsgi.server [req-fe978395-081f-4e0d-8e2d-be05190ac8dd 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] 10.11.10.1 "DELETE /v2/54fadb412c4e40cdbaed9335e4c35a9e/servers/27274c0e-481b-4097-9295-b17ddc36e22b HTTP/1.1" status: 204 len: 203 time: 1.2507939
[E5] openstack_normal2.log:99827  nova-api.log.1.2017-05-17_12:02:19 2017-05-17 03:31:17.861 25779 INFO nova.metadata.wsgi.server [req-75fbc6ed-e11e-475f-9dd5-ede218e96ce4 - - - - -] 10.11.27.206,10.11.10.1 "GET /latest/meta-data/block-device-mapping/ HTTP/1.1" status: 200 len: 124 time: 1.8698769
[E6] openstack_normal2.log:99837  nova-api.log.1.2017-05-17_12:02:19 2017-05-17 03:31:20.566 25746 INFO nova.api.openstack.wsgi [req-143573df-8c01-4bba-b3c2-95fda2d84f8f f7b8d1f1d4d44643b07fa10ca7d021fb e9746973ac574c6b8a9e8857f56a7608 - - -] HTTP exception thrown: No instances found for any event
```

### 2017-05-17 02:26:00: response-time increase, driven by latency_ratio_p95

- Window: 2017-05-17 02:26:00 to 2017-05-17 02:27:00
- Above baseline: key_events: baseline 1, observed 2; warn_rate: baseline 0.015, observed 0.017; key_rate: baseline 0.008, observed 0.017; latency_ratio_p95: baseline 0.978, observed 1.524; slow_requests: baseline 3, observed 7
- Components: nova.metadata.wsgi.server, nova.osapi_compute.wsgi.server, nova.virt.libvirt.imagecache, nova.api.openstack.wsgi
- Top contributing templates:
- T1 x53: `<*> "GET <*> HTTP/<*>" status: <*> len: <*> time: <*>`
- T16 x2: `<*> "DELETE <*><*> HTTP/<*>" status: <*> len: <*> time: <*>`
- T18 x2: `[instance: <*>] Deleting instance files <*>`
- T19 x2: `[instance: <*>] Deletion of <*> complete`
- T23 x2: `Removing base or swap file: <*>`

```
[E7] openstack_normal2.log:91081  nova-api.log.1.2017-05-17_12:02:19 2017-05-17 02:26:48.238 25783 INFO nova.metadata.wsgi.server [req-82b18ada-2e89-4164-ae0b-3578c4b06b21 - - - - -] 10.11.27.113,10.11.10.1 "GET /openstack/2013-10-17/vendor_data.json HTTP/1.1" status: 200 len: 124 time: 0.9556561
[E8] openstack_normal2.log:91084  nova-api.log.1.2017-05-17_12:02:19 2017-05-17 02:26:48.413 25749 INFO nova.osapi_compute.wsgi.server [req-913b24be-6b60-484f-a373-221f3f69b8c7 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] 10.11.10.1 "DELETE /v2/54fadb412c4e40cdbaed9335e4c35a9e/servers/a3e5e3fd-2dc9-40f4-9bc7-63bb6a59ab24 HTTP/1.1" status: 204 len: 203 time: 0.7023971
[E9] openstack_normal2.log:91099  nova-api.log.1.2017-05-17_12:02:19 2017-05-17 02:26:52.233 25746 INFO nova.osapi_compute.wsgi.server [req-9898f082-a084-4ec4-90c6-3abc9dd9c014 f7b8d1f1d4d44643b07fa10ca7d021fb e9746973ac574c6b8a9e8857f56a7608 - - -] 10.11.10.1 "POST /v2/e9746973ac574c6b8a9e8857f56a7608/os-server-external-events HTTP/1.1" status: 404 len: 296 time: 0.3303869
```

## Candidate early signals

These are candidates, not proven prediction; prediction and validation are Day 2.

- **OpenStack**: slow VM build. `openstack_abnormal.log:11901` claim, `openstack_abnormal.log:11983` "Took 42.81 seconds to build instance", against a limit of 22.31 s from normal VMs. All 4 listed VMs exceed it, and so do some normal VMs (see VM-level results). The limit is passed while the build is still running.

## Early warnings

2 rising-trend warning(s). Trends are tested on many windows, so some are expected by chance.

### W1: rising slow_requests (no anomaly followed)

- Window: 2017-05-16 19:04:00 to 2017-05-16 19:16:00
- Above baseline: warns: baseline 2, observed 3; key_events: baseline 1, observed 2; warn_rate: baseline 0.015, observed 0.024; key_rate: baseline 0.008, observed 0.016; volume: baseline 135, observed 144; latency_ratio_p95: baseline 0.978, observed 1.408; slow_requests: baseline 3, observed 9
- Components: nova.osapi_compute.wsgi.server, nova.virt.libvirt.imagecache, nova.metadata.wsgi.server, nova.api.openstack.wsgi, nova.compute.manager
- Top contributing templates:
- T1 x720: `<*> "GET <*> HTTP/<*>" status: <*> len: <*> time: <*>`
- T2 x86: `[instance: <*>] VM <*> (Lifecycle Event)`
- T17 x53: `[instance: <*>] <*> <*>`
- T8 x52: `<*> "POST <*> HTTP/<*>" status: <*> len: <*> time: <*>`
- T29 x36: `[instance: <*>] <*> limit not specified, defaulting to unlimited`

```
[E16] openstack_normal2.log:31345  nova-api.log.1.2017-05-17_12:02:19 2017-05-16 19:07:18.145 25749 INFO nova.osapi_compute.wsgi.server [req-8be149c4-1db3-4abf-9f6e-ffdb77f2a527 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] 10.11.10.1 "DELETE /v2/54fadb412c4e40cdbaed9335e4c35a9e/servers/9cf3f0d6-60b7-4ca4-b34b-d556b3aaf086 HTTP/1.1" status: 204 len: 203 time: 0.4192569
[E17] openstack_normal2.log:32374  nova-api.log.1.2017-05-17_12:02:19 2017-05-16 19:15:09.496 25749 INFO nova.osapi_compute.wsgi.server [req-2ebe7f39-1290-4c9e-8218-dec4adf104b2 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] 10.11.10.1 "POST /v2/54fadb412c4e40cdbaed9335e4c35a9e/servers HTTP/1.1" status: 202 len: 733 time: 0.9174261
[E18] openstack_normal2.log:32456  nova-api.log.1.2017-05-17_12:02:19 2017-05-16 19:15:40.178 25790 INFO nova.metadata.wsgi.server [req-e0d6b1d0-236b-4efc-aa5d-e5e20f746c63 - - - - -] 10.11.25.2,10.11.10.1 "GET /openstack/2013-10-17/meta_data.json HTTP/1.1" status: 200 len: 967 time: 0.5961380
```

### W2: rising latency_ratio_p95 (no anomaly followed)

- Window: 2017-05-17 11:44:00 to 2017-05-17 11:56:00
- Above baseline: latency_ratio_p95: baseline 0.978, observed 2.644
- Components: nova.osapi_compute.wsgi.server
- Top contributing templates:
- T6 x144: `Active base files: <*>`
- T4 x144: `image <*> at (<*>): checking`
- T5 x144: `image <*> at (<*>): in use: on this node <*> local, <*> on other nodes sharing this instance storage`
- T12 x11: `Auditing locally available compute resources for node cp-<*>.slowvm1.tcloud-pg0.utah.cloudlab.us`
- T13 x11: `Total usable vcpus: <*>, total allocated vcpus: <*>`

```
[E19] openstack_normal2.log:136317  nova-compute.log.2017-05-17_12:02:35 2017-05-17 11:44:00.621 2931 INFO nova.virt.libvirt.imagecache [req-addc1839-2ed5-4778-b57e-5854eb7b8b09 - - - - -] image 0673dd71-34c5-4fbb-86c4-40623fbe45b4 at (/var/lib/nova/instances/_base/a489c868f0c37da93b76227c91bb03908ac0e742): checking
[E20] openstack_normal2.log:136318  nova-compute.log.2017-05-17_12:02:35 2017-05-17 11:44:00.622 2931 INFO nova.virt.libvirt.imagecache [req-addc1839-2ed5-4778-b57e-5854eb7b8b09 - - - - -] image 0673dd71-34c5-4fbb-86c4-40623fbe45b4 at (/var/lib/nova/instances/_base/a489c868f0c37da93b76227c91bb03908ac0e742): in use: on this node 1 local, 0 on other nodes sharing this instance storage
[E21] openstack_normal2.log:136763  nova-api.log.2017-05-17_12:02:19 2017-05-17 11:55:01.004 25751 INFO nova.osapi_compute.wsgi.server [req-bf61e32a-7827-442f-85e3-708bfb56fc7d d16a600c5e2a47fe98aee00ee4cb9743 e9746973ac574c6b8a9e8857f56a7608 - - -] 10.11.10.1 "GET /v2/e9746973ac574c6b8a9e8857f56a7608/servers/detail?all_tenants=True&changes-since=2017-05-17T17%3A44%3A58.484989%2B00%3A00 HTTP/1.1" status: 200 len: 211 time: 1.0105650
```

## Affected components

No component was implicated.

## VM-level results (primary OpenStack result)

343 held-out VMs, 4 listed in anomaly_labels.txt. A VM is flagged by the window detector if an anomaly episode overlaps its lifetime, and by lifecycle timing if any phase exceeds its limit.

| method (VM level) | TP | FP | FN | TN | precision | recall | F1 | false positives, normal VMs in abnormal log | false positives, held-out normal VMs |
|---|---|---|---|---|---|---|---|---|---|
| window detector | 0 | 0 | 4 | 339 | n/a | 0.000 | 0.000 | 0 of 194 | 0 of 145 |
| lifecycle timing | 4 | 11 | 0 | 328 | 0.267 | 1.000 | 0.421 | 4 of 194 | 7 of 145 |
| flag every VM | 4 | 339 | 0 | 0 | 0.012 | 1.000 | 0.023 | all | all |

Lifecycle limits also flag 63 of 1726 fit VMs (in-sample).

## VM lifecycle timing

> Only 4 VMs are labelled, and the timing pattern was noticed by looking at labelled VMs, so this is a promising signal, not an accuracy claim.

Limit per phase = p99 of normal fit VMs.

| phase | normal VMs | median s | limit s | max s |
|---|---|---|---|---|
| build | 1,723 | 20.52 | 22.28 | 23.33 |
| running | 1,724 | 7.56 | 8.40 | 8.92 |
| delete | 1,724 | 1.50 | 1.73 | 2.34 |
| total | 1,724 | 29.93 | 31.64 | 31865.87 |

15 held-out VMs exceed a limit. All are in `vm_lifecycle.json`.

### VM 544fd51c-4edc-4780-baae-ba1d80a0acfc (listed)

- openstack_abnormal.log: build 42.8 s (limit 22.28 s); total 51.73 s (limit 31.64 s)

```
openstack_abnormal.log:11901  +  0.00 s  Attempting claim: memory 2048 MB, disk 20 GB, vcpus 1 CPU
openstack_abnormal.log:11960  + 35.47 s  VM Started (Lifecycle Event)
openstack_abnormal.log:11978  + 42.63 s  VM Resumed (Lifecycle Event)
openstack_abnormal.log:11979  + 42.63 s  Instance spawned successfully.
openstack_abnormal.log:11982  + 42.77 s  VM Resumed (Lifecycle Event)
openstack_abnormal.log:11983  + 42.80 s  Took 42.81 seconds to build instance.
openstack_abnormal.log:12005  + 50.19 s  Terminating instance
openstack_abnormal.log:12007  + 50.41 s  Instance destroyed successfully.
openstack_abnormal.log:12011  + 51.20 s  Took 1.00 seconds to destroy the instance on the hypervisor.
openstack_abnormal.log:12013  + 51.73 s  Took 0.54 seconds to deallocate network for instance.
```

### VM ae651dff-c7ad-43d6-ac96-bbcd820ccca8 (listed)

- openstack_abnormal.log: build 30.31 s (limit 22.28 s); total 38.94 s (limit 31.64 s)

```
openstack_abnormal.log:12024  +  0.00 s  Attempting claim: memory 2048 MB, disk 20 GB, vcpus 1 CPU
openstack_abnormal.log:12064  + 23.16 s  VM Started (Lifecycle Event)
openstack_abnormal.log:12084  + 30.17 s  VM Resumed (Lifecycle Event)
openstack_abnormal.log:12085  + 30.17 s  Instance spawned successfully.
openstack_abnormal.log:12088  + 30.28 s  VM Resumed (Lifecycle Event)
openstack_abnormal.log:12089  + 30.31 s  Took 30.32 seconds to build instance.
openstack_abnormal.log:12101  + 37.46 s  Terminating instance
openstack_abnormal.log:12103  + 37.67 s  Instance destroyed successfully.
openstack_abnormal.log:12107  + 38.49 s  Took 1.03 seconds to destroy the instance on the hypervisor.
openstack_abnormal.log:12109  + 38.94 s  Took 0.44 seconds to deallocate network for instance.
```

### VM a445709b-6ad0-40ec-8860-bec60b6ca0c2 (listed)

- openstack_abnormal.log: build 51.58 s (limit 22.28 s); total 60.88 s (limit 31.64 s)

```
openstack_abnormal.log:16633  +  0.00 s  Attempting claim: memory 2048 MB, disk 20 GB, vcpus 1 CPU
openstack_abnormal.log:16710  + 45.18 s  VM Started (Lifecycle Event)
openstack_abnormal.log:16726  + 51.43 s  VM Resumed (Lifecycle Event)
openstack_abnormal.log:16727  + 51.44 s  Instance spawned successfully.
openstack_abnormal.log:16730  + 51.55 s  VM Resumed (Lifecycle Event)
openstack_abnormal.log:16731  + 51.58 s  Took 51.59 seconds to build instance.
openstack_abnormal.log:16753  + 59.23 s  Terminating instance
openstack_abnormal.log:16755  + 59.45 s  Instance destroyed successfully.
openstack_abnormal.log:16759  + 60.26 s  Took 1.02 seconds to destroy the instance on the hypervisor.
openstack_abnormal.log:16761  + 60.88 s  Took 0.62 seconds to deallocate network for instance.
```

### VM 1643649d-2f42-4303-bfcd-7798baec19f9 (listed)

- openstack_abnormal.log: build 32.1 s (limit 22.28 s); total 40.66 s (limit 31.64 s)

```
openstack_abnormal.log:17164  +  0.00 s  Attempting claim: memory 2048 MB, disk 20 GB, vcpus 1 CPU
openstack_abnormal.log:17212  + 25.92 s  VM Started (Lifecycle Event)
openstack_abnormal.log:17232  + 31.96 s  VM Resumed (Lifecycle Event)
openstack_abnormal.log:17233  + 31.97 s  Instance spawned successfully.
openstack_abnormal.log:17236  + 32.08 s  VM Resumed (Lifecycle Event)
openstack_abnormal.log:17237  + 32.10 s  Took 32.12 seconds to build instance.
openstack_abnormal.log:17251  + 39.19 s  Terminating instance
openstack_abnormal.log:17253  + 39.41 s  Instance destroyed successfully.
openstack_abnormal.log:17257  + 40.22 s  Took 1.02 seconds to destroy the instance on the hypervisor.
openstack_abnormal.log:17259  + 40.66 s  Took 0.44 seconds to deallocate network for instance.
```

### VM 97662f78-a904-4fe3-88eb-2f96d2e74fc4 (not listed)

- openstack_abnormal.log: running 8.45 s (limit 8.4 s)

```
openstack_abnormal.log:7501  +  0.00 s  Attempting claim: memory 2048 MB, disk 20 GB, vcpus 1 CPU
openstack_abnormal.log:7532  + 13.58 s  VM Started (Lifecycle Event)
openstack_abnormal.log:7551  + 19.92 s  VM Resumed (Lifecycle Event)
openstack_abnormal.log:7552  + 19.92 s  Instance spawned successfully.
openstack_abnormal.log:7555  + 20.03 s  VM Resumed (Lifecycle Event)
openstack_abnormal.log:7556  + 20.06 s  Took 20.07 seconds to build instance.
openstack_abnormal.log:7577  + 28.51 s  Terminating instance
openstack_abnormal.log:7579  + 28.73 s  Instance destroyed successfully.
openstack_abnormal.log:7586  + 29.52 s  Took 1.00 seconds to destroy the instance on the hypervisor.
openstack_abnormal.log:7587  + 29.97 s  Took 0.46 seconds to deallocate network for instance.
```

### VM 7eb500e0-477a-4997-b827-d28ab286cf0c (not listed)

- openstack_abnormal.log: build 22.67 s (limit 22.28 s)

```
openstack_abnormal.log:10483  +  0.00 s  Attempting claim: memory 2048 MB, disk 20 GB, vcpus 1 CPU
openstack_abnormal.log:10516  + 14.77 s  VM Started (Lifecycle Event)
openstack_abnormal.log:10534  + 22.53 s  VM Resumed (Lifecycle Event)
openstack_abnormal.log:10535  + 22.54 s  Instance spawned successfully.
openstack_abnormal.log:10538  + 22.65 s  VM Resumed (Lifecycle Event)
openstack_abnormal.log:10539  + 22.67 s  Took 22.68 seconds to build instance.
openstack_abnormal.log:10557  + 29.99 s  Terminating instance
openstack_abnormal.log:10559  + 30.20 s  Instance destroyed successfully.
openstack_abnormal.log:10563  + 31.01 s  Took 1.02 seconds to destroy the instance on the hypervisor.
openstack_abnormal.log:10565  + 31.48 s  Took 0.48 seconds to deallocate network for instance.
```

## Validation (window level)

Split: fit on openstack_normal1.log, openstack_normal2.log before 2017-05-17 04:44:14; test on openstack_abnormal.log plus openstack_normal2.log from 2017-05-17 04:44:14.

1,195 fit windows; 576 test windows, 7 positive. thresholds NOT tuned (no positive labels in the fit data): z>3.5, k=3, min events 3.

| method (held-out windows) | precision | recall | F1 | false-alarm rate |
|---|---|---|---|---|
| LogPulse | n/a | 0.000 | 0.000 | 0.000 |
| flag everything | 0.012 | 1.000 | 0.024 | 1.000 |
| random, same flag rate | n/a | 0.000 | 0.000 | 0.000 |

Confusion: TP 0, FP 0, FN 7, TN 569. Baseline rows are expected values.

Recall by how many positive lines a window holds: 1-2 positive lines: 0/0; 3 or more: 0/7.

Detection (z-score/EWMA): 0 of 3 runs of positive windows were flagged.

Trend-based early warning (separate from detection): 1 warnings in the test part; 0 of 3 positive runs had one in the 10.0 min before (median lead n/a). 0 warnings were followed by a positive window; a randomly placed warning would be with probability 0.05.

lines naming an injected-anomaly VM instance are positive

## Limitations

- Signals are derived from logs only; there are no CPU, memory or traffic metrics. 'Resource pressure' is a keyword proxy.
- An episode is classified after it ends or persists, so detection is not instantaneous.
- VM lifecycle timing: Only 4 VMs are labelled, and the timing pattern was noticed by looking at labelled VMs, so this is a promising signal, not an accuracy claim.
- OpenStack labels name 4 VM instances, so there are very few positive windows and the scores are statistically weak. The abnormal log is older than the normal logs used for fitting.

## Inputs for Day 2

- `data/processed/OpenStack/events.parquet`
- `data/processed/OpenStack/templates.csv`
- `data/processed/OpenStack/windows.csv`
- `data/processed/OpenStack/component_windows.csv`
- `data/processed/OpenStack/anomalies.json`
- `data/processed/OpenStack/early_warnings.json`
