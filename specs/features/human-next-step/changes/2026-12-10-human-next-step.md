# Change note: A human step is shown as one copy-ready command (HUMAN-NEXT-STEP)

- Type: feature
- Date: 2026-12-10
- Spec: `specs/features/human-next-step/spec.md`
- Commit range: <!-- base..head -->

## What changed

`specone next` now prints one `you run: <command>` line for a step only the human can do (approve, re-approve, developer review), and no `run:` line. The user-facing skills tell the agent to show that exact command (with `!` in Claude Code) and to end every reply with one `Next:` line.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| HUMAN-NEXT-STEP-AC01 | new | plugin/cli/tests/test_human_next_step.py |
| HUMAN-NEXT-STEP-AC02 | new | plugin/cli/tests/test_human_next_step.py |
| HUMAN-NEXT-STEP-AC03 | new | plugin/cli/tests/test_human_next_step.py |

## Decisions made during the work

None. No waivers, no forced moves.

## Follow-ups

- None.
