feat(GUARD-COVERAGE): Coverage counts the guard hook run as a separate process

## What changed

`make check` (and `make coverage`) now count code that runs in child Python processes started by the CLI tests, such as the `specone guard` hook run as a separate process. `plugin/cli/pyproject.toml` sets `patch = ["subprocess"]` (coverage 7.17, already pinned; no new dependency); the Makefile gives every process the config and data file through absolute paths, erases old data first, combines the per-process files (leaving no `.coverage.*` files) and then reports. `guard.py` now shows 95% branch coverage (about 29% before) and has its own 90% floor (`coverage report --include=*/guard.py --fail-under=90`). The overall CLI floor stays 90% (now 96%). The review Action's coverage is unchanged. No guard tests were added: with child processes counted, no real gap below the floor remained.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| GUARD-COVERAGE-AC01 | Child processes count toward coverage | plugin/cli/tests/test_guard_coverage.py |
| GUARD-COVERAGE-AC02 | The guard has its own floor | plugin/cli/tests/test_guard_coverage.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-09T11:14:35Z |
| green | `make -C ../.. test` | 0 | 2026-12-09T11:29:33Z |
| green (after review fix) | `make -C ../.. test` | 0 | 2026-12-09T11:41:43Z |

## Review

Findings: 0 blocker, 0 major, 1 minor, 1 nit (spec-compliance 2, security 0). Open 1 (F2, nit), fixed 1 (F1), waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-09-guard-coverage.md](changes/2026-12-09-guard-coverage.md)
