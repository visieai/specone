# Patterns from FAST-STATUS

## How we read a spec's state inside a validate check

- Use: `plugin/cli/src/specone/approve.py:489` (the canonical example; also `plugin/cli/src/specone/knowledge.py:280`)
- Helper: `CheckContext.state` in `plugin/cli/src/specone/validate.py` (reads `state.json` once per validate call through `ctx.cache.states`; a `SpeconeError` is cached and raised again on every call, so catch it as `load_state` callers do). Never call `load_state` directly in a check.
- Paths: `plugin/cli/src/specone/validate.py`, `plugin/cli/src/specone/approve.py`, `plugin/cli/src/specone/knowledge.py`

<!-- source: plugin/cli/src/specone/validate.py:136, updated: 2026-12-09 -->

## How we share the test-file scan between validate checks

- Use: `plugin/cli/src/specone/trace.py:656` (`_trace_check`; also `plugin/cli/src/specone/approve.py:522` with `check_syntax=False`)
- Helper: `context_scan(ctx, check_syntax)` in `plugin/cli/src/specone/trace.py` (one `scan_tests` per `check_syntax` flag per call, kept in `ctx.cache.scans`). Never call `scan_tests` directly from a check.
- Paths: `plugin/cli/src/specone/trace.py`, `plugin/cli/src/specone/approve.py`

<!-- source: plugin/cli/src/specone/trace.py:611, updated: 2026-12-09 -->

## How we find a spec's state or record files when the spec is already loaded

- Use: `plugin/cli/src/specone/status.py:59` (`load_state(project, spec_id, spec=spec)`; also `plugin/cli/src/specone/validate.py:153`)
- Helper: the `spec=` keyword of `load_state`, `state_path`, `record_file` and `spec_folder` in `plugin/cli/src/specone/state.py` (skips reading `spec.md` again only when `spec.id` matches, the lower-cased folder is not a symlink and `spec.path` is `<folder>/spec.md`; otherwise the old lookup, so the result is the same)
- Paths: `plugin/cli/src/specone/state.py`, `plugin/cli/src/specone/status.py`, `plugin/cli/src/specone/validate.py`

<!-- source: plugin/cli/src/specone/state.py:263, updated: 2026-12-09 -->

## How we count the tokens of a file we already read

- Use: `plugin/cli/src/specone/context.py:562` (`file_tokens(project, design.path, text=design.text)`)
- Helper: `file_tokens(..., text=)` in `plugin/cli/src/specone/context.py`; `Design.text` in `plugin/cli/src/specone/workflow.py` keeps the text `load_design` read (not compared, not shown)
- Paths: `plugin/cli/src/specone/context.py`, `plugin/cli/src/specone/workflow.py`

<!-- source: plugin/cli/src/specone/context.py:114, updated: 2026-12-09 -->

## How we check that a path is inside a folder (set lookup)

- Use: `plugin/cli/src/specone/trace.py:582` (`prefixes = set(_not_tests_prefixes(...))`, `lengths = sorted({len(p) for p in prefixes})`, then `any(parts[:n] in prefixes for n in lengths)` on `tuple(rel.split("/"))`)
- Helper: `_not_tests_prefixes` in `plugin/cli/src/specone/trace.py`; build the set and lengths once, outside the file loop. Supersedes the example of the same pattern in `patterns.md`.
- Paths: `plugin/cli/src/specone/trace.py`

<!-- source: plugin/cli/src/specone/trace.py:524, updated: 2026-12-09 -->

## How we prove a command reads each file once

- Use: `plugin/cli/tests/test_fast_status.py:292` (the canonical example)
- Helper: `ReadCounter` in `plugin/cli/tests/test_fast_status.py` (`active()` patches `os.open`, `io.open`, `builtins.open` and `walk_files` in `specone.trace` and `specone.context`; counts opens of tracked files and walks of the project root)
- Paths: `plugin/cli/tests/test_fast_status.py`
- Read caches live for one call only: `validate.CheckContext` holds a per-call `ReadCache` (`states` per spec ID, `scans` per `check_syntax` flag; one validate call or one plan guard). No `lru_cache`, no module-wide maps. Known gap: `context --task` with a root app walks the tree again.

<!-- source: plugin/cli/tests/test_fast_status.py:224, updated: 2026-12-09 -->
