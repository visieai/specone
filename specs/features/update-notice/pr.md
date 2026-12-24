feat(UPDATE-NOTICE): help no longer shows the update notice

## What changed

- Amended only in v0.32 (first done in v0.31, change note `changes/2026-12-22-update-notice.md`); this note covers the v0.32 change.
- AC03 (WAIVE-ONE-AC06): `specone help` lists commands only, so it no longer shows the update notice; `next` still shows it as one line and the next step is unchanged.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| UPDATE-NOTICE-AC01 | Check GitHub at most once a day | plugin/cli/tests/test_update_notice.py |
| UPDATE-NOTICE-AC02 | The user or CI can turn it off | plugin/cli/tests/__init__.py, plugin/cli/tests/test_update_notice.py |
| UPDATE-NOTICE-AC03 | One notice line; the next step is unchanged | plugin/cli/tests/test_update_notice.py, plugin/cli/tests/test_update_notice_skills.py |
| UPDATE-NOTICE-AC04 | The update command fits the install | plugin/cli/tests/test_update_notice.py |

## Red and green

| Phase | Command | Exit | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-22T08:59:55Z |
| green | `make -C ../.. test-spec SPEC=UPDATE-NOTICE` | 0 | 2026-12-23T17:07:14Z |

The red run is from the original v0.31 build; v0.32 rebuilt after the amend with a green run only.

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-update-notice.md](changes/2026-12-24-update-notice.md)
