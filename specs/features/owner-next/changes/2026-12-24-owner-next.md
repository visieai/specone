# Change note: Owner steps name the next step of the spec they acted on (OWNER-NEXT)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/owner-next/spec.md`
- Commit range: 3eca7329..6844407c
- Review: no findings.

## What changed

After an owner step such as `/specone:approve A`, the `Next:` line names the next step of spec A, not another waiting spec, and uses one command form (the plugin form in Claude Code). AC01 was amended by WAIVE-ONE (accept removed; waive takes a reason type and several findings).

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| OWNER-NEXT-AC01 | new | `plugin/cli/tests/test_owner_next.py` |
| OWNER-NEXT-AC02 | new | `plugin/cli/tests/test_owner_next.py` |

## Decisions made during the work

- Waivers: none.

## Follow-ups

- None.
