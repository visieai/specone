---
id: DOCS-MATCH-CLI
title: The docs name every flag and refusal code the CLI has
status: active
owner: akmamun
app: cli
code: [plugin/cli/tests/test_cli_core.py, docs/cli-json.md]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [CLI-CORE]
last_reviewed: 2026-12-11
---

# The docs name every flag and refusal code the CLI has

## Purpose

CLI-CORE-AC03 already fails CI when a command has no row in
`docs/cli-json.md`. Flags and refusal codes are not checked, and docs drifted
in three releases running (`tests_left_out`, `approval import`, refusal codes).
This change extends that check.

## Acceptance criteria

### DOCS-MATCH-CLI-AC01: Every long flag is documented

- **Given** the argument parser of every command
- **When** the test suite runs
- **Then** each long option of each command (for example `--pr`,
  `--no-behavior-change`) appears in `docs/cli-json.md`, else the test fails
  naming the command and the flag

### DOCS-MATCH-CLI-AC02: Every refusal code is documented

- **Given** the refusal and error codes the CLI source defines
- **When** the test suite runs
- **Then** each code appears in `docs/cli-json.md`, else the test fails naming
  it; the codes are read from the source, not from a hand-kept list

## Constraints and non-goals

- Global flags (`--json`, `--root`, `--help`) are documented once.
- Missing entries found while building are added to `docs/cli-json.md`.
- No new dependency.

## History

- 2026-12-10: Created (owner: "do all"; lean plan item).
- 2026-12-11: Done (quick lane); change note changes/2026-12-11-docs-match-cli.md.
