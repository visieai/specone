feat(SWAP-ROLLBACK-FAIL): init says where the old skill copy is when a swap and its undo both fail

## What changed

When `specone init` updates an untouched skill copy (SKILL-UPGRADE) and both
the swap and putting the old copy back fail, init now exits 1 and keeps the
hidden staging folder (old and new copies). Its error, in text and `--json`,
names the skill, the staging folder relative to the project, the folder that
holds the old copy, the exact restore move
(`mv <staging>/old <skill path>`, after removing an empty skill folder) and
the skills already updated in this run.

On the next run, a skill folder that is missing or empty with such a staging
folder next to it is never written again: it is a `conflict`, and the text
report and the `skills_conflict` warning name the leftover staging folder and
the restore step. Only staging folders of the `tempfile.mkdtemp` name form
count, so another skill's staging folder or a name with shell syntax is never
taken as a leftover or shown in a restore command. Other skills are handled
as usual; single failures behave as before. Closes SKILL-UPGRADE's open
minor F14.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| SWAP-ROLLBACK-FAIL-AC01 | A double failure says how to restore | plugin/cli/tests/test_tools.py |
| SWAP-ROLLBACK-FAIL-AC02 | The broken skill is never silently recreated | plugin/cli/tests/test_tools.py |

## Red and green

| Phase | Command | Exit code | Started (UTC) |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-09T16:02:18Z |
| green | `make -C ../.. test` | 0 | 2026-12-09T16:18:47Z |
| red (review fixes) | `make -C ../.. test` | 2 | 2026-12-09T16:29:50Z |
| green (review fixes) | `make -C ../.. test` | 0 | 2026-12-09T16:42:05Z |
| verify | `make -C ../.. check` | 0 | 2026-12-09T17:09:45Z |

## Review

- By severity: 0 blocker, 1 major, 3 minor, 0 nit.
- By lens: spec-compliance 3, security 1.
- Open 0, fixed 4 (F1-F4), waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-09-swap-rollback-fail.md](changes/2026-12-09-swap-rollback-fail.md)
