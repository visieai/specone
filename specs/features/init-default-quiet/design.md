# Design: Re-running init does not warn about its own default settings (INIT-DEFAULT-QUIET)

## Host plan

None.

## Approach

Add one module constant in `init.py` for the `[reviewers] code` value init writes ("self"). CONFIG_TAIL is built from it, so the written value and the check cannot drift (AC01). `_unread_settings` skips the `code` key only when `isinstance(value, str) and value == <constant>` (case-sensitive). Everything else warns as before (AC02). The eval runner's re-run gives no extra warning. The cli-json doc states the skip.

- Rejected: an f-string CONFIG_TAIL, because it would collapse the `{{KNOWLEDGE_MODE}}` placeholder (init.py:372). Use concatenation instead.
- Rejected: a general per-key defaults table, because only `code` has a default (spec AC02).
- Rejected: re-reading the template, because it is more code for no AC.

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/init.py | New default constant; CONFIG_TAIL uses it; type- and case-checked skip in `_unread_settings` | INIT-DEFAULT-QUIET-AC01, INIT-DEFAULT-QUIET-AC02 |
| evals/mass/runner.py | `RERUN_WARNINGS = ()`; comment cites INIT-DEFAULT-QUIET-AC01 | INIT-DEFAULT-QUIET-AC01 |
| docs/cli-json.md | `specone.init/1` row: unread_setting "(skipped when it holds init's own default)" | INIT-DEFAULT-QUIET-AC01 |
| plugin/cli/tests/test_init.py | InitDefaultQuietTests, updated UnreadSettingsTests | INIT-DEFAULT-QUIET-AC01, INIT-DEFAULT-QUIET-AC02 |
| evals/mass/tests/test_runner.py | re-run expects no unread_setting | INIT-DEFAULT-QUIET-AC01 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib (`isinstance`, str equality) | python >=3.11 | stack.md |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for AC01 and AC02 (InitDefaultQuietTests, UnreadSettingsTests, test_runner re-run test) (covers: INIT-DEFAULT-QUIET-AC01, INIT-DEFAULT-QUIET-AC02)
- [ ] 1.2 Add the default constant, build CONFIG_TAIL from it, skip only an exact str match in `_unread_settings`, empty RERUN_WARNINGS, update the cli-json.md row (covers: INIT-DEFAULT-QUIET-AC01, INIT-DEFAULT-QUIET-AC02; reuse: _UNREAD_SETTINGS loop (plugin/cli/src/specone/init.py:474), CONFIG_TAIL (plugin/cli/src/specone/init.py:91))
