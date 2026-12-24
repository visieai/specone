feat(GREEN-ONCE): One full green run at a commit proves green for every spec

## What changed

`specone testrun <ID> --phase green --skip-proven` now records a green run marked `proven_by` when another spec has a clean passing run of the same command, in the same folder, at the current commit. A failed run of that command at that commit, by any spec, spoils the reuse. The `--no-behavior-change` move from `implementing` counts such an unspoiled reused green run, and the no-behavior fix steps in the skills reuse it. Expected outcome: one full-suite green run per commit instead of one per spec.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| GREEN-ONCE-AC01 | A clean passing run of another spec is reused as a green run | plugin/cli/tests/test_done_lean.py, plugin/cli/tests/test_fix_batch_two.py, plugin/cli/tests/test_green_once.py |
| GREEN-ONCE-AC02 | Reuse is refused when the run may not cover this spec | plugin/cli/tests/test_green_once.py |
| GREEN-ONCE-AC03 | The no-behavior-change move counts an unspoiled reused green run | plugin/cli/tests/test_green_once.py |
| GREEN-ONCE-AC04 | The no-behavior fix steps reuse the green run | plugin/cli/tests/test_green_once.py, plugin/cli/tests/test_skill_verify.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=GREEN-ONCE` (in `plugin/cli`) | 2 | 2026-12-23T09:28:47Z |
| green | `make -C ../.. test-spec SPEC=GREEN-ONCE` (in `plugin/cli`) | 0 | 2026-12-23T09:34:21Z |
| green | `make -C ../.. test-spec SPEC=GREEN-ONCE` (in `plugin/cli`) | 0 | 2026-12-23T09:35:26Z |
| verify | `make -C ../.. check` (in `plugin/cli`) | 0 | 2026-12-24T00:45:07Z |
| verify | `make -C ../.. test-spec SPEC=GREEN-ONCE` (in `plugin/cli`) | 0 | 2026-12-24T00:57:07Z |

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 1, fixed 0, waived 0.

F1 (minor) is open: FIX-BATCH-TWO-AC01 text; commit 28b76728 changed it to `--phase red`.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-green-once.md](changes/2026-12-24-green-once.md)
