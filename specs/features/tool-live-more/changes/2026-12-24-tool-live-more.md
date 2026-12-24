# Change note: Live check runs in Copilot CLI and keeps each run's output (TOOL-LIVE-MORE)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/tool-live-more/spec.md`
- Commit range: 3eca732..HEAD (on v032-fixes)
- Review: 2 findings; by severity: blocker 0, major 0, minor 2, nit 0; by lens: spec-compliance 2; open 2, fixed 0, waived 0.

## What changed

- `make tool-live` runs the live scenario in GitHub Copilot CLI as a fifth tool, after Antigravity: `copilot -p "<prompt>" --allow-all-tools --output-format json`, Copilot's own default model (`Model` column `default`), or `--model copilot=<model>`.
- A missing `copilot` is skipped with `npm install -g @github/copilot`; a signed-out one is skipped after its run (sign-in error, untouched project). The version comes from `copilot version`.
- Copilot's tool calls are read from its JSON Lines: an object whose `type` contains `tool` and not `result`, `complete` or `output`.
- Every started run's raw output (stdout then stderr) is saved to `build/tool-live/<tool>.log`, replacing the last one; the paths are printed under the table and given as `log` in `--json`. Tools that never started write no log.
- `docs/install.md` Live checks has a `copilot` row to fill.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| TOOL-LIVE-MORE-AC01 | new | plugin/cli/tests/test_tool_live_more.py, plugin/cli/tests/test_tool_live_agy.py |
| TOOL-LIVE-MORE-AC02 | new | plugin/cli/tests/test_tool_live_more.py, plugin/cli/tests/test_tool_live.py |

## Decisions made during the work

- Copilot flags checked against `copilot --help` of GitHub Copilot CLI 1.0.127: unchanged.
- The tool-call rule for Copilot is still to be checked against `build/tool-live/copilot.log` after the first real run (spec Constraints).
- No waivers and no forced moves.

## Follow-ups

- F1 (minor): the `make tool-live` help text (Makefile:137) and CONTRIBUTING.md:248 still say four tools.
- F2 (minor): TOOL-LIVE AC01/AC02/AC04 and TOOL-LIVE-AGY-AC01 still need `specone amend` and the owner's approval for the fifth tool and the logs.
