# Patterns: PATTERN-PATHS

## How we keep a check from walking the project once per item

- Use: `plugin/cli/src/specone/knowledge.py:251` (the project's file list is walked on first need and kept in the check context's cache; every pattern entry is matched against that one list)
- Helper: `ReadCache.files` in `plugin/cli/src/specone/validate.py`, `GlobSet` in `plugin/cli/src/specone/trace.py`
- Paths: `plugin/cli/src/specone/knowledge.py`, `plugin/cli/src/specone/validate.py`

<!-- source: plugin/cli/src/specone/knowledge.py:225, updated: 2026-12-11 -->
