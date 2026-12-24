feat(CLI-KNOWLEDGE): Knowledge: real sources, the knowledge step and patterns

## What changed

v0.32 changed only CLI-KNOWLEDGE-AC02's text, amended by STATE-SIZE (which built and proved it): text and title limits, run trimming and a size refusal for the knowledge record. No code changed for this spec.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| CLI-KNOWLEDGE-AC01 | Knowledge sources exist | plugin/cli/tests/test_knowledge.py |
| CLI-KNOWLEDGE-AC02 | Record the knowledge step | plugin/cli/tests/test_knowledge.py |
| CLI-KNOWLEDGE-AC03 | Done needs the knowledge step | plugin/cli/tests/test_knowledge.py, plugin/cli/tests/test_workflow.py |
| CLI-KNOWLEDGE-AC04 | Patterns in the context | plugin/cli/tests/test_init.py, plugin/cli/tests/test_knowledge.py, plugin/cli/tests/test_skill_review.py |
| CLI-KNOWLEDGE-AC05 | The plan cites real code | plugin/cli/tests/test_knowledge.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (last, earlier build) | `make -C ../.. test` | 2 | 2026-12-18T11:10:28Z |
| green (last) | `make -C ../.. test` | 0 | 2026-12-23T09:53:25Z |

No new red run in v0.32: only AC text was amended; STATE-SIZE built and proved the behavior.

## Review

Review: 2 findings; by severity: blocker 0, major 1, minor 1, nit 0; by lens: security 1, spec-compliance 1; open 0, fixed 1, waived 1. Waived: false-positive 0, accepted-risk 1, wont-fix 0.

## Waivers

- F2 `record-text-output-unmasked`: accepted-risk, "accepted in review", waived by the owner (2026-12-20T11:12:36Z).

## Change note

[changes/2026-12-24-cli-knowledge.md](changes/2026-12-24-cli-knowledge.md)
