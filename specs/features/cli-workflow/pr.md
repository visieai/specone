fix(CLI-WORKFLOW): done needs a test command and a clean tree; quick lane counts real files; commands that never started never count

## What changed

Closes project review items A2, A6, A9 and A10 (D0051):

- Done is refused while feature files are uncommitted (incl. changes hidden
  by skip-worktree/assume-unchanged, and an unknown git state); dirty verify
  runs and end reviews do not count.
- Done is refused when no test command is configured.
- `lane quick` counts the spec branch's changed files, not only the agent's
  estimate; lane changes are recorded.
- A command that could not start never counts as red, green or verify
  (bash, dash and Windows cmd wording).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| CLI-WORKFLOW-AC02 | Choose the lane | plugin/cli/tests/test_workflow.py |
| CLI-WORKFLOW-AC03 | Plan and done guards | plugin/cli/tests/test_workflow.py, plugin/cli/tests/test_findings.py |
| CLI-WORKFLOW-AC04 | Record a test run | plugin/cli/tests/test_workflow.py |

## Red and green

Command for every red and green run (in `plugin/cli`):
`PYTHONPATH=src python3 -m unittest tests.test_workflow tests.test_findings -q`

| Round | Red (exit 1) | Green (exit 0) |
|---|---|---|
| Build (tasks 4.1-4.6) | 15:48:16Z | 16:10:14Z |
| Review fixes, round 2 | 16:23:42Z | 16:29:06Z |
| Review fixes, round 3 | 16:34:10Z | 16:39:57Z |
| Review fixes, round 4 (F20, F21) | 16:52:19Z | 16:56:44Z |
| Spec-sync fix (AC02) | 17:15:36Z | 17:20:52Z |

Verify: `make -C ../.. check`, exit 0, on a clean tree (`dirty: false`),
2026-12-06T17:22:10Z.

## Review

21 findings over 4 review rounds: 0 blocker, 3 major, 9 minor, 9 nit.
Fixed 15; accepted 3 (F9 by the owner, built next as D0051 A5; F14, F16);
F1-F4 are fixed in the code (confirmed by the final review) but open in the
record (task-lens only). Ignored files moved to proposal A13.

Forced moves: 5, all `implementing -> reviewing`, allowed by the owner for
the spec's older tasks (proposal A11).

## Waivers

Waivers: none

## Change note

[changes/2026-12-06-cli-workflow.md](changes/2026-12-06-cli-workflow.md)
