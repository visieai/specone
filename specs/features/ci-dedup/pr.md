feat(CI-DEDUP): CI runs each check once; clone tests build their fixture once

## What changed

- Amended only in v0.32: CI-DEDUP-AC02 now says `mass` has no `needs`; its steps skip on every pull request and run on any other event (CI-SPEED-AC01).
- No behavior change in this spec in v0.32: the AC text was amended by later specs, whose own red and green runs prove the behavior; this spec got a green rebuild and a clean end review.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| CI-DEDUP-AC01 | The check job runs each check once | plugin/cli/tests/test_ci_dedup.py |
| CI-DEDUP-AC02 | mass skips its steps on a pull request | plugin/cli/tests/test_ci_dedup.py |
| CI-DEDUP-AC03 | The clone tests build their fixture once | plugin/cli/tests/test_ci_dedup.py, plugin/cli/tests/test_tools.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | none in v0.32 (amended AC text only) | | |
| green (last) | `make -C ../.. test-spec SPEC=CI-DEDUP` | 0 | 2026-12-23T11:21:44Z |

Verify: `make -C ../.. check` passed (exit 0) at 2026-12-24T00:45:07Z.

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-ci-dedup.md](changes/2026-12-24-ci-dedup.md)
