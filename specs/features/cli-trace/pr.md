fix(CLI-TRACE): Markdown and spec-folder files never count as tests

## What changed

A Markdown file (any case), or a file in a spec's own folder or under the
specs folder (when it is not the project root), never counts as a test,
even when a `tests` glob or a default pattern matches it. `specone validate`
reports a `tests` entry that matches only such files as an error
(`tests_glob_not_tests`). Closes project review item A3 (D0051): a spec
could name its own `spec.md` as its test.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| CLI-TRACE-AC01 | Test file discovery | plugin/cli/tests/test_trace.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| red | `PYTHONPATH=src python3 -m unittest tests.test_trace -q` (in `plugin/cli`) | 1 | 2026-12-06T15:14:24Z |
| green | same | 0 | 2026-12-06T15:18:26Z |
| red (review fixes F3, F4) | same | 1 | 2026-12-06T15:22:15Z |
| green (review fixes F3, F4) | same | 0 | 2026-12-06T15:26:07Z |
| verify | `make -C ../.. check` | 0 | 2026-12-06T15:32:31Z |

## Review

6 findings: 0 blocker, 0 major, 4 minor, 2 nit (spec-compliance 4,
security 2). Open 0, fixed 4 (F1-F4), accepted 2 (F5 by the owner, AC01
rewording queued as proposal A12; F6 design note).

Forced moves: 2, both `implementing -> reviewing`, allowed by the owner
because the spec's older tasks predate task reviews (proposal A11).

## Waivers

Waivers: none

## Change note

[changes/2026-12-06-cli-trace.md](changes/2026-12-06-cli-trace.md)
