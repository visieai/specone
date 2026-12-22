# Design: specone init removes untouched skills a release no longer ships (SKILL-CLEANUP)

## Host plan

None.

## Approach

`plan_tools` gains a retired-skill pass per tool, after that tool's current
items: the retired names are the `specone-*` names in `skill-releases.json`
(`load_releases`) that the current skills folder does not ship, sorted. A tool
folder that resolves outside the project is skipped; otherwise each retired
name is checked with `lexists` only (no folder listing). A real folder whose
`_release_hashes(strict=True)` is empty or equals one release of that name is
`remove` (kind `folder`, hashes kept for the re-check). A dangling link whose
text is exactly the relative link init writes to `<skills folder>/<name>`, or
a plain link file with that text (`_is_link_file`), is `remove` (kind `link`
or `file`). Any other link or file is a `conflict` with reason `a link` /
`not a folder`; any other real folder is a `conflict` marked retired (listing
taken; unlistable gets `cannot be listed`), and with `--replace-skills` it
becomes `remove` with a `backup` path from the run's backup root. Items are
deduped by the resolved real target path, so a shared or linked tool folder
plans one item reported per tool.

`apply_tools` runs every link, copy and update first, then the removals,
each real target once. A plain removal re-checks the target (hashes, or the
link text), moves it with one `os.replace` into a fresh
`.<name>-rm-<suffix>` staging folder (`tempfile.mkdtemp`) next to it, then
`rmtree`s that folder; errors name the skill, the step and the paths removed
so far. A removal with a backup re-checks the lstat listing and moves the
folder whole into `_Backups.folder(...)`, cleaning empty backup folders on
failure. `report_lines` prints `removed` / `would remove` with `no longer
shipped by specone` or the backup, and a retired conflict ends with `no
longer shipped by specone, and it differs from every release; left as is`.
`conflict_warning` needs no change: a retired conflict is a real folder
without a reason, so it already counts among the folders `--replace-skills`
fixes.

Rejected: a second hash scheme or newline normalisation (SKILL-UPGRADE
compares exact bytes); listing tool folders for unknown `specone-*` names (the
user's own skills).

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/tools.py | retired planning, `remove` method and `_remove`, report text, docstring | AC01-AC04 |
| plugin/cli/tests/test_skill_cleanup.py | new tests | AC01-AC04 |
| docs/schemas/init-1.schema.json | `remove` in the method enum | AC01 |
| docs/cli-json.md | `remove` method | AC01 |
| specs/features/upgrade-test/spec.md | History line (amended by this spec) | AC01 |
| specs/features/install-any-tool/spec.md | History line (amended by this spec) | AC01 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `os.replace`, `os.unlink`, `os.readlink`, `tempfile.mkdtemp`, `shutil.rmtree` | Python 3.11+ stdlib | already used in tools.py |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for SKILL-CLEANUP-AC01 to AC04 (covers: SKILL-CLEANUP-AC01, SKILL-CLEANUP-AC02, SKILL-CLEANUP-AC03, SKILL-CLEANUP-AC04)
- [x] 1.2 Plan retired items: untouched, edited, links, dedupe, report and schema (covers: SKILL-CLEANUP-AC01, SKILL-CLEANUP-AC02, SKILL-CLEANUP-AC03; reuse: _release_hashes (plugin/cli/src/specone/tools.py:517), _is_link_file (plugin/cli/src/specone/tools.py:589), _listing (plugin/cli/src/specone/tools.py:752))
- [x] 1.3 Remove after the writes, with staging, backup and failure handling (covers: SKILL-CLEANUP-AC01, SKILL-CLEANUP-AC02, SKILL-CLEANUP-AC04; reuse: _Backups (plugin/cli/src/specone/tools.py:1048), _inside_parent (plugin/cli/src/specone/tools.py:882))
- [ ] 1.4 History lines on UPGRADE-TEST and INSTALL-ANY-TOOL (covers: SKILL-CLEANUP-AC01; new pattern: docs only)
