# Change note: Close the guard gaps from the v0.31 command check (GUARD-GAPS-TWO)

- Type: fix
- Date: 2026-12-24
- Spec: `specs/features/guard-gaps-two/spec.md`
- Commit range: 3eca73295cf4..HEAD (full lane)
- Review: 1 finding; by severity: blocker 0, major 1, minor 0, nit 0; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## What changed

Fixes GUARD-GAPS-TWO-AC01 to GUARD-GAPS-TWO-AC04. The PreToolUse guard reads every module form that runs the CLI (a `specone.<x>` submodule or the package's `__main__.py`, behind any prefix, any `py...` interpreter word before `-m`) as specone, so human-only commands and `--force` are refused there too. Proof-file names (such as `state.json`) match in any letter case. Writes to proof files with `dd`, `truncate`, `ln`, `rsync` or `git mv`, and behind wrappers or upper-case tool names, are refused. `specone guard --json` prints exactly one JSON document, also with bad stdin.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| GUARD-GAPS-TWO-AC01: Every module form that runs the CLI is read as specone | new | plugin/cli/tests/test_guard_audit.py, plugin/cli/tests/test_guard_gaps_two.py |
| GUARD-GAPS-TWO-AC02: Proof-file names match in any letter case | new | plugin/cli/tests/test_guard_gaps_two.py |
| GUARD-GAPS-TWO-AC03: More file-writing tools are refused on proof files | new | plugin/cli/tests/test_guard_gaps_two.py |
| GUARD-GAPS-TWO-AC04: guard --json prints one document | new | plugin/cli/tests/test_guard_gaps_two.py |

## Decisions made during the work

- Spec review: 4 minor findings applied (module and `__main__.py` forms behind any prefix, `__main__.py` in any case, `ln` with one argument and folder `rsync` as a non-goal, `--json` with bad stdin).
- Redundancy pass: a Constraint fixes the `guard.py` boundary with SECRET-LIST.
- Review F1 (major, fixed): `rsync -t` means keep times, not a target folder (commit 86bdb5ab).
- Later fixes: proof-file writes behind wrappers or upper-case tools are refused; `-m specone.<x>` needs a python word; `py`/`pypy` count as python.
- History lines in HUMAN-ONLY and GUARD-GAPS.
- No waivers, no forced moves, no new dependency.

## Follow-ups

- None.
