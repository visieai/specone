feat(TOOL-LIVE-MORE): Live check runs in Copilot CLI and keeps each run's output

## What changed

- `make tool-live` runs the live scenario in GitHub Copilot CLI as a fifth tool (`copilot -p ... --allow-all-tools --output-format json`, default model unless `--model copilot=<model>`); missing or signed-out Copilot is skipped; version from `copilot version`.
- Copilot tool calls are read from its JSON Lines by the spec's `type` rule.
- Each started run's raw output is saved to `build/tool-live/<tool>.log` (replaced each run), printed under the table and given as `log` in `--json`; tools that never started write no log.
- `docs/install.md` Live checks has a `copilot` row to fill.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| TOOL-LIVE-MORE-AC01 | Copilot CLI is a fifth tool row | plugin/cli/tests/test_tool_live_more.py, plugin/cli/tests/test_tool_live_agy.py |
| TOOL-LIVE-MORE-AC02 | Each started run's output is kept in a log | plugin/cli/tests/test_tool_live_more.py, plugin/cli/tests/test_tool_live.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=TOOL-LIVE-MORE` | 2 | 2026-12-24T12:09:29Z |
| green | `make -C ../.. test-spec SPEC=TOOL-LIVE-MORE` | 0 | 2026-12-24T12:11:26Z |

Verify: `make -C ../.. check` passed (exit 0) at 2026-12-24T12:13:27Z.

## Review

Review: 2 findings; by severity: blocker 0, major 0, minor 2, nit 0; by lens: spec-compliance 2; open 2, fixed 0, waived 0.

- F1 minor `five-tools-docs-drift`: Makefile:137 and CONTRIBUTING.md:248 still say four tools.
- F2 minor `tool-live-amend-pending`: TOOL-LIVE and TOOL-LIVE-AGY ACs need `specone amend` and owner approval.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-tool-live-more.md](changes/2026-12-24-tool-live-more.md)
