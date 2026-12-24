# Change note: specone runs and is tested on Windows and macOS (CLI-WINDOWS)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/cli-windows/spec.md`
- Commit range: 3eca7329..6844407c
- Review: no findings.

## What changed

Amended only in v0.32, no new behavior in this spec. AC03 follows CI-SPEED-AC01/AC02: the macOS and Windows tests run in the merge queue, and a pull request reports their checks with the steps skipped. The behavior was built and tested by CI-SPEED.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| CLI-WINDOWS-AC01 | unchanged | `plugin/cli/tests/test_windows.py` |
| CLI-WINDOWS-AC02 | unchanged | `plugin/cli/tests/__init__.py`, `plugin/cli/tests/test_windows.py`, `review/tests/__init__.py` |
| CLI-WINDOWS-AC03 | changed | `plugin/cli/tests/support.py`, `plugin/cli/tests/test_windows.py`, `review/tests/support/real_specone.py` |
| CLI-WINDOWS-AC04 | unchanged | `plugin/cli/tests/test_windows.py` |

## Decisions made during the work

- Waivers: none.
- Forced move (2026-12-07) implementing -> reviewing by akmamun: Owner-approved forced move: both reviewers (spec compliance and security) checked the whole change; their findings are fixed; the Windows commits have no per-task commits, so per-task review could not be scoped.

## Follow-ups

- None.
