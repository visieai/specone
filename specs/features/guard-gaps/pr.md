feat(GUARD-GAPS): Close the --force and human-only guard gaps from the FIX-BATCH-FOUR review

## What changed

v0.32 changed only GUARD-GAPS-AC03's text, amended by WAIVE-ONE (which built and proved it): `accept` is removed, `waive` takes `--type` and several findings, and the help description lists commands only. GUARD-GAPS-TWO-AC01 lifted the Constraint that `python3 -m specone.__main__` and other submodule forms are not caught. No code changed for this spec.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| GUARD-GAPS-AC01 | --force behind any prefix is refused | plugin/cli/tests/test_guard_gaps.py |
| GUARD-GAPS-AC02 | Joined Python flags before -m are read | plugin/cli/tests/test_guard_gaps.py |
| GUARD-GAPS-AC03 | The help description names no other tool | plugin/cli/tests/test_guard_gaps.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (last, earlier build) | `make -C ../.. test` | 2 | 2026-12-21T10:02:54Z |
| green (last) | `make -C ../.. test` | 0 | 2026-12-23T16:40:30Z |

No new red run in v0.32: only AC text was amended; WAIVE-ONE built and proved the behavior.

## Review

Review: 4 findings; by severity: blocker 0, major 1, minor 1, nit 2; by lens: security 2, spec-compliance 2; open 1, fixed 3, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-guard-gaps.md](changes/2026-12-24-guard-gaps.md)
