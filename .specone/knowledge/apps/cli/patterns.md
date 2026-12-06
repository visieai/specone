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
