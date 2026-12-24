# Change note: Live test of specone in Antigravity CLI (TOOL-LIVE-AGY)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/tool-live-agy/spec.md`
- Commit range: 3eca7329..HEAD
- Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 1, fixed 0, waived 0.

## What changed

`make tool-live` runs the live scenario in Antigravity CLI (`agy`) as a fourth tool row, after Gemini CLI, OpenCode and Codex. A missing or signed-out `agy` is reported as skipped with the install command; nothing is installed or signed in. The run is scored and published in `docs/install.md` like the other tools. Default model: `gemini-3.1-flash-lite`.
- 2026-12-24: amended for TOOL-LIVE-MORE: Copilot CLI runs as a fifth tool, after Antigravity (AC text only; code and tests in TOOL-LIVE-MORE).

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| TOOL-LIVE-AGY-AC01 | new | plugin/cli/tests/test_tool_live_agy.py |
| TOOL-LIVE-AGY-AC02 | new | plugin/cli/tests/test_tool_live_agy.py |
| TOOL-LIVE-AGY-AC03 | new | plugin/cli/tests/test_tool_live_agy.py |

## Decisions made during the work

- Owner decision 2026-12-23: build it in v0.32; default model `gemini-3.1-flash-lite`.
- Review finding F1 (minor, open): the `agy` flags, model slug, stream-json event shape and sign-in error pattern come from the docs only; `agy` is not installed here.
- Waivers: none. Forced moves: none.

## Follow-ups

- F1: the owner's first live `make tool-live` run with `agy` signed in confirms the `agy` facts.
