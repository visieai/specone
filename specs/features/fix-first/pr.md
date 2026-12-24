feat(FIX-FIRST): A full review closes a finding that was fixed before it was recorded

## What changed

A finding recorded after the commit that already fixed it can now close at a later full review: the reviewer of that lens reports it as fixed with evidence, the review's commit is newer than the one where the finding was last reported, and both lenses review that commit on a clean tree. A claim that cannot close keeps the finding open and says why (`claim dropped`); findings with no claim keep today's rule.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| FIX-FIRST-AC01 | A fixed claim closes after a full two-lens review | plugin/cli/tests/test_fix_first.py |
| FIX-FIRST-AC02 | A claim that cannot close keeps the finding open | plugin/cli/tests/test_fix_first.py |
| FIX-FIRST-AC03 | Unclaimed findings keep today's rule | plugin/cli/tests/test_fix_first.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `make -C ../.. test-spec SPEC=FIX-FIRST` | 2 | 2026-12-23T10:05:59Z |
| green (last) | `make -C ../.. test-spec SPEC=FIX-FIRST` | 0 | 2026-12-23T11:36:11Z |

## Review

Review: 2 findings; by severity: blocker 0, major 0, minor 2, nit 0; by lens: spec-compliance 1, task 1; open 0, fixed 2, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-fix-first.md](changes/2026-12-24-fix-first.md)
