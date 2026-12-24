# Change note: Init sets up every agent it finds in the project (INIT-AGENTS)

- Type: fix
- Date: 2026-12-24
- Spec: `specs/features/init-agents/spec.md`
- Commit range: 3eca7329..HEAD (on fx3)
- Review: 1 finding; by severity: blocker 0, major 1, minor 0, nit 0; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## What changed

INIT-AGENTS-AC03 (unchanged AC, fixed behavior): when appending the specone block to an existing `AGENTS.md` fails at the write or at the flush, init now cuts the file back to its old length by path (`os.truncate`) after the handle is closed. Before, a failed flush left part of the block in the file, because the buffered `truncate` flushes first and failed too. The file keeps every old byte, `AGENTS.md` is listed as not written, and init shows the section to add.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| INIT-AGENTS-AC01 | unchanged | plugin/cli/tests/test_init_agents.py |
| INIT-AGENTS-AC02 | unchanged | plugin/cli/tests/test_init_agents.py |
| INIT-AGENTS-AC03 | fixed | plugin/cli/tests/test_init_agents.py, plugin/cli/tests/test_init.py, plugin/cli/tests/test_init_nudge.py, plugin/cli/tests/test_tools.py |

## Decisions made during the work

- Reopened from done with AC03 unchanged; one new test, where the flush fails after part of the block reached the disk.
- The review of the fix found nothing new; no waivers and no forced moves.

## Follow-ups

- None.

Earlier note: [2026-12-24-init-agents.md](2026-12-24-init-agents.md).
