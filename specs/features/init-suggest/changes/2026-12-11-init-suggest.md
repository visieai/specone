# Change note: specone init turns on Claude Code prompt suggestions (INIT-SUGGEST)

- Type: feature
- Date: 2026-12-11
- Spec: `specs/features/init-suggest/spec.md`
- Commit range: <!-- base..head -->

## What changed

`specone init` now sets `"promptSuggestionEnabled": true` in `.claude/settings.json` for projects set up for Claude Code, when the key is absent. Other keys are kept, an existing true or false value is never changed, and a file that is not a JSON object or is a symlink is left alone with the usual warning. The README and install guide say how to turn it off (`/config`).

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| INIT-SUGGEST-AC01 | new | plugin/cli/tests/test_init.py |
| INIT-SUGGEST-AC02 | new | plugin/cli/tests/test_init.py |

## Decisions made during the work

None.

## Follow-ups

-
