# Change note: Re-running init does not warn about its own default settings (INIT-DEFAULT-QUIET)

- Type: feature
- Date: 2026-12-09
- Spec: `specs/features/init-default-quiet/spec.md`
- Commit range: 2775e4e..HEAD

## What changed

Running `specone init` again on a project whose config still holds the
`[reviewers] code` value init wrote itself (`"self"`) no longer gives an
`unread_setting` warning, in text or in `--json`. A changed value (another
string, other letter case, or not a string) is still warned about, and so are
`autonomy`, `[dependencies]` and `[agents] max_failed_attempts`, exactly as
before. The default comes from one constant (`DEFAULT_CODE_REVIEWER` in
`plugin/cli/src/specone/init.py`) that also writes the config, so the two
cannot drift. The config file is never changed. `docs/cli-json.md` says the
warning skips init's own default, and the mass eval runner no longer expects
an `unread_setting` warning on a re-run init.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| INIT-DEFAULT-QUIET-AC01 | new | `plugin/cli/tests/test_init.py`, `evals/mass/tests/test_runner.py` |
| INIT-DEFAULT-QUIET-AC02 | new | `plugin/cli/tests/test_init.py` |
| INIT-UNREAD-SETTINGS-AC02 | changed (narrowed by this spec) | `plugin/cli/tests/test_init.py` |

## Decisions made during the work

- This spec amends INIT-UNREAD-SETTINGS-AC02 with the owner's approval
  (D0034): init now warns about `[reviewers] code` only when it differs from
  init's own value. The existing INIT-UNREAD-SETTINGS-AC02 tests on the old
  config were updated to the narrowed behaviour (3 warnings instead of 4, none
  for `[reviewers] code = "self"`), and the mass runner test now expects no
  extra warning on a re-run init. This was expected.
- The spec moved from the quick lane to the full lane during implement: the
  change touches 5 files (quick.max_files is 3). A plan (`design.md`) was
  written and the red run was recorded again.
- Review finding F1 (major, duplicated test helpers) was fixed by sharing
  them in a mixin; no waivers, no forced moves.

## Follow-ups

- `evals/mass/tests/test_runner.py` is not in the spec's approved `tests:`
  list (map --fill left it out); it can be added only with a new approval.
