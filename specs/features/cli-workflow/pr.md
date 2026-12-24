feat(CLI-WORKFLOW): Workflow commands: new, lane, testrun, guards, status

## What changed

Amended in v0.32, with one fix. RUN-SCOPE: red and green may run the app's test narrowed to the spec's own test files and record `scope: spec`, and such a run counts (AC04, AC05). CLEAN-RUN: a verify run of an app with `clean_run = true` runs in a clean checkout of HEAD and records `checkout: "clean"` (AC04). INPUT-ROBUST: `specone.status/1` gets `warnings` (AC06). AC-HASH-FULL-AC04 changes how AC02 compares hashes (AC text unchanged). Fix (AC04, owner decision 2026-12-23): make's missing-target error counts as a command that could not run, never red or green.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| CLI-WORKFLOW-AC01 | Create a spec | plugin/cli/tests/test_workflow.py |
| CLI-WORKFLOW-AC02 | Choose the lane | plugin/cli/tests/test_plugin_files.py, plugin/cli/tests/test_skill_build.py, plugin/cli/tests/test_workflow.py |
| CLI-WORKFLOW-AC03 | Plan and done guards | plugin/cli/tests/test_context.py, plugin/cli/tests/test_findings.py, plugin/cli/tests/test_minors_cleanup.py, plugin/cli/tests/test_review_reuse.py, plugin/cli/tests/test_run_hash.py, plugin/cli/tests/test_skill_done.py, plugin/cli/tests/test_verify_once.py, plugin/cli/tests/test_workflow.py |
| CLI-WORKFLOW-AC04 | Record a test run | plugin/cli/tests/test_hardening.py, plugin/cli/tests/test_skill_implement.py, plugin/cli/tests/test_workflow.py |
| CLI-WORKFLOW-AC05 | Red before green | plugin/cli/tests/test_workflow.py |
| CLI-WORKFLOW-AC06 | Status | plugin/cli/tests/test_validate.py, plugin/cli/tests/test_workflow.py |
| CLI-WORKFLOW-AC07 | Size check in the lane result | plugin/cli/tests/test_skill_spec.py, plugin/cli/tests/test_workflow.py |
| CLI-WORKFLOW-AC08 | Quick-lane check with the changed files | plugin/cli/tests/test_skill_build.py, plugin/cli/tests/test_workflow.py |
| CLI-WORKFLOW-AC09 | The spec's branch | plugin/cli/tests/test_branch.py, plugin/cli/tests/test_fix_batch_four.py, plugin/cli/tests/test_skill_implement.py, plugin/cli/tests/test_workflow.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `PYTHONPATH=src python3 -m unittest tests.test_workflow tests.test_findings -q` | 1 | 2026-12-06T17:15:36Z |
| green | `make -C ../.. test-spec SPEC=CLI-WORKFLOW` | 0 | 2026-12-23T11:23:38Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-cli-workflow.md](changes/2026-12-24-cli-workflow.md)
