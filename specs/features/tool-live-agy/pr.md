feat(TOOL-LIVE-AGY): Live test of specone in Antigravity CLI

## What changed

`make tool-live` runs the live scenario in Antigravity CLI (`agy`) as a fourth tool row, after Gemini CLI, OpenCode and Codex. A missing or signed-out `agy` is reported as skipped with the install command; nothing is installed or signed in. The run is scored and published in `docs/install.md` like the other tools. Default model: `gemini-3.1-flash-lite`.
- 2026-12-24: amended for TOOL-LIVE-MORE: Copilot CLI runs as a fifth tool, after Antigravity (AC text only; code and tests in TOOL-LIVE-MORE).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| TOOL-LIVE-AGY-AC01 | Antigravity is a fourth tool row | plugin/cli/tests/test_tool_live_agy.py |
| TOOL-LIVE-AGY-AC02 | A missing or signed-out agy is skipped | plugin/cli/tests/test_tool_live_agy.py |
| TOOL-LIVE-AGY-AC03 | The run is scored and published like the others | plugin/cli/tests/test_tool_live_agy.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=TOOL-LIVE-AGY` | 2 | 2026-12-23T10:04:40Z |
| green | `make -C ../.. test-spec SPEC=TOOL-LIVE-AGY` | 0 | 2026-12-23T10:05:55Z |

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 1, fixed 0, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-tool-live-agy.md](changes/2026-12-24-tool-live-agy.md)
