# Change note: Test workers fit the machine (TEST-WORKERS)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/test-workers/spec.md`
- Commit range: 3eca732..HEAD (on v032)
- Review: 2 findings; by severity: blocker 0, major 2, minor 0, nit 0; by lens: spec-compliance 2; open 0, fixed 2, waived 0.

## What changed

- `SPECONE_TEST_JOBS` sets the test worker count; `--jobs` wins over it.
- A value that is not a whole number of 1 or more exits 2 with a message and runs no test.
- Outside CI the default is one worker per CPU minus the 1-minute load, and at least half the CPUs; in CI or with no load average, one per CPU.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| TEST-WORKERS-AC01 | new | plugin/cli/tests/test_test_workers.py |
| TEST-WORKERS-AC02 | new | plugin/cli/tests/test_test_workers.py |
| TEST-WORKERS-AC03 | new | plugin/cli/tests/test_test_workers.py |

## Decisions made during the work

- Owner put it into v0.32 on 2026-12-23.
- Owner decision 2026-12-23 ("Floor at half the CPUs") amended AC03; the v0.32 final audit re-approval followed.
- No waivers and no forced moves.

## Follow-ups

- None.
