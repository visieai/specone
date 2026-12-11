# Patterns (cli)

## How we read an app's check command

- Use: `plugin/cli/src/specone/context.py:348` (the canonical example)
- Helper: `app_check` in `plugin/cli/src/specone/workflow.py`
- Paths: `plugin/cli/src/specone/context.py`, `plugin/cli/src/specone/workflow.py`

<!-- source: plugin/cli/src/specone/workflow.py:420, updated: 2026-12-06 -->

## How we check for uncommitted feature files

- Use: `plugin/cli/src/specone/workflow.py:1588` (testrun records `dirty`; also `plugin/cli/src/specone/findings.py:822` for review lenses)
- Helper: `dirty_feature_files` in `plugin/cli/src/specone/workflow.py` (wraps `uncommitted_files` in `plugin/cli/src/specone/context.py`; returns `[DIRTY_UNKNOWN]` or `[DIRTY_OTHER_TREE]` instead of an empty list when the state cannot be read, so it is never read as clean; None only outside git)
- Paths: `plugin/cli/src/specone/workflow.py`, `plugin/cli/src/specone/context.py`, `plugin/cli/src/specone/findings.py`

<!-- source: plugin/cli/src/specone/workflow.py:1282, updated: 2026-12-06 -->

## How we hash a skill folder to compare it with a release

- Use: `plugin/cli/src/specone/tools.py:613` (planning calls `_release_hashes(target, strict=True)` and checks the result against the shipped release maps)
- Helper: `_release_hashes` in `plugin/cli/src/specone/tools.py` (SHA-256 per file, relative POSIX paths; never follows links; None for a link, a non-regular file, an unreadable folder or, when strict, a cache file; `skip_unlistable=True` only for the unchanged check). Load the maps with `load_releases`, which returns `{}` on any bad input.
- Paths: `plugin/cli/src/specone/tools.py`

<!-- source: plugin/cli/src/specone/tools.py:485, updated: 2026-12-09 -->

## How we replace an installed folder safely

- Use: `plugin/cli/src/specone/tools.py:778` (`_update` for each item whose method is update)
- Helper: `_update` in `plugin/cli/src/specone/tools.py` (writes the new copy into a hidden `tempfile.mkdtemp` folder next to the target; re-checks the target against its hashes from planning and refuses if it changed; then `os.replace` swaps; on failure puts the old copy back and removes the hidden folder, or names that folder in the error)
- Paths: `plugin/cli/src/specone/tools.py`

<!-- source: plugin/cli/src/specone/tools.py:703, updated: 2026-12-09 -->
