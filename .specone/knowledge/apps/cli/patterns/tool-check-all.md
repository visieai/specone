# Patterns: TOOL-CHECK-ALL

## How we check a supported AI tool's skill folders

- Use: `scripts/tool_check.py:240` (a supported tool with no DOCUMENTED entry exits 1 and is named; CI runs `make tool-check PY=python` in the Linux `mass` job, `.github/workflows/ci.yml:100`, with no `continue-on-error`)
- Helper: `DOCUMENTED` in `scripts/tool_check.py` (per tool: the project skills folders its docs name, plus the docs URL; kept apart from `specone/tools.py` on purpose, so a wrong folder there is caught). Adding a tool to `TOOL_NAMES` in `plugin/cli/src/specone/tools.py` needs a `DOCUMENTED` entry in the same change. The check works on files only and never makes a tool verified (D0054 item 3).
- Paths: `plugin/cli/src/specone/tools.py`, `scripts/tool_check.py`

<!-- source: scripts/tool_check.py:48, updated: 2026-12-09 -->
