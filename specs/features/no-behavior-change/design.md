# Design: A fix with no behavior change waives only the red/green guard (NO-BEHAVIOR-CHANGE)

## Host plan

None.

## Approach

`state set` gets `--no-behavior-change`. `run` checks it first (AC04): a
non-empty `--note`, no `--force`, and only the move from `implementing` to
`reviewing` or `verifying`; anything else is a usage error. Then it asks
`workflow.green_since_implementing` (lazy import: workflow imports state)
whether the last green run since the spec last entered `implementing`
passed, using the configured test command when one is set; if not, the
move is refused with the non-forceable `green_missing` (AC03).
`apply_move` gets `waive` (a set of refusal codes dropped after the guards
run) and `no_behavior_change` (written to the history entry and returned
in `MoveResult`) (AC01, AC02). `move_result` adds `no_behavior_change` to
the JSON and leaves out the "add --force" hint under the flag (AC02). The
implement, review and verify skills use the flag in their no-behavior fix
step and drop every `--force` instruction; `make skills` refreshes the
portable copies (AC05).

Rejected: a forceable refusal subset passed through `--force` (agents would
still learn `--force`); skipping the green check (the flag would then stand
in for having no test run at all).

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/state.py | flag, checks, `waive`, history field, output | NO-BEHAVIOR-CHANGE-AC01, NO-BEHAVIOR-CHANGE-AC02, NO-BEHAVIOR-CHANGE-AC03, NO-BEHAVIOR-CHANGE-AC04 |
| plugin/cli/src/specone/workflow.py | `green_since_implementing` | NO-BEHAVIOR-CHANGE-AC03 |
| plugin/skills/implement/SKILL.md, plugin/skills/review/SKILL.md, plugin/skills/verify/SKILL.md (+ portable copies) | fix step uses the flag | NO-BEHAVIOR-CHANGE-AC05 |
| docs/schemas/state-1.schema.json, docs/schemas/move-1.schema.json, docs/cli-json.md | new field | NO-BEHAVIOR-CHANGE-AC01 |
| plugin/cli/tests/test_no_behavior_change.py | tests | all |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib (`argparse`) | 3.11+ | plugin/cli/pyproject.toml |

## New dependencies

None.

## Tasks

### Phase 1: flag and skills
- [x] 1.1 Write failing tests for every AC: only red/green waived and recorded, other refusals kept without a --force hint, green_missing, usage errors, skills use the flag and never --force (covers: NO-BEHAVIOR-CHANGE-AC01, NO-BEHAVIOR-CHANGE-AC02, NO-BEHAVIOR-CHANGE-AC03, NO-BEHAVIOR-CHANGE-AC04, NO-BEHAVIOR-CHANGE-AC05)
- [x] 1.2 Implement the flag in state.py and `green_since_implementing` in workflow.py; schemas and cli-json (covers: NO-BEHAVIOR-CHANGE-AC01, NO-BEHAVIOR-CHANGE-AC02, NO-BEHAVIOR-CHANGE-AC03, NO-BEHAVIOR-CHANGE-AC04; reuse: `apply_move` (plugin/cli/src/specone/state.py:625), `_red_green_guard` (plugin/cli/src/specone/workflow.py:783))
- [x] 1.3 Change the fix steps of the implement, review and verify skills; run `make skills` (covers: NO-BEHAVIOR-CHANGE-AC05; reuse: the Fix mode section (plugin/skills/implement/SKILL.md:175))
