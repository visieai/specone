# Design: A skill conflict names its fix, and init --replace-skills replaces it with a backup (INIT-CONFLICT-HELP)

## Host plan

None.

## Approach

`plan_tools` gains `replace_skills`: a `conflict` that is a real, listable
`specone-*` folder inside the project becomes `update` with a `backup` path
(`.specone/backup/skills/<UTC stamp>[-n]/<flattened tool folder>/<skill>`) and
an lstat listing taken at planning. Every other conflict gets a `reason`
(`a link`, `not a folder`, `outside the project`, `cannot be listed`, or the
leftover of a failed update). `apply_tools` sends items with a `backup` to a
new `_replace`, which follows `_update`'s staging flow: copy into a hidden
staging folder, re-check the listing, make the backup folder (exclusive
mkdir, numbered suffix), `os.replace` the old folder into it, `os.replace`
the new one into place, undo on failure, and name the restore line on a
double failure. One real target is replaced once (keyed by resolved path).
`conflict_warning` and `report_lines` take the exact command
(`.specone/bin/specone init [--tools <list>] --replace-skills`, built by
`init.run`) and name reasons and fix steps. `init.run` adds the flag, checks
`.specone/backup/skills` before anything is written, and returns early with
`no tools to check; pass --tools <list>` when there are no tools. A fresh
target whose old copy sits in a backup gets the backup named in the text.

Rejected: hashing file contents for the re-check (a conflict may hold links
or FIFOs); deleting old copies (loses user changes).

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/tools.py | reasons, backup plan, `_replace`, warning and report text | AC01-AC04 |
| plugin/cli/src/specone/init.py | `--replace-skills`, command, backup dir check, no-tools exit | AC01-AC03 |
| plugin/cli/tests/test_init_conflict_help.py | new tests | AC01-AC04 |
| docs/schemas/init-1.schema.json | optional `backup` on tool items | AC02 |
| docs/cli-json.md | `--replace-skills` and `backup` | AC02 |
| docs/troubleshooting.md | the command | AC01 |
| specs/features/install-any-tool/spec.md, specs/features/skill-upgrade/spec.md | History line (amended by this spec) | AC02 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `os.replace`, `os.mkdir`, `os.walk(followlinks=False)`, `os.lstat`, `tempfile.mkdtemp`, `shutil.copytree` | Python 3.11+ stdlib | already used in tools.py |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for INIT-CONFLICT-HELP-AC01 to AC04 (covers: INIT-CONFLICT-HELP-AC01, INIT-CONFLICT-HELP-AC02, INIT-CONFLICT-HELP-AC03, INIT-CONFLICT-HELP-AC04)
- [x] 1.2 Conflict reasons, exact command in warning and report (covers: INIT-CONFLICT-HELP-AC01, INIT-CONFLICT-HELP-AC03; reuse: conflict_warning (plugin/cli/src/specone/tools.py:1024), report_lines (plugin/cli/src/specone/tools.py:979))
- [x] 1.3 `--replace-skills` planning, backup path, `_replace` with staging and backup (covers: INIT-CONFLICT-HELP-AC02, INIT-CONFLICT-HELP-AC03; reuse: _update (plugin/cli/src/specone/tools.py:763))
- [x] 1.4 Failure handling, undo, double-failure restore line and follow-up (covers: INIT-CONFLICT-HELP-AC04; reuse: _update (plugin/cli/src/specone/tools.py:763), _restore_how (plugin/cli/src/specone/tools.py:657))
- [x] 1.5 Schema, cli-json, troubleshooting, History lines (covers: INIT-CONFLICT-HELP-AC02; new pattern: docs only)
- [x] 2.1 Write failing test: every init adds `backup/` to `.specone/.gitignore`, never to the project `.gitignore` (covers: INIT-CONFLICT-HELP-AC02)
- [x] 2.2 Add `backup/` to `GITIGNORE_LINES` in init.py; docs name the ignored backup (covers: INIT-CONFLICT-HELP-AC02; reuse: _gitignore_file (plugin/cli/src/specone/init.py:788))
