# Change note: A skill conflict names its fix, and init --replace-skills replaces it with a backup (INIT-CONFLICT-HELP)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/init-conflict-help/spec.md`
- Commit range: 3eca7329..HEAD
- Review: no findings.

## What changed

- The `skills_conflict` warning names the exact `specone init ... --replace-skills` command (AC01).
- `specone init --replace-skills` replaces each conflicting copy and keeps the old one under `.specone/backup/`; init adds `backup/` to `.specone/.gitignore` (AC02).
- Only specone's own skill folders inside the project are replaced (AC03).
- A failed replace loses nothing (AC04).
- BACKUP-LIGHT amended AC02 and AC04: no re-check before the move to the backup, and a later plain init after a double failure reports a plain placement.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| INIT-CONFLICT-HELP-AC01 | new | plugin/cli/tests/test_init_conflict_help.py |
| INIT-CONFLICT-HELP-AC02 | new | plugin/cli/tests/test_init.py, plugin/cli/tests/test_init_conflict_help.py, plugin/cli/tests/test_upgrade_release.py |
| INIT-CONFLICT-HELP-AC03 | new | plugin/cli/tests/test_init_conflict_help.py |
| INIT-CONFLICT-HELP-AC04 | new | plugin/cli/tests/test_init_conflict_help.py |

## Decisions made during the work

- Owner decision 2026-12-22: backups are ignored through `.specone/.gitignore`; the project's own `.gitignore` is never touched.
- Waived review findings: none. Forced moves: none.

## Follow-ups

- None.
