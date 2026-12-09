---
id: TOOL-CHECK-ALL
title: The tool check covers every supported AI tool and runs in CI
status: active
owner: akmamun
app: cli
code: [scripts/tool_check.py, .github/workflows/ci.yml]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: []
last_reviewed: 2026-12-09
---

# The tool check covers every supported AI tool and runs in CI

## Purpose

`scripts/tool_check.py` (`make tool-check`) sets up a temporary project for an
AI tool with `specone init --tools <tool>`, adds a hand-written spec and runs
`specone validate`. It covers six tools, but `specone init --tools` supports
ten, and the docs list Windsurf, Cline, OpenCode and Zed as compatible
without any check. CI never runs it. This change checks every supported tool
and runs the check on every pull request.

## Acceptance criteria

### TOOL-CHECK-ALL-AC01: Every supported tool is checked

- **Given** the tools the CLI supports (`specone.tools.TOOL_NAMES`)
- **When** `make tool-check` runs with no `--tools`
- **Then** it checks every one of them against `scripts/tool_check.py`'s own
  table of documented folders (skills placed, spec validated) and exits 0; a
  supported tool with no entry in that table makes it exit 1 with a message
  naming the tool

### TOOL-CHECK-ALL-AC02: CI runs the tool check

- **Given** `.github/workflows/ci.yml`
- **When** it is read
- **Then** the Linux `mass` job runs `make tool-check PY=python` as a step
  without `continue-on-error`

## Constraints and non-goals

- The documented-folders table stays separate from `tools.py`, so a wrong
  folder in `tools.py` is still caught; each entry cites the tool's docs URL.
- The check is file-level: it never turns a "compatible" tool into a
  verified one (D0054 item 3).
- Marking the job required in branch protection is an owner step.
- No new dependency.

## History

- 2026-12-09: Created (owner: "also other fixes do"; follow-ups from the 2026-12-09 audits).
- 2026-12-09: Spec review applied: CLI tool list checked against the independent folder table, exit 1 naming a missing tool, the CI step named.
- 2026-12-09: Done (full lane); change note changes/2026-12-09-tool-check-all.md.
