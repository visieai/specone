# Design: The tool check covers every supported AI tool and runs in CI (TOOL-CHECK-ALL)

## Host plan

None.

## Approach

`scripts/tool_check.py` keeps its own `DOCUMENTED` folder table, separate from `tools.py` so a wrong folder there is still caught. It adds windsurf, cline, opencode and zed, each citing its docs URL. With no `--tools`, the default is `specone.tools.TOOL_NAMES`, read by a lazy `supported_tools()` that puts `CLI_SRC` on `sys.path`. A supported tool with no `DOCUMENTED` entry exits 1 and names the tool. An unknown name still exits 2. CI: the Linux `mass` job runs `make tool-check PY=python` after `make mass`, with no `continue-on-error`.

Rejected:
- Reading folders from `tools.py`: a wrong folder there would go unnoticed (spec constraint).
- A hard-coded tool list in the script: it drifts from the CLI.
- A new CI job: one more setup for a step that takes a few seconds; `mass` already has Python 3.11 set up.

Risk: the check is file-level only and never makes a tool verified (D0054 item 3).

## Files to change

| File | Change | ACs |
|---|---|---|
| scripts/tool_check.py | 4 DOCUMENTED entries; default tools = TOOL_NAMES; exit 1 for an undocumented supported tool | TOOL-CHECK-ALL-AC01 |
| .github/workflows/ci.yml | `mass` job step `make tool-check PY=python` | TOOL-CHECK-ALL-AC02 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib (argparse, tempfile, subprocess) | >=3.11 | stack.md |
| actions/setup-python (existing pin, not changed) | v7.1.0 | code in .github/workflows/ci.yml:94 |
| specone.tools.TOOL_NAMES | repo code | code in plugin/cli/src/specone/tools.py:145 |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for TOOL-CHECK-ALL-AC01 (ToolCheckAllTest in plugin/cli/tests/test_tool_check.py) and TOOL-CHECK-ALL-AC02 (plugin/cli/tests/test_ci_tool_check.py) (covers: TOOL-CHECK-ALL-AC01, TOOL-CHECK-ALL-AC02)
- [x] 1.2 Add the 4 DOCUMENTED entries, default to supported_tools(), exit 1 naming an undocumented tool (covers: TOOL-CHECK-ALL-AC01; reuse: DOCUMENTED (scripts/tool_check.py:46), TOOL_NAMES (plugin/cli/src/specone/tools.py:145), CLI_SRC (scripts/tool_check.py:39))
- [x] 1.3 Add the tool-check step to the `mass` job (covers: TOOL-CHECK-ALL-AC02; reuse: the `make mass PY=python` step (.github/workflows/ci.yml:98) and the tool-check target (Makefile:72))
