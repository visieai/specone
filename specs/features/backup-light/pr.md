feat(BACKUP-LIGHT): A lighter --replace-skills backup with the same safety

## What changed

- `init --replace-skills` backups use one whole-folder rename, no re-compare at move time, and make the backup folder on the first move.
- Same paths, JSON and text as before, except AC02 (a folder changed after planning moves whole) and AC03 (plain placement after a double failure).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| BACKUP-LIGHT-AC01 | Same backup results with less code | plugin/cli/tests/test_backup_light.py |
| BACKUP-LIGHT-AC02 | A folder changed after planning is moved whole | plugin/cli/tests/test_backup_light.py, plugin/cli/tests/test_init_conflict_help.py, plugin/cli/tests/test_skill_cleanup.py |
| BACKUP-LIGHT-AC03 | The next init after a double failure reports a plain placement | plugin/cli/tests/test_backup_light.py, plugin/cli/tests/test_init_conflict_help.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=BACKUP-LIGHT` (in `plugin/cli`) | 2 | 2026-12-23T05:02:51Z |
| green | `make -C ../.. test` (in `plugin/cli`) | 0 | 2026-12-23T08:10:02Z |

Earlier full-suite green attempts (exit 2) failed on other specs' in-flight work; the last green passed.

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 0, nit 1; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-backup-light.md](changes/2026-12-24-backup-light.md)
