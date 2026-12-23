# Design: A lighter --replace-skills backup with the same safety (BACKUP-LIGHT)

## Host plan

None.

## Approach

All in `plugin/cli/src/specone/tools.py`:

- Remove `Listing`, `_listing`, `_retired_listing`, `_kept_backup`,
  `_free_backup`, `_Backups`, and the `listing` and `kept` fields of
  `ToolItem`. Planning no longer lists a conflicting folder, so a folder
  with an unlistable part is a plain real-folder conflict (AC02).
- `check_backup_dir` becomes `_backup_root(root, name, made=None)`: it checks
  the three backup names (INIT-CONFLICT-HELP-AC03, same message) and returns
  the first free `<stamp>[-n]` counting on from `name`. At planning
  (`made=None`) it only looks; at the first move it makes the missing parents
  and the numbered folder with exclusive `os.mkdir`, recording each in `made`
  (AC01: never a stacked `-3-2`, never merged into).
- `_backup_move(root, target, planned, made)`: finds the run's folder in
  `made` or makes it, makes the flattened tool folder, then one `os.replace`
  of the whole target (AC01, AC02). `_clean(made)` removes the folders the
  run made that are still empty, newest first (AC01).
- `_replace` and `_remove` call `_backup_move` with no re-check; a gone or
  unmovable target is the `os.replace` error, a failed step (AC02).
  `_still_retired` keeps its re-check for deletes only.
- `report_lines` drops the kept note; `_fix_step` drops the permissions step
  (AC03). `_swap`, the restore line and the dedupe stay.

## Tasks

1. Tests: `test_backup_light.py` (BACKUP-LIGHT-AC01, BACKUP-LIGHT-AC02,
   BACKUP-LIGHT-AC03) and the three named INIT-CONFLICT-HELP and
   SKILL-CLEANUP tests; red run.
2. Code in `tools.py` as above (BACKUP-LIGHT-AC01, BACKUP-LIGHT-AC02,
   BACKUP-LIGHT-AC03); green run.
3. Amends of INIT-CONFLICT-HELP and SKILL-CLEANUP.

## Files

- `plugin/cli/src/specone/tools.py`: the change above.
- `plugin/cli/tests/test_backup_light.py`: one test per new And clause.
- `plugin/cli/tests/test_init_conflict_help.py`,
  `plugin/cli/tests/test_skill_cleanup.py`: the three tests the spec names.

## Risks

- `made` is shared by the run's replaces and removes; `_clean` runs after
  each failed step before the old copy moved, so only empty folders of this
  run go.
