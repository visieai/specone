feat(CI-HYGIENE): CI hygiene: docs-only PRs, evals lint, one version everywhere

## What changed

- Only amended in v0.32 (AC text, no code of its own); the earlier change is in `changes/2026-12-12-ci-hygiene.md`.
- AC01 to AC03 amended by CI-SPEED-AC01: the `changes` job and `scripts/ci_changes.py` are gone; the `os-tests` and `mass` steps after checkout skip on every pull request and run on any other event.
- Purpose, scenarios, Requirements, Constraints and Glossary were updated to match (v0.32 final audit).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| CI-HYGIENE-AC01 | No docs-only check is left | plugin/cli/tests/test_ci_hygiene.py |
| CI-HYGIENE-AC02 | The OS jobs still report | plugin/cli/tests/test_ci_hygiene.py |
| CI-HYGIENE-AC03 | Everything runs outside a pull request | plugin/cli/tests/test_ci_hygiene.py |
| CI-HYGIENE-AC04 | evals is linted | plugin/cli/tests/test_ci_hygiene.py |
| CI-HYGIENE-AC05 | One version everywhere | plugin/cli/tests/test_ci_hygiene.py |
| CI-HYGIENE-AC06 | The example workflow has no stale TODO | plugin/cli/tests/test_ci_hygiene.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `make -C ../.. test` | 2 | 2026-12-12T10:43:38Z |
| green (last) | `make -C ../.. test-spec SPEC=CI-HYGIENE` | 0 | 2026-12-23T11:22:05Z |

Verify: `make -C ../.. check` passed (exit 0).

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 1, fixed 0, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-ci-hygiene.md](changes/2026-12-24-ci-hygiene.md)
