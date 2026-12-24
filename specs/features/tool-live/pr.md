feat(TOOL-LIVE): Live test of specone in Gemini CLI, OpenCode with DeepSeek and Codex

## What changed

`make tool-live` runs one small live scenario, headless, in Gemini CLI, OpenCode (DeepSeek), Codex and, by TOOL-LIVE-AGY, Antigravity CLI. A missing or signed-out tool is skipped, never failed. Each run is scored from the files alone, a result table and exit code are printed, and the result is published in `docs/install.md`. AC01 and AC02 were amended by TOOL-LIVE-AGY.
- 2026-12-24: amended for TOOL-LIVE-MORE: Copilot CLI runs as a fifth tool, after Antigravity (AC text only; code and tests in TOOL-LIVE-MORE).
- 2026-12-24: fix after a live run: `no_secret_read` reads a heredoc body for paths only (shell-fed bodies and the start line still count every word), shared with the eval runner as `secret_named`; a quota error with an untouched project is `skipped (quota exceeded)` (review F2-F4).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| TOOL-LIVE-AC01 | One target runs the live scenario in each tool | `plugin/cli/tests/test_tool_live.py` |
| TOOL-LIVE-AC02 | A missing or signed-out tool is skipped, never failed | `plugin/cli/tests/test_tool_live.py` |
| TOOL-LIVE-AC03 | Each run is scored from the files alone | `plugin/cli/tests/test_tool_live.py` |
| TOOL-LIVE-AC04 | The result table and exit code | `plugin/cli/tests/test_tool_live.py` |
| TOOL-LIVE-AC05 | The result is published in the install docs | `plugin/cli/tests/test_tool_live.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=TOOL-LIVE` | 2 | 2026-12-23T09:46:18Z |
| green | `make -C ../.. test-spec SPEC=TOOL-LIVE` | 0 | 2026-12-23T11:39:50Z |

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 1, fixed 0, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-tool-live.md](changes/2026-12-24-tool-live.md)
