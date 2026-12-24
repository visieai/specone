# Change note: One local release check runs the CI checks that can run before the release push (RELEASE-CHECK)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/release-check/spec.md`
- Commit range: 3eca73295cf4..HEAD (full lane)
- Review: no findings.

## What changed

`make release-check` runs, in one command, `make check`, `make mass`, `make tool-check`, the portable-skill stale check (`dist.py skills --check`) and the skill-release stale check (`dist.py releases --check`), plus a changelog part and `release-eval` (RELEASE-EVAL). A failed part never hides another part's result; the summary lists every part. The changelog part fails when a spec added since the previous tag and past implementing is not named in CHANGELOG `[Unreleased]` (or the current version's section). A dirty tree is named. The release rules tell the maintainer to run it before the release push and record its result.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| RELEASE-CHECK-AC01: One target runs every release check | new | plugin/cli/tests/test_release_check.py |
| RELEASE-CHECK-AC02: A failed part never hides another result | new | plugin/cli/tests/test_release_check.py |
| RELEASE-CHECK-AC03: A dirty tree is named | new | plugin/cli/tests/test_release_check.py |
| RELEASE-CHECK-AC04: The release rules name the check | new | plugin/cli/tests/test_release_check.py |

## Decisions made during the work

- Spec review applied: output order, Ctrl-C, log folder, dirty-tree timing, CI jobs not covered, owner answers.
- AC01 and AC02 amended by RELEASE-EVAL-AC05 (a `release-eval` part, AC text unchanged) and by the audit of 2026-12-23 (owner decision: the changelog part); re-approved.
- Redundant tests trimmed (commit 61274823).
- No waivers, no forced moves, no new dependency.

## Follow-ups

- None.
