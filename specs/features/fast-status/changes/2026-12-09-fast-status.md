# Change note: status, validate and context read each spec's files once (FAST-STATUS)

- Type: feature
- Date: 2026-12-09
- Spec: `specs/features/fast-status/spec.md`
- Commit range: 45be9e90373ac5cf1ee2d8a1b1edb965bffaa8d5..HEAD

## What changed

`specone status`, `specone validate` and `specone context` now read each
spec's `state.json`, `design.md` and each test file at most once per command,
and walk the test-file tree at most once. Their output, exit codes and order
are unchanged (golden outputs captured from the code before the change).

- `validate`: the checks share one per-call read cache on `CheckContext`
  (state per spec ID, test scan per `check_syntax` flag). Before, one
  `state.json` was read up to 3 times (approval, trace `--from-state`, plan
  checks) and the test tree was walked twice when a spec was in a late state.
- `status` and the validate cache pass the loaded spec to `load_state`, so
  `spec.md` is no longer parsed a second time to find the spec folder.
- `context` counts design.md tokens from the text `load_design` already read.
- `scan_tests`: the "inside a spec folder" check is a set lookup (was 404,000
  tuple compares on the benchmark), and lines without `AC` skip the AC search.
- Caches live for one command call only; nothing is module-wide. These
  commands write no files, so no cache entry needs dropping.

### Speed (`make bench`: 200 specs x 7 ACs, 2,000 test files)

Medians of 3 alternating runs (before = commit 6db0825 in a separate
worktree, after = this branch), each run `--repeat 7`, same machine, bytecode
compiled for both. Other builds ran on the machine, so timings are noisy.

| Command | Before (ms) | After (ms) |
|---|---|---|
| `specone validate` | 342.6 | 306.9 |
| `specone status` | 326.1 | 296.5 |
| `specone context BENCH-S001` | 293.3 | 276.6 |
| `specone next` | 216.1 | 215.8 |

Goal (< 300 ms, not a CI gate): met for `status` and `context`; `validate`
is about 7 ms over. The remaining time is mostly process start and imports
(`specone next`, which reads no test files, takes about 215 ms) and reading
the 2,000 test files once.

### Files changed outside the spec's `code:` list (the profile showed them)

- `plugin/cli/src/specone/state.py`: optional `spec=` on `load_state`,
  `state_path`, `record_file`, `spec_folder` (profile: `_folder_id`
  re-parsed every spec.md, 400 `parse_spec` calls for 200 specs).
- `plugin/cli/src/specone/approve.py`: the approval check reads state and the
  test scan through the per-call cache (profile: `_approval_check`
  `load_state` per spec; second `scan_tests`).
- `plugin/cli/src/specone/knowledge.py`: the plan check reads state through
  the cache (third `state.json` read per spec).
- `plugin/cli/src/specone/workflow.py`: `Design` keeps the text
  `load_design` read (design.md was opened twice by `context`).

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| FAST-STATUS-AC01 | new | `plugin/cli/tests/test_fast_status.py` |
| FAST-STATUS-AC02 | new | `plugin/cli/tests/test_fast_status.py`, goldens in `plugin/cli/tests/fixtures/fast_status/` |

## Decisions made during the work

- Lane: switched quick to full before building, because the profile showed
  at least 6 code files (quick limit 3).
- Plan revision: task 2.7 needed `workflow.py` (the design text is not kept
  on `Design` otherwise); added to the plan instead of copying the parser.
- No waivers and no forced moves. Open review findings: F1 (minor, no direct
  unit test of `spec_folder(spec=)` fallback; covered by the odd-folder
  goldens) and F7 (minor, this change note; written now).

## Follow-ups

- `validate` stays just over 300 ms on the benchmark: process start and the
  import of every command module (`cli.build_parser`, about 80 ms under the
  profiler) are now the largest cost; lazy command imports would be a
  separate spec.
- `context --task` with an app at the project root walks the tree a second
  time (`_test_helpers`); not covered by AC01.
- `patterns.md` example "How we check that a path is inside a folder" now
  points at the set lookup; the updated entry is in
  `patterns/fast-status.md`.
