---
id: TIMEOUT-SWEEP
title: The Linux timeout finds marked processes without ps
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/workflow.py, CHANGELOG.md]
tests: [plugin/cli/tests/test_timeout_sweep.py]
depends_on: [CLI-WORKFLOW]
last_reviewed: 2027-01-01
---

# The Linux timeout finds marked processes without ps

## Purpose

When a test run takes too long, specone stops it and every process it started.
To find them it asks the system tool `ps`. On a busy computer `ps` can be slow or
fail. specone then gives up the search, and a process that moved to its own
session keeps running after the test. On Linux, specone can also find these
processes without `ps`, but today it does so only after `ps` has answered.

## Users and scenarios

- A CI job on a busy Linux machine runs into the test timeout while `ps` hangs.
  No test server is left behind on the machine.

## Requirements

- If `ps` fails, is missing or does not answer in time on Linux, then the system
  shall still stop every process that carries the run's mark.

## Acceptance criteria

### TIMEOUT-SWEEP-AC01: Linux cleans up without ps

- **Given** Linux, and a `specone testrun` whose command starts a process in its
  own session that outlives its parent
- **When** the run passes its timeout and `ps` is missing, fails or does not
  answer in time
- **Then** that process is stopped, the run is recorded as `timed_out`, and
  specone returns within the 10 seconds of grace that CLI-WORKFLOW-AC10 allows
- **And** a process that is not part of the run keeps running
- **And** when `ps` works, the result is the same as before

## Constraints and non-goals

- No new command, flag, setting or dependency. CLI-WORKFLOW-AC10 is unchanged.
- The time `ps` may take leaves enough of the kill time for the search without
  it.
- Non-goal: macOS. It has no other way to find these processes, so a `ps` that
  hangs there stays a known limit (the owner waives that part of CLI-WORKFLOW
  F5).
- Non-goal: a process ID that the system reuses between the search and the stop
  (the owner waives CLI-WORKFLOW F4).

## Glossary

- **Mark**: an environment entry specone gives the test command. Every process
  the command starts inherits it.

## Open questions

## History

- 2027-01-01: Created.
- 2027-01-01: Done (quick lane); change note changes/2027-01-01-timeout-sweep.md.
