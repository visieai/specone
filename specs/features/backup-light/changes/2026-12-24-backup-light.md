# Change note: A lighter --replace-skills backup with the same safety (BACKUP-LIGHT)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/backup-light/spec.md`
- Commit range: 3eca73295cf4..HEAD (full lane)
- Review: 1 finding; by severity: blocker 0, major 0, minor 0, nit 1; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## What changed

`specone init --replace-skills` (and SKILL-CLEANUP) back up an edited `specone-*` skill folder with less code and the same safety: the folder moves whole with one rename into `.specone/backup/skills/<time>/`, without comparing it again to its state at planning; the backup folder is made when the first old copy moves (next free numbered suffix when taken); a failure leaves the old copy in place, or names where it is, and removes the empty backup folders of the run. Users see the same paths, JSON and text as before, except that a folder changed after planning is moved whole (AC02) and the next init after a double failure reports a plain placement (AC03).

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| BACKUP-LIGHT-AC01: Same backup results with less code | new | plugin/cli/tests/test_backup_light.py |
| BACKUP-LIGHT-AC02: A folder changed after planning is moved whole | new | plugin/cli/tests/test_backup_light.py, plugin/cli/tests/test_init_conflict_help.py, plugin/cli/tests/test_skill_cleanup.py |
| BACKUP-LIGHT-AC03: The next init after a double failure reports a plain placement | new | plugin/cli/tests/test_backup_light.py, plugin/cli/tests/test_init_conflict_help.py |

## Decisions made during the work

- Spec review applied: AC01 names the ACs it keeps, cleanup after an undone move, test count in Expected outcome.
- Redundancy pass: AC01 no longer restates INIT-CONFLICT-HELP and SKILL-CLEANUP results; their tests stay the proof.
- Review F1 (nit, fixed): the `_swap` docstring now says only `_update`'s aside re-checks the target (commit c9db4976).
- Two full green attempts failed on other specs' in-flight work (recorded in commits a451fe45 and c613d16c); the next full green passed.
- No waivers, no forced moves, no new dependency.

## Follow-ups

- None.
