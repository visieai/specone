---
id: FAST-STATUS
title: status, validate and context read each spec's files once
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/status.py, plugin/cli/src/specone/validate.py, plugin/cli/src/specone/context.py, plugin/cli/src/specone/trace.py, plugin/cli/src/specone/approve.py, plugin/cli/src/specone/knowledge.py, plugin/cli/src/specone/state.py, plugin/cli/src/specone/workflow.py]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: []
last_reviewed: 2026-12-09
---

# status, validate and context read each spec's files once

## Purpose

`specone status`, `validate` and `context` take 310-370 ms on the benchmark
project (200 specs, 2,000 test files), above the 300 ms warning target of the
speed benchmark (`make bench`). Profiling shows repeated work: state and
design files read once per spec per check, and the test files walked more than
once per command. This change reads each file once per command.

## Acceptance criteria

### FAST-STATUS-AC01: Each file is read once per command

- **Given** a fixture project with several specs, plans and test files
- **When** `specone status`, `specone validate` and `specone context` each run
  once
- **Then** a test that counts file reads shows each `state.json`, `design.md`
  and test file read at most once per command, and the test-file tree walked
  at most once per command

### FAST-STATUS-AC02: Output is unchanged

- **Given** the fixtures, with outputs captured from the code before this
  change
- **When** the three commands run after it
- **Then** their exit codes, `--json` output and text output are the same
  (after removing volatile fields such as times and temporary paths), in the
  same order, including after a command changes a spec's state in the same
  process

## Constraints and non-goals

- Goal, measured but not a CI gate: medians under 300 ms on `make bench`,
  before and after recorded in the change note.
- Caches live for one command call only, never module-wide, and are dropped
  for any file the command itself writes.
- Profile first; other files may change only if the profile shows it, listed
  in the change note.
- No new dependency.

## History

- 2026-12-09: Created (owner: "also other fixes do"; follow-ups from the 2026-12-09 audits).
- 2026-12-09: Spec review applied: read-count proof instead of timing, golden outputs, per-call caches, the timing goal not a gate.
- 2026-12-09: Done (full lane); change note changes/2026-12-09-fast-status.md.
