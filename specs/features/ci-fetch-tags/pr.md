feat(CI-FETCH-TAGS): CI fetches only the previous release tag for the upgrade tests

## What changed

The `check` and `os-tests` CI jobs clone one commit and fetch only the previous release tag, instead of the full history, for the upgrade tests. A script finds and fetches that tag, retries with a 5 s pause and fails closed when it cannot find it. The upgrade tests pick the tag without git history, by the same rule as the script. AC01 was later amended by CI-SPEED-AC01: the `os-tests` fetch step runs only when `github.event_name != 'pull_request'`.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| CI-FETCH-TAGS-AC01 | The two jobs clone one commit and fetch one tag | plugin/cli/tests/test_fetch_release_tag.py |
| CI-FETCH-TAGS-AC02 | The script fetches the previous release tag | plugin/cli/tests/test_fetch_release_tag.py |
| CI-FETCH-TAGS-AC03 | The script fails closed | plugin/cli/tests/test_fetch_release_tag.py |
| CI-FETCH-TAGS-AC04 | The upgrade tests choose the tag without history | plugin/cli/tests/test_upgrade_release.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=CI-FETCH-TAGS` | 2 | 2026-12-23T07:05:32Z |
| green | `make -C ../.. test-spec SPEC=CI-FETCH-TAGS` | 0 | 2026-12-23T11:21:59Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-ci-fetch-tags.md](changes/2026-12-24-ci-fetch-tags.md)
