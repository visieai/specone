feat(VERIFY-ONCE): One clean verify run at a commit counts for every spec with the same command

## What changed

One clean passing verify run at a commit now counts for every spec with the byte-identical command in the same folder: other specs record a reused run marked `proven_by`. Reuse is refused when a run of that command failed for any spec at that commit, when the tree was dirty, or when a `state.json` cannot be read. The done guard accepts a `proven_by` run, and the verify skill reuses the check run. `specone context` shows a `last run:` line, and the status skill shows `proven by <ID>` from `specone status --json`.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| VERIFY-ONCE-AC01 | A clean passing run of another spec is reused and recorded | plugin/cli/tests/test_green_once.py, plugin/cli/tests/test_verify_once.py |
| VERIFY-ONCE-AC02 | Reuse is refused when the run may not cover this spec | plugin/cli/tests/test_verify_once.py |
| VERIFY-ONCE-AC03 | The done guard accepts a proven_by run | plugin/cli/tests/test_verify_once.py |
| VERIFY-ONCE-AC04 | The verify skill reuses the check run | plugin/cli/tests/test_skill_verify.py, plugin/cli/tests/test_verify_once.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `PYTHONPATH=src ../../.venv/bin/python -m unittest tests.test_verify_once` | 1 | 2026-12-22T14:17:15Z |
| green (last) | `make -C ../.. test-spec SPEC=VERIFY-ONCE` | 0 | 2026-12-23T13:09:46Z |

## Review

Review: 7 findings; by severity: blocker 0, major 2, minor 5, nit 0; by lens: spec-compliance 7; open 0, fixed 7, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-verify-once.md](changes/2026-12-24-verify-once.md)
