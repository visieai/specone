feat(INIT-CONFLICT-HELP): a skill conflict names its fix; init --replace-skills replaces it with a backup

## What changed

- The `skills_conflict` warning names the exact `specone init ... --replace-skills` command (AC01).
- `specone init --replace-skills` replaces each conflicting copy and keeps the old one under `.specone/backup/`; init adds `backup/` to `.specone/.gitignore` (AC02).
- Only specone's own skill folders inside the project are replaced (AC03).
- A failed replace loses nothing (AC04).
- BACKUP-LIGHT amended AC02 and AC04: no re-check before the move to the backup, and a later plain init after a double failure reports a plain placement.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| INIT-CONFLICT-HELP-AC01 | The warning names the fix | plugin/cli/tests/test_init_conflict_help.py |
| INIT-CONFLICT-HELP-AC02 | --replace-skills replaces conflicting copies and keeps a backup | plugin/cli/tests/test_init.py, plugin/cli/tests/test_init_conflict_help.py, plugin/cli/tests/test_upgrade_release.py |
| INIT-CONFLICT-HELP-AC03 | Only specone's own skill folders inside the project are replaced | plugin/cli/tests/test_init_conflict_help.py |
| INIT-CONFLICT-HELP-AC04 | A failed replace loses nothing | plugin/cli/tests/test_init_conflict_help.py |

## Red and green

| Phase | Command | Exit | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-22T17:48:19Z |
| green | `make -C ../.. test` | 0 | 2026-12-23T10:21:18Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-init-conflict-help.md](changes/2026-12-24-init-conflict-help.md)
