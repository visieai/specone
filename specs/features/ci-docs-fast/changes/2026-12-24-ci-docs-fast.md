# Change note: A docs-only pull request runs the macOS check on Linux (CI-DOCS-FAST)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/ci-docs-fast/spec.md`
- Commit range: 3eca7329..47aba24a
- Review: 2 findings; by severity: blocker 0, major 1, minor 0, nit 1; by lens: spec-compliance 2; open 0, fixed 2, waived 0.

## What changed

The required `os-tests` CI checks no longer wait for a macOS or Windows runner on a pull request: the OS entries run on `ubuntu-latest` with their test steps skipped, and the job says why. The merge queue still runs them on `matrix.os`. Built as a docs-only rule, then widened in this release by CI-SPEED-AC01/AC05 to every pull request (AC01 and AC02 amended).

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| CI-DOCS-FAST-AC01 | new | `plugin/cli/tests/test_ci_docs_fast.py` |
| CI-DOCS-FAST-AC02 | new | `plugin/cli/tests/test_ci_docs_fast.py` |

## Decisions made during the work

- Waivers: none.
- Both review findings fixed: the runs-on expression is shared and named.

## Follow-ups

- None.
