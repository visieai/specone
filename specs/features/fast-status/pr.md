feat(FAST-STATUS): status, validate and context read each spec's files once

## What changed

`specone status`, `specone validate` and `specone context` now read each spec's `state.json`, `design.md` and each test file at most once per command, and walk the test-file tree at most once. Output, exit codes and order are unchanged (golden outputs captured from the code before the change).

- `validate`: checks share a per-call read cache on `CheckContext` (state per spec ID, one test scan per `check_syntax` flag). Before, one `state.json` was read up to 3 times and the test tree walked twice.
- `status` and the validate cache pass the loaded spec to `load_state`, so `spec.md` is not parsed again.
- `context` counts design.md tokens from the text already read.
- `scan_tests`: set lookup for the spec-folder check; lines without `AC` skip the AC search.
- Caches live for one call only; nothing is module-wide.

`make bench` medians (3 alternating runs, before = 6db0825): validate 342.6 -> 306.9 ms, status 326.1 -> 296.5 ms, context 293.3 -> 276.6 ms, next 216.1 -> 215.8 ms. Goal < 300 ms (not a gate) met for status and context; validate about 7 ms over (process start and imports now dominate).

Files changed outside the spec's `code:` list, as the profile showed: `state.py`, `approve.py`, `knowledge.py`, `workflow.py` (see the change note).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| FAST-STATUS-AC01 | Each file is read once per command | `plugin/cli/tests/test_fast_status.py` |
| FAST-STATUS-AC02 | Output is unchanged | `plugin/cli/tests/test_fast_status.py`, `plugin/cli/tests/fixtures/fast_status/` |

## Red and green

| Phase | Command | Exit code | Started (UTC) |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-09T11:14:47Z |
| green | `make -C ../.. test` | 0 | 2026-12-09T11:36:25Z |
| verify | `make -C ../.. check` | 0 | 2026-12-09T11:50:57Z |

## Review

Findings by severity: 0 blocker, 1 major, 4 minor, 2 nit. By lens: task 6, spec-compliance 1, security 0.
Fixed: 5 (F2-F6). Open: 2 minor (F1: no direct unit test of the `spec_folder(spec=)` fallback, covered by the odd-folder goldens; F7: change note, now written). Waived: 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-09-fast-status.md](changes/2026-12-09-fast-status.md)
