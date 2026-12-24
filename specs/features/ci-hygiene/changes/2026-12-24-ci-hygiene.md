# Change note: CI hygiene: docs-only PRs, evals lint, one version everywhere (CI-HYGIENE)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/ci-hygiene/spec.md`
- Commit range: 3eca73295cf46909e9ec878e321dbef74493eb08..HEAD
- Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 1, fixed 0, waived 0.

## What changed

- Only amended in v0.32 (AC text, no code of its own); the earlier change is in `changes/2026-12-12-ci-hygiene.md`.
- AC01 to AC03 amended by CI-SPEED-AC01: the `changes` job and `scripts/ci_changes.py` are gone; the `os-tests` and `mass` steps after checkout skip on every pull request and run on any other event.
- Purpose, scenarios, Requirements, Constraints and Glossary were updated to match (v0.32 final audit).

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| CI-HYGIENE-AC01 No docs-only check is left | changed | `plugin/cli/tests/test_ci_hygiene.py` |
| CI-HYGIENE-AC02 The OS jobs still report | changed | `plugin/cli/tests/test_ci_hygiene.py` |
| CI-HYGIENE-AC03 Everything runs outside a pull request | changed | `plugin/cli/tests/test_ci_hygiene.py` |
| CI-HYGIENE-AC04 evals is linted | unchanged | `plugin/cli/tests/test_ci_hygiene.py` |
| CI-HYGIENE-AC05 One version everywhere | unchanged | `plugin/cli/tests/test_ci_hygiene.py` |
| CI-HYGIENE-AC06 The example workflow has no stale TODO | unchanged | `plugin/cli/tests/test_ci_hygiene.py` |

## Decisions made during the work

- AC01 to AC03 amended through `specone amend` after the owner approved CI-SPEED (2026-12-23).
- No waived findings and no forced moves.

## Follow-ups

- End review F1 (minor, `stale-ci-changes-constraints`) is still open: spec text may still name `scripts/ci_changes.py`; not a blocker.
