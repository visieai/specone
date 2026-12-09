feat(INIT-UNREAD-SETTINGS): specone init does not write settings nothing reads

## What changed

`specone init` no longer writes `autonomy`, the `[dependencies]` table or
`[agents] max_failed_attempts` into a new `.specone/config.toml`: nothing in
specone reads them yet. `[reviewers] code` is still written (stable
contract). On an existing config that holds any of those keys, or
`[reviewers] code`, init leaves the file unchanged and warns
`unread_setting` once per key, in the text output and in the `--json`
`warnings` list. A config that does not parse fails as before. Docs:
`docs/cli-json.md`, the init-1 schema, `docs/guide.md`,
`docs/PROJECT_BRIEF.md` and `CHANGELOG.md` (Unreleased, Changed). The
fixture matrix (`evals/mass/runner.py`) expects the one `unread_setting`
warning a second `init` now gives.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| INIT-UNREAD-SETTINGS-AC01 | New configs hold only settings that work | `plugin/cli/tests/test_init.py`, `plugin/cli/tests/test_skill_plan.py` |
| INIT-UNREAD-SETTINGS-AC02 | Existing configs are warned, not changed | `plugin/cli/tests/test_init.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-09T11:10:03Z (351 s) |
| green | `make -C ../.. test` | 0 | 2026-12-09T11:24:28Z (438 s) |

## Review

Review: no findings (spec-compliance and security lenses, plus task reviews
of tasks 2.1 and 3.1). Open 0, fixed 0, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-09-init-unread-settings.md](changes/2026-12-09-init-unread-settings.md)
