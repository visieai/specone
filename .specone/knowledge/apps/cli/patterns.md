# Patterns (cli)

## How we read an app's check command

- Use: `plugin/cli/src/specone/context.py:348` (the canonical example)
- Helper: `app_check` in `plugin/cli/src/specone/workflow.py`
- Paths: `plugin/cli/src/specone/**/*.py`

<!-- source: plugin/cli/src/specone/workflow.py:420, updated: 2026-12-06 -->

## How we check that a path is inside a folder

- Use: `plugin/cli/src/specone/trace.py:582` (the canonical example)
- Helper: `_not_tests_prefixes` in `plugin/cli/src/specone/trace.py` (resolves the folders, then returns root-relative path segments)
- Paths: `plugin/cli/src/specone/**/*.py`

<!-- source: plugin/cli/src/specone/trace.py:538, updated: 2026-12-06 -->

## How we check for uncommitted feature files

- Use: `plugin/cli/src/specone/workflow.py:1588` (testrun records `dirty`; also `plugin/cli/src/specone/findings.py:822` for review lenses)
- Helper: `dirty_feature_files` in `plugin/cli/src/specone/workflow.py` (wraps `uncommitted_files` in `plugin/cli/src/specone/context.py`; returns `[DIRTY_UNKNOWN]` or `[DIRTY_OTHER_TREE]` instead of an empty list when the state cannot be read, so it is never read as clean; None only outside git)
- Paths: `plugin/cli/src/specone/**/*.py`

<!-- source: plugin/cli/src/specone/workflow.py:1282, updated: 2026-12-06 -->
- Cross-platform rules (Windows and macOS run in CI): write text files with `newline="\n"`; never wait on pipes with `selectors` (Windows supports sockets only), read each pipe in its own thread; never use `os.execv` to hand over to another program on Windows (it exits 0 at once), run it as a child and pass its exit code on; kill a test command's whole process tree on Windows (`taskkill /T`). <!-- source: specs/features/cli-windows/design.md, updated: 2026-12-07 -->
- Proof inputs (PROOF-INPUTS): the approval also covers a spec's `test`/`tests` front matter (`test_hash`, `test_field_hashes`); `.specone/config.toml` counts as a feature file through `tools.not_proof_file` (dirty check, runs at HEAD, review scope) but not for the quick-lane count or `map --fill`. Check every state-file commit with `secrets.COMMIT_RE` before git sees it. <!-- source: specs/features/proof-inputs/design.md, updated: 2026-12-07 -->
