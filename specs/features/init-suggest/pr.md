feat(INIT-SUGGEST): specone init turns on Claude Code prompt suggestions

## What changed

`specone init` sets `promptSuggestionEnabled: true` in `.claude/settings.json` when the key is absent (Claude Code projects only). Existing choices and unsafe files are left alone. README and install guide explain it and `/config`.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| INIT-SUGGEST-AC01 | init turns prompt suggestions on | plugin/cli/tests/test_init.py |
| INIT-SUGGEST-AC02 | An existing choice is kept | plugin/cli/tests/test_init.py |

## Red and green

See `state.json` runs: red (exit 2), green (exit 0).

## Review

Review: no findings

## Waivers

Waivers: none

## Change note

[changes/2026-12-11-init-suggest.md](changes/2026-12-11-init-suggest.md)
