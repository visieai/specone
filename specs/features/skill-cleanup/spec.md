---
id: SKILL-CLEANUP
title: specone init removes untouched skills a release no longer ships
status: active
owner: akmamun
app: cli
code: []
tests: []
depends_on: [SKILL-UPGRADE, INIT-CONFLICT-HELP]
last_reviewed: 2026-12-24
---

# specone init removes untouched skills a release no longer ships

## Purpose

`specone init --tools <tool>` copies or links one `specone-<skill>` folder per
skill into each AI tool's skills folder (`.claude/skills`, `.agents/skills`,
`.cline/skills`). Init only plans the skills the current release ships. When a release
drops or renames a skill, the old folder stays in the project forever. The AI
tool still loads it, so the user sees a stale skill that may run old steps.
Today the user must find and delete it by hand. With this change, init removes
such a folder when nobody edited it. It checks this with the same release hash
list SKILL-UPGRADE uses. An edited folder is kept and reported, and the user
can move it to the backup with `--replace-skills` (INIT-CONFLICT-HELP).

## Users and scenarios

- A team upgrades specone to a release that renamed `specone-foo` to
  `specone-bar`. `specone init` copies `specone-bar` and removes the untouched
  `specone-foo`, so the tool shows one skill, not two.
- A team edited `specone-foo` before the upgrade. Init keeps it, reports it as
  a conflict, and names the `--replace-skills` command that moves it to
  `.specone/backup/`.
- A team that installs specone as a git submodule has links, not copies. A
  link to a skill the submodule no longer has points nowhere; init removes it.
- A team runs `specone init --dry-run` first to see what would be removed.

## Expected outcome

| Measure | Before | After |
|---|---|---|
| Untouched `specone-*` skill folders the release no longer ships, left after `specone init` | all | 0 |
| Edited copies of such skills removed | 0 | 0 |

## Requirements

- When a tool's skills folder holds a `specone-*` folder for a skill the
  current release does not ship, and every file in it equals that skill in an
  earlier release, the system shall remove it on `specone init`.
- When such a folder matches no earlier release, the system shall keep it,
  report it as a conflict and offer `--replace-skills`.
- When `--replace-skills` is given, the system shall move such a conflicting
  folder to the backup folder and put nothing in its place.
- When `--dry-run` is given, the system shall list what it would remove and
  write nothing.

## Acceptance criteria

### SKILL-CLEANUP-AC01: Untouched retired copies are removed

- **Given** a project whose tool skills folder holds `specone-<old>/`, a skill
  the current release does not ship, and every file in it (same set of files,
  exact bytes) equals `specone-<old>` in one earlier release of the release
  hash list, or the folder is empty
- **When** `specone init --tools <tool>` (or `specone init`, re-checking the
  recorded tools) runs with `--json`
- **Then** the folder is gone and its JSON item is `{tool, path, method:
  "remove"}`; the text line reads `removed <path> (<tools>): no longer shipped
  by specone`
- **And** the path is not in the `skills_conflict` warning and the exit code
  is 0
- **And** a path shared by two tools (for example `.agents/skills` for codex
  and cursor), or two tool folders that resolve to the same real folder, is
  removed once and reported `remove` for each tool (tested with a linked
  tool folder, `.agents -> .claude`)
- **And** with `--dry-run` the item is `remove`, the text says `would remove`,
  and nothing is written or removed
- **And** a second run reports no item for that path and changes nothing
- **And** folders of skills the current release ships, other `specone-*`
  names that are not in the release hash list, and other skills (for example
  `my-skill`, `speckit-*`) are not read, reported or changed

### SKILL-CLEANUP-AC02: Edited retired copies are kept and reported

- **Given** a retired-skill folder `specone-<old>/` that is a real folder
  inside the project and matches no earlier release: a file changed (CRLF
  line ends included), a file added (a `.DS_Store` or a user file included)
  or removed, files mixed from two releases, a folder that cannot be listed,
  or one holding a link or a non-regular file
- **When** `specone init` runs without `--replace-skills`
- **Then** its method is `conflict`, the text line ends with `: no longer
  shipped by specone, and it differs from every release; left as is`, and no
  file in it changes
- **And** it is named in the `skills_conflict` warning and its `files`, and
  the note names the `--replace-skills` command as in INIT-CONFLICT-HELP-AC01;
  the exit code stays 0
- **And** with `--replace-skills` the folder is moved whole to the backup
  folder as in INIT-CONFLICT-HELP-AC02 (same path layout, numbered suffix),
  nothing is put in its place, the method is
  `remove` with `backup` set, and the text line reads `removed <path>
  (<tools>): old copy kept in <backup>`; links and special files inside are
  moved, never opened; a failed move follows AC04
- **And** `--replace-skills --dry-run` reports `would remove` with the backup
  path it would use and writes nothing

### SKILL-CLEANUP-AC03: Links to a retired skill

- **Given** a submodule install where `specone-<old>` in a tool skills folder
  is a link (or, in a clone without symlink support, a small plain file) whose
  text is exactly the relative link init writes to
  `<skills folder>/specone-<old>`, and that target does not exist
- **When** `specone init` runs
- **Then** only the link entry (or that plain file) is removed, never followed
  or opened beyond the link text; its method is `remove`, as in AC01
- **And** any other link named `specone-<old>`, a link whose target exists,
  or a plain file with any other content is a `conflict` that is never
  removed or followed, also with `--replace-skills` (as
  INIT-CONFLICT-HELP-AC03), and its line names the reason
- **And** a link whose text points at an earlier location of the skills
  folder (a moved submodule) is such a conflict

### SKILL-CLEANUP-AC04: A failed removal loses nothing

- **Given** two untouched retired copies, and a failure (patched in tests) at
  each step: the re-check, the move to the hidden staging folder, the removal
  of that staging folder, making the backup folder or moving into it with
  `--replace-skills`, and a failed copy or update of a current skill
- **When** `specone init` runs
- **Then** just before the move each copy is checked again against its hashes
  at planning; a copy changed since planning is left as it is and init exits 1
  naming it
- **And** a failed move leaves the copy in place and init exits 1 naming the
  skill and the error
- **And** a failed removal of the staging folder exits 1 naming that hidden
  folder and saying it can be deleted; no entry named `specone-<old>` remains
  in the tool skills folder, and the copy is only inside the hidden
  `.specone-<old>-rm-<suffix>` folder
- **And** a later init that ships the same skill name again places it fresh,
  not as a leftover conflict
- **And** a copy already removed stays removed, the error names the paths
  removed so far, and no later item is removed
- **And** with `--replace-skills`, a failure while making the backup folder
  or moving a retired conflict into it leaves the copy in place, removes any
  empty backup folder and exits 1 naming the skill; a copy changed since
  planning is moved whole to the backup with its changes (BACKUP-LIGHT-AC02)
- **And** when a link, copy or update of the run fails, no retired copy is
  removed and init exits 1 as before

## Constraints and non-goals

- Amends UPGRADE-TEST's constraint "A skill folder of the previous release
  that `HEAD` no longer ships is left as it is (init never deletes)": init now
  removes an untouched one, so that test expects method `remove` for it and an
  edited one stays as it is. Also narrows INSTALL-ANY-TOOL-AC03 ("no file is
  modified"): an untouched retired copy is a copy init wrote, so it may be
  removed, as SKILL-UPGRADE argued for `update`. Approving this spec is the
  owner's decision to make both changes (D0034); each gets a History line.
- A retired skill is a name in `skill-releases.json` (read by `load_releases`)
  that is not among the current `specone-*` folders that `plan_tools` lists.
  The hash list keeps every name from every earlier release tag
  (`scripts/dist.py` `release_hashes`), so a dropped skill stays in it.
- Only entries named `specone-*` whose name is in the hash list are looked
  at. A `specone-*` name specone never shipped is the user's own skill and is
  never read or reported. Hidden staging folders (`.specone-*`) and
  `.specone/backup/` are not scanned.
- Only the skills folders of the tools of this run are scanned: those given
  with `--tools`, or, without `--tools`, those recorded in the config. With
  `--tools codex`, a recorded `claude` folder is not scanned. A tool folder that resolves outside the project is not
  listed at all, so nothing outside the project is read
  (INIT-CONFLICT-HELP-AC03); its current skills are already conflicts there.
- An untouched copy uses `_release_hashes(..., strict=True)`, exactly as
  SKILL-UPGRADE: exact bytes, no newline normalisation, and a cache file, a
  link or a non-regular file makes it not untouched. A CRLF checkout or a
  `.DS_Store` is therefore a conflict; `--replace-skills` clears it with a
  backup, so nothing is lost by being strict.
- A missing, unreadable or invalid hash list means no retired name is known,
  so nothing is removed or reported and init does not fail.
- Links: a dangling link with init's exact link text is removed because it
  points nowhere and holds no data; removing it loses nothing. A link that
  still resolves, or has other text, is the user's to decide.
- A removal moves the folder into a hidden staging folder next to it with one
  `os.replace` (like `_update`), then deletes that folder, so a half-deleted
  skill is never left under the skill's name. The staging folder is named
  `.<skill>-rm-<suffix>` and the moved folder sits directly in it, with no
  `old` subfolder, so `_leftover_staging` never treats a leftover of a removal
  as a failed update.
- Removals run after every link, copy and update of the run, so a failed
  write leaves the old skill in place for a rename.
- Retired items are deduped by the resolved real path of the target, not by
  the root-relative path (`plan_tools` dedupes current skills only by the
  path string). A path shared by two tools, or a second tool folder that
  resolves to the same real folder (for example `.agents -> .claude`), is
  planned and removed once; the second tool's item is reported `remove`
  without a second move.
- Retired items come after each tool's current-skill items, sorted by skill
  name, in tool order. In the text report each path is listed once with its
  tools, as today.
- An empty retired folder holds no user data, so it counts as untouched and
  is removed without a backup (AC01). A retired folder that cannot be listed,
  or one holding a link or a non-regular file, matches no release, so it is a
  conflict (AC02); `--replace-skills` moves it whole without opening links or
  special files, as INIT-CONFLICT-HELP-AC02 does.
- A link whose text points at an earlier location of the skills folder (a
  moved submodule or templates folder) is a conflict: init cannot prove it
  wrote it. Deleting the link by hand loses nothing.
- Code names: tools are listed in `TOOLS` and planned by `plan_tools` in
  `plugin/cli/src/specone/tools.py`.
- `remove` is added to the method enum in `docs/schemas/init-1.schema.json`
  and to `docs/cli-json.md`; the schema stays `specone.init/1`, as when
  `update` was added. Paths are root-relative POSIX on every OS.
- Code touched: `plan_tools`, `apply_tools`, `report_lines` and
  `conflict_warning` in `plugin/cli/src/specone/tools.py`; the module
  docstring's "never changed" line is updated.
- Out of scope: retired skills in folders of tools no longer recorded, and
  skills a Claude Code plugin install provides (the plugin ships its own set).
- Out of scope: skill folders whose name never appears in a release tag
  (pre-release builds, other prefixes) are not retired skills. They are left
  as they are and not reported; the user removes them by hand.
- No network. No new dependency.

## Glossary

- **Retired skill**: a `specone-*` skill some earlier release shipped and the
  current release does not.
- **Untouched copy**: a folder whose set of files and their exact bytes equal
  one skill in one earlier release.
- **Release hash list**: `plugin/cli/src/specone/templates/skill-releases.json`,
  the generated per-release file hashes of every skill (SKILL-UPGRADE).
- **Backup folder**: `.specone/backup/skills/<time>/`, where `--replace-skills`
  keeps old copies (INIT-CONFLICT-HELP).
- **Staging folder**: a hidden folder next to the target that holds a copy
  while it is moved or removed.
- **Submodule install**: specone added as a git submodule; init links skills
  instead of copying them.
- **Link file**: a small plain file holding a link text, which git writes in
  place of a link when `core.symlinks=false`.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

- [x] Should an empty `specone-<old>/` folder be removed without a backup?:
  yes, it holds no user data, so it counts as untouched (AC01).
- [x] With `specone init --tools codex` in a project that also records
  `claude`, are retired skills in `.claude/skills` scanned?: no, only the
  tools of this run are scanned (Constraints).

## History

- 2026-12-22: Created at the owner's request (leftover skills after a release drops or renames one).
- 2026-12-22: Spec review applied: real-path dedupe, `-rm-` staging name, backup and failed-write cases in AC04, empty and unlistable folders, moved-submodule links, item order, untagged names out of scope.
- 2026-12-23: SKILL-CLEANUP-AC04 amended: BACKUP-LIGHT: with --replace-skills no re-check before the move to the backup (AC02); a copy changed since planning is moved whole with its changes (AC04)
- 2026-12-23: Expected outcome section added with its measures (release audit); no AC text changed.
- 2026-12-24: Done (full lane); change note changes/2026-12-24-skill-cleanup.md.
