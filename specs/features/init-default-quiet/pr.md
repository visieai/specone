feat(INIT-DEFAULT-QUIET): Re-running init does not warn about its own default settings

## What changed

Running `specone init` again on a project whose config still holds the
`[reviewers] code` value init wrote itself (`"self"`) no longer gives an
`unread_setting` warning, in text or in `--json`. A changed value (another
string, other letter case, or not a string) is still warned about, and so are
`autonomy`, `[dependencies]` and `[agents] max_failed_attempts`, exactly as
before. The default comes from one constant that also writes the config, so
the two cannot drift. The config file is never changed; `docs/cli-json.md`
says the warning skips init's own default; the mass eval runner no longer
expects an `unread_setting` warning on a re-run init.

This amends INIT-UNREAD-SETTINGS-AC02 with the owner's approval; its existing
tests were updated to the narrowed behaviour.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| INIT-DEFAULT-QUIET-AC01 | init's own value is not warned about | `plugin/cli/tests/test_init.py`, `evals/mass/tests/test_runner.py` |
| INIT-DEFAULT-QUIET-AC02 | Changed values and the other keys are still warned about | `plugin/cli/tests/test_init.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-09T16:09:38Z |
| green | `make -C ../.. test` | 0 | 2026-12-09T16:26:41Z |
| green (after review fix) | `make -C ../.. test` | 0 | 2026-12-09T16:36:04Z |
| verify | `make -C ../.. check` | 0 | 2026-12-09T16:54:30Z |

## Review

- By severity: 0 blocker, 1 major, 0 minor, 0 nit.
- By lens: spec-compliance 1, security 0.
- Open 0, fixed 1 (F1, duplicated test helpers), waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-09-init-default-quiet.md](changes/2026-12-09-init-default-quiet.md)
