# Day 1 checkpoint

All numbers are from full-data runs: OpenStack 207,820 of 207,820 lines, BGL 4,747,963 of
4,747,963 lines. Times are UTC; the readable time inside raw BGL lines is US Pacific.

## 1. How we explored the logs

- Detected each format from file content and parsed 100% of lines into one schema.
- Grouped messages into templates (56 for OpenStack, 375 for BGL).
- Counted errors, warnings, restarts, timeouts, retries, connection failures, slow requests,
  resource-pressure keywords and new templates per window (60 s and 1 h).
- Learned baselines on fit data only and scored on held-out data, next to trivial baselines.
- All signals come from log text. There are no CPU or memory measurements.

## 2. What key patterns we found

**OpenStack** (196 ERROR/FATAL events, 0.09%; 3,118 warnings)

- Image-cache failures recur, 8 times, only in the *normal* logs:
  `openstack_normal2.log:10142  ERROR oslo_service.periodic_task ... Error during ComputeManager._run_image_cache_manager_pass`
- Token validation failed against the identity service:
  `openstack_normal2.log:123316  ... Bad response code while validating token: 503`
- One warning repeats throughout:
  `openstack_normal1.log:57  WARNING nova.virt.libvirt.imagecache ... Unknown base file: /var/lib/nova/instances/_base/a489c868...`
- Latency depends on the endpoint: `POST /servers` median 503 ms, external events 93 ms.

**BGL** (988,783 ERROR/FATAL events, 20.8%; 41 alert categories)

- Failures arrive in bursts. 2005-06-14, from KERNEL:
  `BGL.log:579082  RAS KERNEL FATAL byte ordering exception`
- Network/service-card trouble:
  `BGL.log:3394853  NULL RAS MMCS ERROR Ido packet timeout`
- File-system mounts fail across I/O nodes:
  `BGL.log:2935895  KERNMNTF ... RAS KERNEL FATAL Lustre mount FAILED : bglio11`
- Severity is not the label: 988,783 ERROR/FATAL events against 348,460 alert lines.

## 3. What early signals indicate risk

**Honest answer: we have candidates, not a proven early-warning signal.**

- BGL trend warnings on held-out data: 2 raised. Both were followed by an alert window, but a
  randomly placed warning would be with probability 0.65. 4 of 171 alert runs had a warning in
  the 12 h before (median lead 1 h).
- Example (rising errors, 2005-10-19): a job timeout, then a kernel assertion and panic:
  `BGL.log:3625565  Kill job 47185 timed out` ->
  `BGL.log:3625953  KERNRTSA ... rts assertion failed` ->
  `BGL.log:3625955  KERNRTSP ... rts panic! - stopping execution`
- OpenStack: 1 warning on held-out data, followed by nothing labelled.
- What does work is **detection as it happens** on BGL: held-out precision 0.46, recall 0.91,
  F1 0.61 (flag-everything F1 0.27), 158 of 171 alert runs flagged with no window of delay.
- On OpenStack it does **not** work: 0 of the 4 injected-anomaly instances were flagged.

## 2-minute demo script

Start `make viewer` beforehand.

| time | show | say |
|---|---|---|
| 0:00-0:15 | Title, dataset BGL, tab *Ingest and Explore* | "One agent ingests raw logs. Here: 4.7 million lines, 100% parsed, offline, about 3 minutes on a laptop." |
| 0:15-0:35 | Tab *Structured Logs*, search `Lustre`, tick *Labelled anomalous only* | "Every line has time, level, component, template and event type, with its source line number." |
| 0:35-0:55 | Tab *Key Events and Metrics* | "375 templates. Errors, timeouts and new templates per hour. These are log-derived proxies, not CPU or memory." |
| 0:55-1:25 | Tab *Early Anomalies*, open the 2005-06-14 error spike | "Each anomaly shows window, baseline versus observed, templates, components and raw lines." |
| 1:25-1:45 | Tab *Findings and Day 2 Inputs* | "On data it never tuned on: recall 0.91, precision 0.46, F1 0.61, against 0.27 for flagging everything." |
| 1:45-2:00 | Switch to OpenStack, same tab | "And where it fails: it misses all 4 injected VM anomalies. They log the same messages but live longer. Per-instance timing is our Day 2 starting point." |
