# Change note: Workflow commands: new, lane, testrun, guards, status (CLI-WORKFLOW)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/cli-workflow/spec.md`
- Commit range: 3eca7329..HEAD
- Review: no findings.

## What changed

Amended in v0.32, with one fix. RUN-SCOPE: red and green may run the app's test narrowed to the spec's own test files and record `scope: spec`, and such a run counts (AC04, AC05). CLEAN-RUN: a verify run of an app with `clean_run = true` runs in a clean checkout of HEAD and records `checkout: "clean"` (AC04). INPUT-ROBUST: `specone.status/1` gets `warnings` (AC06). AC-HASH-FULL-AC04 changes how AC02 compares hashes (AC text unchanged). Fix (AC04, owner decision 2026-12-23): make's missing-target error counts as a command that could not run, never red or green.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| CLI-WORKFLOW-AC01 | unchanged | plugin/cli/tests/test_workflow.py |
| CLI-WORKFLOW-AC02 | unchanged | plugin/cli/tests/test_plugin_files.py, plugin/cli/tests/test_skill_build.py, plugin/cli/tests/test_workflow.py |
| CLI-WORKFLOW-AC03 | unchanged | plugin/cli/tests/test_context.py, plugin/cli/tests/test_findings.py, plugin/cli/tests/test_minors_cleanup.py, plugin/cli/tests/test_review_reuse.py, plugin/cli/tests/test_run_hash.py, plugin/cli/tests/test_skill_done.py, plugin/cli/tests/test_verify_once.py, plugin/cli/tests/test_workflow.py |
| CLI-WORKFLOW-AC04 | changed | plugin/cli/tests/test_hardening.py, plugin/cli/tests/test_skill_implement.py, plugin/cli/tests/test_workflow.py |
| CLI-WORKFLOW-AC05 | changed | plugin/cli/tests/test_workflow.py |
| CLI-WORKFLOW-AC06 | changed | plugin/cli/tests/test_validate.py, plugin/cli/tests/test_workflow.py |
| CLI-WORKFLOW-AC07 | unchanged | plugin/cli/tests/test_skill_spec.py, plugin/cli/tests/test_workflow.py |
| CLI-WORKFLOW-AC08 | unchanged | plugin/cli/tests/test_skill_build.py, plugin/cli/tests/test_workflow.py |
| CLI-WORKFLOW-AC09 | unchanged | plugin/cli/tests/test_branch.py, plugin/cli/tests/test_fix_batch_four.py, plugin/cli/tests/test_skill_implement.py, plugin/cli/tests/test_workflow.py |

## Decisions made during the work

- Owner approvals of RUN-SCOPE, CLEAN-RUN and INPUT-ROBUST (2026-12-23): AC04, AC05 and AC06 amended.
- Owner decision 2026-12-23: make's missing-target error is never red or green (AC04).
- Waivers: none. Forced moves in v0.32: none (the five forced moves of 2026-12-06 belong to the earlier change note).

## Follow-ups

- None.
