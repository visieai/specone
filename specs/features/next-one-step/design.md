# Design: The next step is always one clear step (NEXT-ONE-STEP)

## Host plan

None.

## Approach

In `next_for_project` (`context.py`), an unconfirmed `stack.md` with nothing in
progress returns one `init` step (existing action name, so the schema enum is
unchanged): the reason names the app and says to review `stack.md`,
`cli_command` is `stack detect [--app A] --write --confirmed`. Once confirmed
the existing `spec` step applies. The "Tell the human the next step" section
of the six user-facing skills (added by HUMAN-NEXT-STEP) is edited in place:
show `command` for agent steps, `cli_command` only for human-only steps, whole
on one line in a code span with `! `, exactly one `Next:` line. Copies are
regenerated with `make skills`. `docs/cli-json.md` gets the new rule.

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/src/specone/context.py` | unconfirmed-stack step | NEXT-ONE-STEP-AC01 |
| `plugin/skills/{spec,fix,status,help,init,security}/SKILL.md` | edit section | NEXT-ONE-STEP-AC02, NEXT-ONE-STEP-AC03 |
| `plugin/cli/src/specone/templates/skills/specone-{spec,fix,status,help,init,security}/SKILL.md` | regenerated | NEXT-ONE-STEP-AC02, NEXT-ONE-STEP-AC03 |
| `plugin/cli/tests/test_next_one_step.py` | tests | NEXT-ONE-STEP-AC01, NEXT-ONE-STEP-AC02, NEXT-ONE-STEP-AC03 |
| `docs/cli-json.md` | document the step | NEXT-ONE-STEP-AC01 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `unittest` | Python 3.11+ stdlib | existing tests |

## New dependencies

None.

## Tasks

- [x] 1.1 Tests, the `context.py` step, the skill section edit and docs (covers: NEXT-ONE-STEP-AC01, NEXT-ONE-STEP-AC02, NEXT-ONE-STEP-AC03; reuse: `_unconfirmed_stacks` (plugin/cli/src/specone/context.py:826))
