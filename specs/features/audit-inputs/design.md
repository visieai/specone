# Design: Audit reads every input it is given and reports it safely (AUDIT-INPUTS)

## Host plan

None.

## Approach

Seven small fixes, each at the place the input is read or shown:

1. **npm alias (AC01).** After `_trees` (which still walks the lockfile by
   folder name), `_npm_aliases` reads each app's `package-lock.json`
   (v2/v3 `packages`, app entry before root entry) and maps a top-level
   folder to the entry's real `name` when the entry is a registry one, the
   name differs from the folder, and the folder key is not private or named
   private. `_real_names` rebuilds the detection with the real names for
   the query steps (`collect`, `transitive_marks`); the alias is kept per
   query and added as `alias` to the advisory and `packages` row.
   `_label` prints `minimist (installed as aliased)` in text, issue rows,
   fix text and the SARIF fix.
2. **Includes (AC02).** `stack/python.py` gets `requirement_files`: the
   app's top-level requirements files in today's order, each followed by
   the files it includes (`-r`, `--requirement`), resolved from the
   including file's folder; each file is read once (top-level files are
   reserved for their own read), so cycles end. A missing file, a path
   outside the project root, a secret name, a URL or an unreadable file
   gives `requirements_include_unread` (root-relative file and line, the
   include as written; a URL include is shown as `<URL>`) and is never
   opened or fetched. Included pins keep their own file and line and take
   the group of the top-level file. `private_settings` reads the same file
   list, so an index option in an included file is seen (AUDIT-PRIVATE-AC02).
3. **URL and VCS lines (AC03).** `read_requirements` names `name @ url`
   and `#egg=name` lines as dependencies with `constraint ""` and the new
   internal `Dependency.direct_url` flag (not in JSON); `collect` lists them
   as `not_checkable`, reason `not a registry version`, constraint null.
   Unnamed URL/VCS lines give `requirement_unnamed` (file and line only).
   Local paths (`.`, `./x`, `/x`, `file:` without a name) are skipped.
4. **`--sarif` path (AC04, AC05).** `_sarif_target` refuses `-`, an
   existing folder and a path under a file, after the existing root,
   secret and specone-owned checks; an existing file is replaced only when
   it is at most 1 MB, valid JSON and `runs[0].tool.driver.name` is
   `specone`. All refusals are `UsageError` (exit 2) and run before
   detection and any OSV call.
5. **Issue cap (AC06).** `issue_text` counts the "How to fix" section and
   the cut line before adding each row, so the whole text stays at or
   under 60,000.
6. **`app_missing` (AC07).** `run` checks each `[[apps]]` path and adds the
   warning first in `warnings`.
7. **One line (AC08).** `one_line` turns C0, DEL, C1, U+2028/2029 and the
   Unicode bidi controls into spaces; `_text` applies it to each line and
   `_cell` to each cell. JSON keeps raw values.
8. **Go `v` (AC09).** `advisory` prefixes `v` to a Go module's
   `upgrade_to` (not `stdlib`); `fixed` keeps OSV's text.

Rejected: a new `Dependency` JSON key for URL lines (stack schema change);
renaming aliases before the tree walk (the walk finds entries by folder).

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/src/specone/audit.py` | alias map and label, URL rows, sarif checks, issue cap, `app_missing`, `one_line`, Go `v`, included files in `private_settings` | AC01, AC03-AC09 |
| `plugin/cli/src/specone/stack/python.py` | includes, URL/VCS lines | AC02, AC03 |
| `plugin/cli/src/specone/stack/locks.py` | `package_lock_aliases` | AC01 |
| `plugin/cli/src/specone/stack/model.py` | warning codes, `direct_url` | AC02, AC03 |
| `docs/schemas/audit-1.schema.json`, `stack-1`, `init-1`, `docs/cli-json.md` | `alias` key, warning codes | AC01-AC03 |
| `plugin/cli/tests/test_audit_inputs.py` | tests | AC01-AC09 |

## Tasks

- [x] 1.1 Write failing tests for AUDIT-INPUTS-AC01 to AC09 (covers: AUDIT-INPUTS-AC01, AUDIT-INPUTS-AC02, AUDIT-INPUTS-AC03, AUDIT-INPUTS-AC04, AUDIT-INPUTS-AC05, AUDIT-INPUTS-AC06, AUDIT-INPUTS-AC07, AUDIT-INPUTS-AC08, AUDIT-INPUTS-AC09; reuse: Case (plugin/cli/tests/test_fix_deps_init.py))
- [x] 1.2 npm alias queried by its real name, with `alias` (covers: AUDIT-INPUTS-AC01; reuse: _npm_registry_entry (plugin/cli/src/specone/stack/locks.py))
- [x] 1.3 Included requirements files read or named (covers: AUDIT-INPUTS-AC02; reuse: AppFiles (plugin/cli/src/specone/stack/files.py))
- [x] 1.4 URL and VCS requirement lines listed (covers: AUDIT-INPUTS-AC03; reuse: logical_lines (plugin/cli/src/specone/stack/python.py))
- [x] 1.5 `--sarif` refusals before any OSV call (covers: AUDIT-INPUTS-AC04, AUDIT-INPUTS-AC05; reuse: _sarif_target (plugin/cli/src/specone/audit.py))
- [x] 1.6 Issue text cap counts every part (covers: AUDIT-INPUTS-AC06; reuse: issue_text (plugin/cli/src/specone/audit.py))
- [x] 1.7 `app_missing` warning (covers: AUDIT-INPUTS-AC07; reuse: apps_from_config (plugin/cli/src/specone/stack/detect.py))
- [x] 1.8 One-line text output (covers: AUDIT-INPUTS-AC08; reuse: _cell (plugin/cli/src/specone/audit.py))
- [x] 1.9 Go module upgrades keep the `v` (covers: AUDIT-INPUTS-AC09; reuse: advisory (plugin/cli/src/specone/audit.py))
