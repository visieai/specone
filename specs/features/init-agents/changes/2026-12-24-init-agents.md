# Change note: Init sets up every agent it finds in the project (INIT-AGENTS)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/init-agents/spec.md`
- Commit range: ca607a9f..HEAD (on v032)
- Review: 1 finding; by severity: blocker 0, major 1, minor 0, nit 0; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## What changed

A plain `specone init` now finds the agents a project already uses from their project folders (`.codex/`, `.cursor/`, `.gemini/`, `.github/copilot-instructions.md`, `.windsurf/`, `.clinerules` or `.cline/`, `opencode.json` or `.opencode/`), sets up their skills as if `--tools` named them, records them, and prints `detected: ...`. `--tools` or a recorded tool list turns detection off. An existing `AGENTS.md` without the specone section gets it appended between `<!-- specone -->` comment lines; the team's bytes stay unchanged, line endings follow the file, and a failed write is cut back to the old length.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| INIT-AGENTS-AC01 | new | plugin/cli/tests/test_init_agents.py |
| INIT-AGENTS-AC02 | new | plugin/cli/tests/test_init_agents.py |
| INIT-AGENTS-AC03 | new | plugin/cli/tests/test_init_agents.py, plugin/cli/tests/test_init.py, plugin/cli/tests/test_init_nudge.py, plugin/cli/tests/test_tools.py |

## Decisions made during the work

- Owner decision 2026-12-24: fix the two init gaps for non-Claude agents in v0.32; CLI-INIT-AC03 and INIT-NUDGE-AC02 amended and re-approved.
- Spec review defaults the owner approved with the ACs: detection only without a recorded tool list; `.zed/` and `.github/instructions/` are not markers; plugin users also get skills for a detected agent.
- Review F1 (major): a failed write could empty `AGENTS.md`; fixed by appending only the new bytes and cutting back on failure.
- No waivers and no forced moves.

## Follow-ups

- None.
