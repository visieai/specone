feat(INIT-AGENTS): Init sets up every agent it finds in the project

## What changed

A plain `specone init` now finds the agents a project already uses from their project folders (`.codex/`, `.cursor/`, `.gemini/`, `.github/copilot-instructions.md`, `.windsurf/`, `.clinerules` or `.cline/`, `opencode.json` or `.opencode/`), sets up their skills as if `--tools` named them, records them, and prints `detected: ...`. `--tools` or a recorded tool list turns detection off. An existing `AGENTS.md` without the specone section gets it appended between `<!-- specone -->` comment lines; the team's bytes stay unchanged, line endings follow the file, and a failed write is cut back to the old length.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| INIT-AGENTS-AC01 | A plain init sets up the agents it finds | plugin/cli/tests/test_init_agents.py |
| INIT-AGENTS-AC02 | An explicit or recorded tool list turns detection off | plugin/cli/tests/test_init_agents.py |
| INIT-AGENTS-AC03 | An existing AGENTS.md gets the specone section | plugin/cli/tests/test_init_agents.py, plugin/cli/tests/test_init.py, plugin/cli/tests/test_init_nudge.py, plugin/cli/tests/test_tools.py |

## Red and green

| Phase | Command | Exit | Note |
|---|---|---|---|
| red | make -C ../.. test-spec SPEC=INIT-AGENTS | 2 | new tests failed on assertions |
| green | make -C ../.. test-spec SPEC=INIT-AGENTS | 0 | |
| red | make -C ../.. test-spec SPEC=INIT-AGENTS | 2 | review F1 test |
| green | make -C ../.. test-spec SPEC=INIT-AGENTS | 0 | after the F1 fix |

## Review

1 finding: major 1 (spec-compliance); fixed 1, open 0, waived 0.

## Waivers

Waivers: none.

## Change note

[changes/2026-12-24-init-agents.md](changes/2026-12-24-init-agents.md)
