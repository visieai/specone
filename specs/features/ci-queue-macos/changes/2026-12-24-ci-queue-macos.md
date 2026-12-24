# Change note: The merge queue does not wait on macOS runners (CI-QUEUE-MACOS)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/ci-queue-macos/spec.md`
- Commit range: 3eca7329..HEAD
- Review: 5 findings; by severity: blocker 1, major 0, minor 2, nit 2; by lens: security 1, spec-compliance 4; open 0, fixed 5, waived 0.

## What changed

- Amended only in v0.32 (first done in v0.31, change note `changes/2026-12-22-ci-queue-macos.md`); this note covers the v0.32 changes.
- AC01, amended by CI-DOCS-FAST and then CI-SPEED-AC01/AC02: the `os-tests` macOS entry runs on `macos-latest` in the merge queue and on `ubuntu-latest`, steps skipped, on every pull request; the matrix gains two Windows shards. `test_ci_queue_macos.py` follows the new AC text.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| CI-QUEUE-MACOS-AC01 | changed | plugin/cli/tests/test_ci_queue_macos.py |

## Decisions made during the work

- CI-DOCS-FAST and CI-SPEED were owner-approved (docs/proposals/2026-12-22-v032-plan.md C3; owner re-approval 2026-12-23).
- Waived review findings: none. Forced moves: none.

## Follow-ups

- None.
