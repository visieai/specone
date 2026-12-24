# Change note: CI fetches only the previous release tag for the upgrade tests (CI-FETCH-TAGS)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/ci-fetch-tags/spec.md`
- Commit range: 3eca7329..HEAD
- Review: no findings.

## What changed

The `check` and `os-tests` CI jobs clone one commit and fetch only the previous release tag, instead of the full history, for the upgrade tests. A script finds and fetches that tag, retries with a 5 s pause and fails closed when it cannot find it. The upgrade tests pick the tag without git history, by the same rule as the script. AC01 was later amended by CI-SPEED-AC01: the `os-tests` fetch step runs only when `github.event_name != 'pull_request'`.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| CI-FETCH-TAGS-AC01 | new (amended) | plugin/cli/tests/test_fetch_release_tag.py |
| CI-FETCH-TAGS-AC02 | new | plugin/cli/tests/test_fetch_release_tag.py |
| CI-FETCH-TAGS-AC03 | new | plugin/cli/tests/test_fetch_release_tag.py |
| CI-FETCH-TAGS-AC04 | new | plugin/cli/tests/test_upgrade_release.py |

## Decisions made during the work

- Owner decision 2026-12-23: built in v0.32 (proposal S7).
- Review fix F1: a 5 s pause between ls-remote and fetch attempts.
- CI-SPEED-AC01 amended AC01 (owner approval of CI-SPEED).
- Waivers: none. Forced moves: none.

## Follow-ups

- None.
