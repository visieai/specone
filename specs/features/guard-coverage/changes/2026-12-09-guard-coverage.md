# Change note: Coverage counts the guard hook run as a separate process (GUARD-COVERAGE)

- Type: feature
- Date: 2026-12-09
- Spec: `specs/features/guard-coverage/spec.md`
- Commit range: 45be9e9..HEAD

## What changed

`make check` (and `make coverage`) now count code that runs in child Python
processes started by the CLI tests, such as the `specone guard` hook run as a
separate process. `plugin/cli/pyproject.toml` sets `patch = ["subprocess"]`
(coverage 7.17, already pinned); the Makefile gives every process the config
and data file through absolute paths, erases old data first, combines the
per-process files (leaving no `.coverage.*` files) and then reports.
`guard.py` now shows 95% branch coverage (about 29% before) and has its own
90% floor: `coverage report --include=*/guard.py --fail-under=90`. The overall
CLI floor stays 90% (now 96%). The review Action's coverage is unchanged. No
guard tests were added: with child processes counted no real gap below the
floor remained.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| GUARD-COVERAGE-AC01 | new | plugin/cli/tests/test_guard_coverage.py |
| GUARD-COVERAGE-AC02 | new | plugin/cli/tests/test_guard_coverage.py |

## Decisions made during the work

- No version bump: the pinned coverage (7.17.5) supports `patch = ["subprocess"]` (7.10+).
- Review F1 (minor) fixed: a run-time test proves a child `specone guard` process is measured and no `.coverage.*` file remains. F2 (nit, docstring wording) left open.
- No waivers, no forced moves.

## Follow-ups

- None.
