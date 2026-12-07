# Audit (before Day 1 build)

## What existed

- One commit, "Initial commit".
- One tracked file, `README.md`, containing only the title `# LogPulse` (checked in the git index).
- Working tree reported clean at the start; no `.gitignore`.
- No code, notebooks or earlier Day 1 work in the repository.

## Reuse / refactor

- Reuse: the repository and its title.
- Refactor: nothing. Everything is new.

## Plan

1. Typed config and a stable event schema.
2. One regex parser per dataset family, a generic fallback and auto-detection.
3. Streaming discovery, profiling and parsing with line limits and time slices.
4. Templates with drain3, or masking when it is not installed.
5. Windowed log-derived metrics.
6. Detectors, spike-vs-anomaly rule, trend warnings and evidence.
7. Labelled evaluation with a temporal split; synthetic injection otherwise.
8. Reports, charts, scenario tags and the cross-dataset summary.
9. Pipeline (LangGraph or plain Python), CLI and Makefile.
10. Synthetic generator, fixtures and tests.
11. Run tests and the synthetic demo; fix failures.
12. Document decisions and limitations.
