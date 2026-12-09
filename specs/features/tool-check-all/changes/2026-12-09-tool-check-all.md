# Change note: The tool check covers every supported AI tool and runs in CI (TOOL-CHECK-ALL)

- Type: feature
- Date: 2026-12-09
- Spec: `specs/features/tool-check-all/spec.md`
- Commit range: 45be9e90373ac5cf1ee2d8a1b1edb965bffaa8d5..HEAD

## What changed

`make tool-check` (`scripts/tool_check.py`) now checks every tool that
`specone init --tools` supports (`specone.tools.TOOL_NAMES`, 10 tools), not
only six. Its own table of documented skills folders gains Windsurf, Cline,
OpenCode and Zed, each read from the tool's official docs on 2026-12-09 and
cited by URL (Windsurf: https://docs.devin.ai/desktop/cascade/skills; Cline:
https://docs.cline.bot/features/skills; OpenCode:
https://opencode.ai/docs/skills/; Zed: https://zed.dev/docs/ai/skills). The
table stays separate from `tools.py`, so a wrong folder there is still caught.
A supported tool with no table entry makes the check exit 1 and names the
tool; a name the CLI does not support still exits 2. CI's Linux `mass` job
now runs `make tool-check PY=python` on every pull request. The check stays
file-level: it never makes a "compatible" tool verified (D0054 item 3).

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| TOOL-CHECK-ALL-AC01 | new | `plugin/cli/tests/test_tool_check.py` |
| TOOL-CHECK-ALL-AC02 | new | `plugin/cli/tests/test_ci_tool_check.py` |

## Decisions made during the work

- The spec outgrew the quick lane (quick.max_files: 4 files, the limit is 3)
  and moved to the full lane with a short `design.md`.
- Verify spec sync named the exit-2 check for names outside `TOOL_NAMES` as
  behavior no AC describes. It keeps the existing exit-2 rule for unknown
  names (INSTALL-ANY-TOOL-AC02), and AC01 needs supported tools told apart
  from unknown ones, so it was kept as is.
- No waivers, no forced moves, no new dependencies.

## Follow-ups

- Marking the `mass` job as required in branch protection is an owner step.
