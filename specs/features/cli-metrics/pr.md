feat(CLI-METRICS): Metrics: add entries and record a summary

## What changed

- AC text only: CLI-METRICS-AC01 names the STATE-SIZE text limit and size refusal and the 10^15 cap on `--tokens` and `--agents` (FINISH-TOUCHES), as the code already does.
- No code change of this spec's own; green run and review after the amend.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| CLI-METRICS-AC01 | Add an entry | plugin/cli/tests/test_metrics.py, plugin/cli/tests/test_skill_build.py |
| CLI-METRICS-AC02 | Record the summary | plugin/cli/tests/test_hardening.py, plugin/cli/tests/test_metrics.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| red | none | - | - |
| green | `make -C ../.. test-spec SPEC=CLI-METRICS` (in `plugin/cli`) | 0 | 2026-12-23T17:07:38Z |

No red run: the amended AC text names behavior the code already had (FINISH-TOUCHES, STATE-SIZE).

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-cli-metrics.md](changes/2026-12-24-cli-metrics.md)
