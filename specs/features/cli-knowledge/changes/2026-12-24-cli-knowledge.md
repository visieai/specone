# Change note: Knowledge: real sources, the knowledge step and patterns (CLI-KNOWLEDGE)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/cli-knowledge/spec.md`
- Commit range: 3eca7329..HEAD (on v032)
- Review: 2 findings; by severity: blocker 0, major 1, minor 1, nit 0; by lens: security 1, spec-compliance 1; open 0, fixed 1, waived 1. Waived: false-positive 0, accepted-risk 1, wont-fix 0.

## What changed

v0.32 changed only CLI-KNOWLEDGE-AC02's text, amended by STATE-SIZE (which built and proved it): text and title limits, run trimming and a size refusal for the knowledge record. No code changed for this spec.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| CLI-KNOWLEDGE-AC01 | unchanged | plugin/cli/tests/test_knowledge.py |
| CLI-KNOWLEDGE-AC02 | changed | plugin/cli/tests/test_knowledge.py |
| CLI-KNOWLEDGE-AC03 | unchanged | plugin/cli/tests/test_knowledge.py, plugin/cli/tests/test_workflow.py |
| CLI-KNOWLEDGE-AC04 | unchanged | plugin/cli/tests/test_init.py, plugin/cli/tests/test_knowledge.py, plugin/cli/tests/test_skill_review.py |
| CLI-KNOWLEDGE-AC05 | unchanged | plugin/cli/tests/test_knowledge.py |

## Decisions made during the work

- Amended through `specone amend` after the owner approved STATE-SIZE (D0034).
- F2 (minor, `record-text-output-unmasked`) waived by the owner as accepted-risk: "accepted in review".
- No forced moves.

## Follow-ups

- None.
