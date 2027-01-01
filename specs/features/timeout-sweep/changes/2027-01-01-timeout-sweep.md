# Change note: The Linux timeout finds marked processes without ps (TIMEOUT-SWEEP)

- Type: feature
- Date: 2027-01-01
- Spec: `specs/features/timeout-sweep/spec.md`
- Commit range: 674bf545e..HEAD
- Review: no findings.

## What changed

- TIMEOUT-SWEEP-AC01: on Linux, when a test run times out and `ps` is missing, fails or hangs, specone still finds and stops every process that carries the run's mark. A hanging `ps` no longer uses up the time for the search and the kill. Processes outside the run are not touched.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| TIMEOUT-SWEEP-AC01 | new | `plugin/cli/tests/test_timeout_sweep.py` |

## Decisions made during the work

- On Linux one `ps` call gets half of the kill time left. A `ps` that answers later counts as not answering; the search by mark still finds the run's processes.
- macOS is unchanged: `ps` is its only source, so it keeps all the time left.
- The first verify run failed on two line citations in the knowledge files that this change had moved; they were corrected.

## Follow-ups

- The end-to-end test runs on Linux only. It was skipped on the macOS build machine, so its first real run is in CI.
