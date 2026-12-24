---
id: BACKUP-LIGHT
title: A lighter --replace-skills backup with the same safety
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/tools.py]
tests: []
depends_on: [INIT-CONFLICT-HELP, SKILL-CLEANUP, SKILL-UPGRADE]
last_reviewed: 2026-12-24
---

# A lighter --replace-skills backup with the same safety

## Purpose

`specone init --replace-skills` moves an edited `specone-*` skill folder to `.specone/backup/skills/<time>/` before it puts the current skill in place (INIT-CONFLICT-HELP). SKILL-CLEANUP uses the same backup for skills a release no longer ships. The code for this grew to about 550 lines in `plugin/cli/src/specone/tools.py`. Much of it checks things that add no safety. Common tools keep an old copy with one plain rename and no extra checks. This spec keeps the three safety promises and removes the rest. An edited copy is never lost. The backup path is always named. A failure leaves the old copy in place, or names where it is. Users see the same paths, JSON and text as today, except in the two cases AC02 and AC03 name.

## Expected outcome

| Measure | Before | After |
|---|---|---|
| Lines of `plugin/cli/src/specone/tools.py` (`wc -l`) | 1,690 | at most 1,570 (net drop of at least 120 in this spec's code commit) |
| Backup helpers in `tools.py`: `_Backups`, `_listing`, `_retired_listing`, `_kept_backup` | 4 | 0 |
| INIT-CONFLICT-HELP and SKILL-CLEANUP tests passing | all | all; 3 tests change and 1 is added (AC02, AC03) |

## Users and scenarios

- A user runs `specone init --replace-skills`: the same skills are replaced, the same backup paths are printed, and nothing is lost.
- A user edits a skill folder while init runs: the edit is moved to the backup with the rest of the folder, instead of init stopping with "changed since planning".
- A maintainer reads the backup code: it is one small helper and one plain rename per folder.

## Requirements

- When `--replace-skills` moves a conflicting folder, the system shall move it whole with one rename into the backup folder, without comparing it again to its state at planning.
- When the first old copy of a run moves, the system shall make the backup folder then, with the next free numbered suffix when the name is taken.
- When a step fails before the old copy has moved, or after it was moved back, the system shall leave it at its path and remove the empty backup folders it made in this run.
- When a later init places a skill fresh after a double failure, the system shall report it like any fresh skill.

## Acceptance criteria

### BACKUP-LIGHT-AC01: Same backup results with less code

- **Given** the cases of the INIT-CONFLICT-HELP and SKILL-CLEANUP tests: a conflicting copy of a current skill, an edited retired copy, a shared or linked tool folder, a taken backup name (`<stamp>` and `<stamp>-2`), a name taken between planning and the move, `--dry-run`, a backup folder that is a link or a file, and a failure at each step
- **When** `specone init --replace-skills` runs with and without `--json`
- **Then** the existing INIT-CONFLICT-HELP and SKILL-CLEANUP tests pass, apart from the four this spec changes (Constraints); no new test restates them
- **And** the backup folder is made only when the first old copy moves; with `--dry-run` nothing is made
- **And** a name taken at planning or at the move gets the next free number (`<stamp>-3`, then `-4`), never a stacked suffix such as `-3-2`, and an earlier backup is never merged into
- **And** when a step fails before the old copy has moved, or the old copy is moved back after a failed move into place, it is at its path again and the backup folders this run made and left empty are removed

### BACKUP-LIGHT-AC02: A folder changed after planning is moved whole

- **Given** a conflicting real folder planned for `--replace-skills` (a current skill or a retired one), and a file added to it after planning (patched in tests)
- **When** init moves it
- **Then** the folder, with the added file, is moved whole to the backup path named at planning, and init does not stop with "changed since planning"
- **And** for a current skill the current skill is put in place and init exits 0; for a retired skill nothing is put in its place and init exits 0
- **And** a conflicting real folder with a subfolder that cannot be listed (no read permission) is replaced or moved whole like any other real folder, also for a current skill, instead of staying a conflict "cannot be listed"
- **And** when the target is gone or cannot be moved at that moment, the step fails as in INIT-CONFLICT-HELP-AC04 and SKILL-CLEANUP-AC04: nothing else is moved and init exits 1 naming the skill

### BACKUP-LIGHT-AC03: The next init after a double failure reports a plain placement

- **Given** an INIT-CONFLICT-HELP-AC04 double failure that left a skill missing and its old copy in the backup
- **When** a later plain `specone init` runs
- **Then** the current skill is placed fresh and its text line is the usual `copied <path> (<tools>)` or `linked <path> (<tools>)`, with no "an old copy is kept in" note
- **And** the old copy stays in the backup, unchanged

## Constraints and non-goals

- Evidence (read 2026-12-23): `tools.py` has 1,690 lines; before INIT-CONFLICT-HELP (commit `29533db1`) it had 1,063. The parts this spec removes or shrinks: the `Listing` alias (`tools.py:41-42`), `check_backup_dir` (`:721-751`), `_free_backup` (`:754-760`), `_listing` (`:763-785`), `_kept_backup` (`:800-822`), `_retired_listing` (`:825-841`), the listing and kept lines of `plan_tools` (`:954-961`) and `_plan_retired` (`:883-885`), the listing check in `_replace` (`:1250-1254`) and in `_still_retired` (`:1287-1288`), the `_Backups` class (`:1150-1209`), the `listing` and `kept` fields of `ToolItem` (`:184-187`, `:201-202`) the kept line of `report_lines` (`:1582-1583`) and the "fix its permissions" step of `_fix_step` (`:1627`), which only the `cannot be listed` reason reached.
- Kept as they are: the hidden staging folder and swap of `_swap`, shared with `_update` (INIT-CONFLICT-HELP-AC04, SKILL-UPGRADE); the double-failure restore line; the dedupe by real folder; `.specone/.gitignore` with `backup/`; the backup folder checks of INIT-CONFLICT-HELP-AC03 (one shorter function). No JSON field, schema or method changes; `docs/cli-json.md` and `docs/troubleshooting.md` do not change.
- Why no re-check before a move to the backup: the whole folder moves with one `os.replace`, so a change made after planning moves with it and is kept. The re-check protected nothing. Deletes keep their re-check (SKILL-UPGRADE, SKILL-CLEANUP-AC04, unchanged), because a deleted copy cannot come back.
- Similar tools: GNU coreutils `cp`, `mv` and `install` with `--backup=numbered` rename the old file to `<name>.~N~` with the next free number. Ansible's `backup: yes` keeps a copy with a time stamp in its name. The oh-my-zsh installer renames `~/.zshrc` to `~/.zshrc.pre-oh-my-zsh`. None of them compares the old file again before the rename, and none reports an old backup on a later run.
- Two inits at once: each run makes its own backup folder with an exclusive `mkdir`, so the second gets the next number. If the second moves what the first just placed, that is the current skill, kept in the second backup, so nothing is lost.
- A folder that became a link or a file after planning is moved as it is; links are moved, never followed or opened (INIT-CONFLICT-HELP-AC02).
- Windows: `os.replace` of a folder fails when a file in it is open; that is a failed step (AC02), as today.
- The backup folder name at planning comes from the same clock as today (`utc_stamp`, patched in tests), so dry-run output is unchanged.
- Tests: the INIT-CONFLICT-HELP and SKILL-CLEANUP tests stay. These four change: `test_INIT_CONFLICT_HELP_AC04_changed_since_planning_left_as_is` and `test_SKILL_CLEANUP_AC04_backup_changed_since_planning` now expect the move (AC02); `test_INIT_CONFLICT_HELP_AC04_double_failure_names_restore_line` drops its last check of the backup note (AC03); one new test covers an unlistable current-skill conflict (AC02). A test with a BACKUP-LIGHT AC ID is added for each AC.
- Amends INIT-CONFLICT-HELP-AC02 (drop "and the re-check does not fail it"), INIT-CONFLICT-HELP-AC04 ("a copy changed since planning is left as it is and init exits 1" becomes "is moved whole to the backup with its changes"; the later plain init no longer names the backup folder), the INIT-CONFLICT-HELP Constraints lines on the lstat re-check and on two inits racing, SKILL-CLEANUP-AC02 (drop "re-check before the move") and SKILL-CLEANUP-AC04 (with `--replace-skills`, a copy changed since planning is moved whole with its changes). Each gets a History line through `specone amend` and the owner's approval (D0034).
- Out of scope: the conflict and fix texts of `conflict_warning`, `_fix_step` and `report_lines`, other than the kept note; backup clean-up (specone never deletes backups); any new flag.
- Tests: 1-2 per Then/And clause; no repeated cases; no layout checks.
- No new dependency, no network.

## Glossary

- **Backup folder**: `.specone/backup/skills/<UTC time>[-n]/`, where `--replace-skills` keeps old copies (INIT-CONFLICT-HELP).
- **Re-check**: comparing a folder again, just before it moves, with what init saw at planning.
- **Planning**: the first pass of init, which decides each skill's method and backup path before anything is written.
- **Double failure**: the move of the new copy into place fails, and moving the old copy back fails too (INIT-CONFLICT-HELP-AC04).
- **Retired skill**: a `specone-*` skill an earlier release shipped and the current one does not (SKILL-CLEANUP).

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-23: Created (v0.32, proposal S6 in `docs/proposals/2026-12-22-standards-followups.md`; owner put it into v0.32 on 2026-12-23).
- 2026-12-23: Spec review applied: AC01 names the ACs it keeps, cleanup after an undone move, test count in Expected outcome.
- 2026-12-23: Redundancy pass: AC01 no longer restates INIT-CONFLICT-HELP and SKILL-CLEANUP results (their tests stay the proof); the double-failure And-line and the unchanged delete re-check And-line cut.
- 2026-12-24: Done (full lane); change note changes/2026-12-24-backup-light.md.
