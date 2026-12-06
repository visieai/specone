feat(VERIFY-CHECK): One project check command for verify and done

## What changed

An app can name the command its CI runs as `check` in its `[[apps]]` entry.
When it is set, verify runs that command (plus the spec's own `test` when
set, plus `validate --require-tests`), and done needs a passing `check` run
at the current commit instead of separate test, lint and typecheck runs.
`specone context` shows `app.check`. Apps without `check` are unchanged.
specone's own `cli` and `action` apps now run the root `make check`. Item 5
of the lean build flow (D0050).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| VERIFY-CHECK-AC01 | The app's check command is visible to the steps | plugin/cli/tests/test_context.py |
| VERIFY-CHECK-AC02 | Verify runs the check command | plugin/cli/tests/test_skill_verify.py |
| VERIFY-CHECK-AC03 | Done needs the check at the current commit | plugin/cli/tests/test_workflow.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| red | `PYTHONPATH=src python3 -m unittest tests.test_context tests.test_workflow tests.test_skill_verify -q` (in `plugin/cli`) | 1 | 2026-12-06T11:45:05Z |
| green | same | 0 | 2026-12-06T12:04:41Z |
| red (review fix F2) | same | 1 | 2026-12-06T12:10:08Z |
| green (review fix F2) | same | 0 | 2026-12-06T12:13:38Z |
| verify | `make -C ../.. check` (lint, typecheck, both suites, coverage 95%) | 0 | 2026-12-06T12:21Z |

An earlier red run (11:44:57Z) failed to start (`cd: plugin/cli: No such
file or directory`) and was not used; the valid red run is the next one.

## Review

5 findings: 0 blocker, 0 major, 3 minor, 2 nit (task 1, spec-compliance 2,
security 2). Open 0, fixed 2 (F2, F3), accepted 3 (F1 nit; F4 and F5 by the
owner, follow-up proposal `docs/proposals/2026-12-06-run-matching-by-hash.md`).

## Waivers

Waivers: none

## Change note

[changes/2026-12-06-verify-check.md](changes/2026-12-06-verify-check.md)
