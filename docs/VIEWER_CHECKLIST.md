# Viewer click-through checklist

Start with `make viewer` (http://localhost:8501) and choose the page **Day 1 Details** in the
sidebar; the tabs below are inside it. The other pages are in [DEMO_SCRIPT.md](DEMO_SCRIPT.md). Fallback: `make viewer-static`, then open
`reports/day1_viewer.html` (self-contained; its log table is a sample).

Dataset selector is in the left sidebar. BGL is selected first.

## BGL

| tab | do | you should see |
|---|---|---|
| Ingest and Explore | open | Lines processed 4,747,963; total 4,747,963; parse rate 100.000%; templates 375. One file row (BGL.log). Two bar charts: levels (FATAL 857,215), components (KERNEL largest) |
| Structured Logs | open | "4,747,963 matching rows; showing 100 on page 1" |
| | type `error` in *Message contains* | 592,259 matching rows |
| | set Page to 3 | next 100 rows, about instantly |
| | clear text, tick *Labelled anomalous only* | 348,460 matching rows |
| Key Events and Metrics | scroll | event types (error 988,783; timeout 21,960; connection_failure 6,185; restart 4,027); keyword templates; three charts. "Latency (ms): no values in this dataset" is expected |
| Early Anomalies | open | episodes 407; transient spikes 380; trend warnings 2; one timeline chart |
| | *Select from anomalies*, first entry | 2005-06-14 14:00 error spike; lines BGL.log:473519, 579082, 583102 |
| | *Trend warnings* | 2005-08-11 (restarts) and 2005-12-04 (key_events) |
| Findings and Day 2 Inputs | held-out table | LogPulse precision 0.424, recall 0.830, F1 0.561, false-alarm 0.204; flag-everything F1 0.266 |
| | k comparison | k=1 F1 0.609; k=2 F1 0.541; k=3 F1 0.561 (used). Spikes suppressed 0 / 119 / 139 |
| | trend warnings | 1 in the test part; 0 of 171 positive runs warned |
| | Candidate early signals | 3 entries, one marked counter-example, under the "not proven prediction" warning |
| Checkpoint | open | the three answers and candidate signals |
| Agent Trace | open | 13 rows; row for `z>2.5, k=3, min events 1`; three `k=` comparison rows |

BGL has no Per-VM tab.

## OpenStack

| tab | do | you should see |
|---|---|---|
| Ingest and Explore | switch dataset | 207,820 / 207,820; parse rate 100.000%; templates 56; three file rows (abnormal 14 May, normal 16-17 May) |
| Structured Logs | tick *Labelled anomalous only* | 112 matching rows (4 VMs x 28 lines) |
| Key Events and Metrics | scroll | slow_request 4,924; warning 3,118; error 198. "New templates: no values" is expected |
| Early Anomalies | open | episodes **0**; transient spikes 13; trend warnings 2. "None in this run" under Anomalies is expected. First spike 2017-05-17 06:25 |
| Per-VM Results | open | yellow caveat; window detector TP 0, FP 0, FN 4, TN 340; lifecycle timing TP 4, FP 11, FN 0, TN 329 |
| | limits table | build 22.3, running 8.4, delete 1.7, total 31.6 seconds |
| | first flagged VM | 544fd51c (LISTED): build 42.8 s; timeline starts at openstack_abnormal.log:11901 |
| | *All VMs* | flagged or listed VMs; switch to "all held-out" for 344 |
| Findings and Day 2 Inputs | open | VM table first, then window table (F1 0.000, flag-everything 0.024); one candidate signal |
| Checkpoint | open | same as BGL |
| Agent Trace | open | 13 rows, including the lifecycle limits and the two VM-level rows |

## Check by eye (headless tests cannot)

- Charts are readable at your projector resolution; long component names are not cut off.
- The timeline's second series makes anomaly windows visible on BGL.
- Wide tables (k comparison, VM metrics) scroll sideways rather than hide columns you need.
- The first BGL search after starting the app takes about a second; do one before presenting.
