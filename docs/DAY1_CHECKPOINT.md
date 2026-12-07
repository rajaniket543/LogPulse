# Day 1 checkpoint

Full-data runs: OpenStack 207,820 of 207,820 lines, BGL 4,747,963 of 4,747,963 lines. Times are
UTC; the readable time inside raw BGL lines is US Pacific. Day 1 detects and describes. **It does
not predict.**

## 1. How we explored the logs

- Detected each format from file content and parsed 100% of lines into one schema.
- Grouped messages into templates (56 OpenStack, 375 BGL).
- Counted errors, warnings, restarts, timeouts, retries, connection failures, slow requests,
  resource-pressure keywords and new templates per window (60 s and 1 h).
- Timed each OpenStack VM's lifecycle.
- Learned baselines and limits on fit data only; scored on held-out data against trivial baselines.
- All signals come from log text. There are no CPU or memory measurements.

## 2. What key patterns we found

**OpenStack** (196 ERROR/FATAL, 0.09%; 3,118 warnings)

- The 4 VMs with injected anomalies build slowly: 30 to 52 s against a 22.3 s limit learned from
  normal VMs. `openstack_abnormal.log:11983  Took 42.81 seconds to build instance`
- Image-cache failures recur 8 times, only in the *normal* logs:
  `openstack_normal2.log:10142  ERROR ... Error during ComputeManager._run_image_cache_manager_pass`
- Token validation failed against the identity service:
  `openstack_normal2.log:123316  ... Bad response code while validating token: 503`

**BGL** (988,783 ERROR/FATAL, 20.8%; 348,460 alert lines in 41 categories)

- Failures come in bursts: `BGL.log:579082  RAS KERNEL FATAL byte ordering exception`
- Service-card trouble: `BGL.log:3394853  RAS MMCS ERROR Ido packet timeout`
- File-system mounts fail: `BGL.log:2935895  KERNMNTF ... Lustre mount FAILED : bglio11`
- Severity is not the label: 988,783 ERROR/FATAL against 348,460 alert lines.

**How well detection works (held-out data)**

- BGL windows: precision 0.42, recall 0.83, F1 0.56 (flag everything: 0.27).
- OpenStack VMs, 344 held out, 4 positive: window detector finds 0 of 4. Lifecycle timing finds
  4 of 4 and also flags 11 normal VMs (precision 0.27, F1 0.42).
- Only 4 VMs are labelled, and the timing pattern was noticed by looking at them, so this is a
  promising signal, not an accuracy claim.

## 3. What early signals indicate risk

**No early-warning ability is shown.** With the demo settings, the rising-trend test raised 1
warning in BGL's test period, and 0 of 171 alert runs were warned in advance. (With the spike rule
off, k=1, it was 3 warnings, 2 followed, 4 of 171 runs warned, median lead 1 h; a randomly placed
warning is followed with probability 0.65.)

### Candidate early signals

These are candidates, not proven prediction; prediction and validation are Day 2.

- **BGL**: job timeout, then `ciodb` exits abnormally about 3 s later. `BGL.log:4266727` then
  `BGL.log:4266743` (again `BGL.log:4614546` then `BGL.log:4614559`). 19 of 306 job timeouts,
  against 0.01% for a random moment. Far too short a lead to act on.
- **BGL**: job timeouts are followed by some alert within 1 h in 73 of 306 cases (24%, random
  13%). Median gap 4 s: mostly the same incident, not advance notice.
- **OpenStack**: slow VM build. `openstack_abnormal.log:11901` claim; the 22.3 s limit passes while
  the build is still running; `openstack_abnormal.log:11983` finishes at 42.8 s.
- **BGL, counter-example**: `BGL.log:3625565` job timeout, then 2.5 h later assertion and panic
  (`BGL.log:3625953`, `BGL.log:3625955`). Looks like a precursor but is not: 10% of job timeouts
  are followed by one within 3 h, against 13% for a random moment.

## 2-minute demo script

Before: `make viewer`, run one BGL search so the cache is warm.

| time | show | say |
|---|---|---|
| 0:00-0:15 | BGL, *Ingest and Explore* | "One offline agent ingests raw logs: 4.7 million lines, all parsed, about 3 minutes on a MacBook Air." |
| 0:15-0:30 | *Structured Logs*, tick *Labelled anomalous only* | "Every line gets time, level, component, template and event type, traceable to its line number." |
| 0:30-0:45 | *Early Anomalies*, first anomaly | "Each anomaly shows its window, baseline versus observed, and the raw lines." |
| 0:45-1:05 | *Findings*, held-out and k tables | "On data it never tuned on: recall 0.83, precision 0.42, F1 0.56, against 0.27 for flagging everything. Ignoring one-off spikes costs 0.05 of F1, and we keep that rule." |
| 1:05-1:35 | OpenStack, *Per-VM Results* | "Counting messages missed all four injected failures. Timing each VM catches all four, plus 11 normal ones. Four examples, and we noticed the pattern by looking at them: a promising signal, not an accuracy claim." |
| 1:35-2:00 | *Findings*, candidate signals | "These are candidates, not proven prediction; prediction and validation are Day 2. One that looked like a precursor turned out to be no better than chance." |
