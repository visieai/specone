feat(INIT-NUDGE): specone init adds a rule that points feature work to specone

## What changed

AC text amended in v0.32 only; the behavior was built and proven by FINISH-TOUCHES. INIT-NUDGE-AC02: the plugin copy `plugin/templates/AGENTS.md` is removed (D0060), so the CLI copy is the one AGENTS.md template. The earlier change note `changes/2026-12-15-init-nudge.md` covers v0.25.
- 2026-12-24: amended by INIT-AGENTS-AC03: an existing `AGENTS.md` without the specone section gets it appended between comment lines (code and tests in INIT-AGENTS; this spec's tests updated).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| INIT-NUDGE-AC01 | CLAUDE.md gets the rule | plugin/cli/tests/test_init.py, plugin/cli/tests/test_init_nudge.py |
| INIT-NUDGE-AC02 | AGENTS.md says small edits need no spec | plugin/cli/tests/test_init_nudge.py |
| INIT-NUDGE-AC03 | The rule can be turned off | plugin/cli/tests/test_init_nudge.py |
| INIT-NUDGE-AC04 | An unsafe CLAUDE.md is left as it is | plugin/cli/tests/test_init_nudge.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| green | `make -C ../.. test` (in `plugin/cli`) | 0 | 2026-12-23T17:07:49Z |
| verify | `make -C ../.. check` (in `plugin/cli`) | 0 | 2026-12-24T00:45:07Z |
| verify | `make -C ../.. test` (in `plugin/cli`) | 0 | 2026-12-24T00:51:22Z |

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 1, fixed 0, waived 0.

F1 (minor) is open: the `code` list no longer names the removed template.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-init-nudge.md](changes/2026-12-24-init-nudge.md)
