---
id: INIT-CONFLICT-HELP
title: A skill conflict names its fix, and init --replace-skills replaces it with a backup
status: active
owner: akmamun
app: cli
code: []
tests: []
depends_on: [INSTALL-ANY-TOOL, SKILL-UPGRADE, SWAP-ROLLBACK-FAIL]
last_reviewed: 2026-12-24
---

# A skill conflict names its fix, and init --replace-skills replaces it with a backup

## Purpose

`specone init` copies its skills into each AI tool's folder. A copy that matches no specone release is a conflict and is left alone. In pilot projects such copies came from a pre-release build, and users had to find and delete them by hand. Now the warning names one exact command. `specone init --replace-skills` swaps in the current skill and keeps the old copy in a backup folder. Nothing is lost, and nothing outside specone's own skill folders is touched.

## Users and scenarios

- A user sees `skills_conflict`: the message tells them the exact `specone init ... --replace-skills` command to run.
- They run it: each conflicting specone skill is replaced, the old copy is kept under `.specone/backup/`, and the report says where.
- A user edited a specone skill on purpose: without the flag nothing changes, as today.

## Requirements

- When init reports a `skills_conflict` that `--replace-skills` can fix, the system shall name the exact command in the warning and in the text report.
- When `specone init --replace-skills` runs, the system shall replace each conflicting `specone-*` skill folder inside the project with the current skill, after moving the old one to a new backup folder.
- When a conflict is not a real folder inside the project, or is a leftover of a failed update, the system shall leave it as a conflict even with `--replace-skills`.
- When replacing fails, the system shall leave the old copy in place, or say exactly where it is and how to restore it.

## Acceptance criteria

### INIT-CONFLICT-HELP-AC01: The warning names the fix

- **Given** a project where one `specone-*` skill copy differs from the current skill and from every release
- **When** `specone init` (or `specone init --tools <list>`) runs, with and without `--json`
- **Then** the `skills_conflict` message and the text report's conflict note name the exact command for this run
- **And** that command is the same launcher, plus the same `--tools <list>` when it was given, plus `--replace-skills` (for example `specone init --tools codex --replace-skills`)
- **And** the note says old copies are kept in `.specone/backup/`, or the user may remove one by hand after saving their changes
- **And** `--replace-skills` is offered only when at least one conflict is a real folder inside the project
- **And** each AC03 conflict is named with its reason (not a folder, a link, outside the project) and the step to fix it by hand
- **And** the warning's `code`, `files` and the exit code 0 are unchanged; a SWAP-ROLLBACK-FAIL-AC02 leftover keeps its own restore step

### INIT-CONFLICT-HELP-AC02: --replace-skills replaces conflicting copies and keeps a backup

- **Given** a conflicting copy `.claude/skills/specone-<skill>/` (a real folder; a file in it changed, added or removed), an untouched copy of an older release, an `unchanged` skill, and another team skill `.claude/skills/my-skill/`
- **When** `specone init --replace-skills --json` runs
- **Then** the old folder is moved whole with one `os.replace`; links inside it are moved, never followed or opened
- **And** it lands in `.specone/backup/skills/<UTC time YYYYMMDDTHHMMSSZ>/.claude__skills/specone-<skill>/` (the flattened tool folder, see Glossary)
- **And** the current skill is always copied, as a SKILL-UPGRADE update does, also inside a submodule
- **And** the item's method is `update`, and its JSON item has `backup` with that root-relative POSIX path
- **And** the text line reads `updated <path> (<tools>): old copy kept in <backup>`, and the path is not in `skills_conflict`
- **And** the release copy is `update`d as before (no backup); the `unchanged` skill and `my-skill` are byte-for-byte unchanged; exit 0
- **And** a path shared by two tools, or two tool paths that resolve to the same real folder, is replaced once with one backup; the second is reported `update` with the same backup
- **And** a backup folder name already present gets a numbered suffix (`-2`, `-3`, ...), so an earlier backup is never overwritten or merged into
- **And** `--replace-skills --dry-run` reports `would update` with the backup path it would use and writes nothing (no backup folder made)
- **And** `specone init --replace-skills` with no `--tools` and no recorded tools writes nothing, prints `no tools to check; pass --tools <list>` and exits 0
- **And** every `specone init` adds the line `backup/` to `.specone/.gitignore` (with its other lines, `GITIGNORE_LINES` in `plugin/cli/src/specone/init.py`), so backups are never committed; the project's own `.gitignore` is never touched

### INIT-CONFLICT-HELP-AC03: Only specone's own skill folders inside the project are replaced

- **Given** `--replace-skills` and conflicts that are: a symlink (to anywhere), a plain file named `specone-<skill>`, a tool folder that resolves outside the project (for example `.agents -> ../elsewhere`), or a SWAP-ROLLBACK-FAIL-AC02 leftover
- **When** init runs
- **Then** each stays a `conflict` and init exits 0
- **And** its text report line ends with `: not replaced (<reason>)`, the `skills_conflict` message names the path and reason as in AC01, and `files` lists it as before
- **And** nothing at its path, behind its link or outside the project is read, moved or written; only entries named `specone-*` in a tool's skills folder are ever looked at
- **And** when `.specone/backup/skills` or a parent is a link, resolves outside the project, or is not a folder, init exits 1 before any skill is moved, names that path and writes nothing

### INIT-CONFLICT-HELP-AC04: A failed replace loses nothing

- **Given** `--replace-skills` with one conflicting copy, and a failure (patched in tests) at each step: making the backup folder, writing the new copy, moving the old copy to the backup, moving the new copy into place
- **When** init runs
- **Then** the new copy is written into a hidden staging folder next to the target first (as `_update` does)
- **And** when any step fails before the old copy has moved, the old copy stays in place, staging and any empty backup folder are removed, and init exits 1 naming the skill and the error
- **And** when the move into place fails, the old copy is moved back from the backup and init exits 1
- **And** when that move back fails too, staging is removed and init exits 1 naming the backup folder that holds the old copy, the skills already replaced in this run (as SWAP-ROLLBACK-FAIL-AC01) and the restore line `remove <path> if present, then run: mv <backup>/<flat folder>/specone-<skill> <path>`
- **And** after that double failure, a later plain `specone init` places the current skill as a fresh target, reported like any fresh skill, and the old copy stays in the backup
- **And** with two conflicting copies where the second fails at any step, the first stays replaced with its backup kept; the exit-1 error names the skills replaced so far with their backup paths, and no later item is written
- **And** a copy changed since planning is moved whole to the backup with its changes (BACKUP-LIGHT-AC02)

## Constraints and non-goals

- Amends INSTALL-ANY-TOOL-AC03 (conflict text; "no file is modified" holds only without `--replace-skills`), SKILL-UPGRADE-AC02 ("no file in it changes" holds only without `--replace-skills`) and the CLI-INIT `.specone/.gitignore` constraint (it also ignores `backup/`). Approving this spec is the owner's decision to make that change (D0034); each gets a History line. SWAP-ROLLBACK-FAIL-AC01 and AC02 stay as they are.
- Code touched: `plan_tools`, `apply_tools`, `_plan_one`, `_update`, `conflict_warning` and `report_lines` in `plugin/cli/src/specone/tools.py`.
- The flag is explicit; init never replaces a conflict on its own. It only acts on tools given with `--tools` or recorded in the config.
- There is no re-check before the move (BACKUP-LIGHT): the whole folder moves with one `os.replace`, so a change made since planning moves with it and is kept. File contents are not read and links are not followed, because a conflict may hold links or special files.
- Always a copy, never a link: the staging and rollback flow stays the same as SKILL-UPGRADE's update.
- The backup path is flattened (`.claude/skills` becomes `.claude__skills`), so no AI tool skills folder exists inside the backup and no tool loads the old copy as a second skill. Init adds `backup/` to `.specone/.gitignore` (the file it already manages), never to the project's own `.gitignore`; the report says the backup can be deleted when no longer needed. Backups are never removed by specone.
- After a double failure the next plain init places the current skill: the old copy is safe in the backup, outside the tool folder, so nothing is lost. The leftover check (`_leftover_staging`) does not apply, because staging is removed.
- A conflicting symlink is not replaced, even inside the project: the user decides (deleting a link loses nothing, so they can remove it and run init again).
- The backup folder is created with an exclusive mkdir (if it exists, try the next suffix). There is no lock: when two inits race, each makes its own numbered backup folder; what the later one moves is kept in its backup, so nothing is lost (BACKUP-LIGHT).
- `backup` (string, root-relative POSIX, optional, only on items replaced by `--replace-skills`) is added to `docs/schemas/init-1.schema.json` and `docs/cli-json.md`. The schema stays `specone.init/1` because the field is optional.
- Paths in messages and JSON are root-relative POSIX on every OS; the time stamp is UTC; tests pass a fixed clock. Moves use `os.replace` inside the project; a move that fails (for example across file systems) is a failure under AC04. No new dependency.
- Windows: a move that fails because of path length or a locked file is a failure under AC04. The restore line stays `mv`, which works in PowerShell (the default shell) and POSIX shells; cmd.exe users use `move`.
- Docs: `docs/troubleshooting.md` (or the init section) gains the command; the `specone:init` skill text is out of scope.

## Glossary

- **Conflicting copy**: a `specone-*` skill folder that is neither the current skill nor an untouched copy of any release.
- **Release**: a published specone version whose skill hashes are listed in `skill-releases.json`.
- **Backup folder**: `.specone/backup/skills/<time>/` holding each replaced copy under its flattened tool folder.
- **Flattened tool folder**: the tool's skills folder path with each `/` written as `__`, for example `.claude__skills`.
- **Staging folder**: a hidden folder next to the target that holds the new copy before it is moved into place.
- **Leftover (of a failed update)**: a staging folder that still holds the old copy after an update failed twice (SWAP-ROLLBACK-FAIL-AC02).

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-22: Created (v0.32 plan item C4).
- 2026-12-22: Spec review applied: exact command, flattened backup path, always a copy, double-failure follow-up, backup path checks, schema field.
- 2026-12-22: Amended (owner decision 2026-12-22): `specone init` adds `backup/` to `.specone/.gitignore`, so backups are never committed; the project's own `.gitignore` is never touched.
- 2026-12-22: INIT-CONFLICT-HELP-AC02 amended: Owner decision 2026-12-22: init adds backup/ to .specone/.gitignore
- 2026-12-23: INIT-CONFLICT-HELP-AC02, INIT-CONFLICT-HELP-AC04 amended: BACKUP-LIGHT: no re-check before a move to the backup (AC02: a copy changed since planning moves whole with its changes); a later plain init after a double failure reports a plain placement (AC04); Constraints on the lstat re-check and two inits racing updated
- 2026-12-24: Done (full lane); change note changes/2026-12-24-init-conflict-help.md.
