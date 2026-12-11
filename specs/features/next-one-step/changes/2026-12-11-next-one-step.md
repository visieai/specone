# Change note: the next step is always one clear step (NEXT-ONE-STEP)

- Type: feature
- Date: 2026-12-11
- Spec: `specs/features/next-one-step/spec.md`
- Commit range: d50ca59..HEAD

## What changed

`specone next`, with no spec in progress and an unconfirmed `stack.md`, now
returns that one step (`action` `init`, the init skill as `command`, `specone
stack detect [--app <app>] --write --confirmed` as `cli_command`) instead of
the "write a spec" step with a long hint. Once confirmed, the step is `spec`.

The skills now show the `command` (the skill) for agent steps and the raw
`cli_command` only for human-only steps, write a shown command whole on one
line in a code span (with `! ` in Claude Code), and end with exactly one
`Next:` line. HUMAN-NEXT-STEP's existing section was edited, not duplicated.
Portable skill copies were regenerated with `make skills`; `docs/cli-json.md`
describes the new step.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| NEXT-ONE-STEP-AC01 | new | `plugin/cli/tests/test_next_one_step.py`, `plugin/cli/tests/test_context.py` |
| NEXT-ONE-STEP-AC02 | new | `plugin/cli/tests/test_next_one_step.py`, `plugin/cli/tests/test_human_next_step.py` |
| NEXT-ONE-STEP-AC03 | new | `plugin/cli/tests/test_next_one_step.py` |

## Decisions made during the work

- Two existing tests were updated for the new behavior (`test_skill_help.py`
  confirms the stack first; `test_context.py` expects the init step).
- No findings, no waivers, no forced moves.
