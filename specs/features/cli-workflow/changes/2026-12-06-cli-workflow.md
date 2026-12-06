# Change note: Workflow commands: new, lane, testrun, guards, status (CLI-WORKFLOW)

- Type: fix
- Date: 2026-12-06
- Spec: `specs/features/cli-workflow/spec.md`
- Commit range: a899991..HEAD

## What changed

The done step can no longer be reached without real proof in four ways
(project review group A, D0051):

- **Uncommitted code (A2).** Done is refused while feature files have
  uncommitted changes (`done_uncommitted`, naming up to 5 files). Verify
  runs and end reviews recorded while feature files were uncommitted do not
  count. Changes hidden by git's skip-worktree or assume-unchanged flags
  count when the content differs from HEAD (and a deleted flagged file
  counts, except a skip-worktree file during sparse checkout). When the
  state cannot be read (git fails inside a repository, or git resolves
  another work tree, for example through `GIT_DIR`), it counts as dirty.
  The spec's own folder and specone's runtime files never count.
- **No test command (A6).** Done is refused when no test command is
  configured: the spec's front matter `test`, the app's `test` or the app's
  `check` (`done_test_missing`).
- **Quick-lane file limit (A9).** `specone lane <id> quick` counts the
  larger of `--estimated-files` and the files the spec's own branch already
  changed (on any other branch only the estimate counts), and every lane
  change is recorded in the history.
- **Commands that never started (A10).** A run whose command could not
  start (exit 126, 127 or 9009, or shell output such as `command not
  found`, `cd: ...: No such file or directory`, dash's `not found` / `can't
  cd to`, or Windows cmd's `is not recognized` / `cannot find the path`)
  never counts as red, green or verify.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| CLI-WORKFLOW-AC02 | changed | plugin/cli/tests/test_workflow.py |
| CLI-WORKFLOW-AC03 | changed | plugin/cli/tests/test_workflow.py, plugin/cli/tests/test_findings.py |
| CLI-WORKFLOW-AC04 | changed | plugin/cli/tests/test_workflow.py |

## Decisions made during the work

- Fix ACs approved by the owner (akmamun, 2026-12-06, D0051).
- Forced moves `implementing -> reviewing` (5, by akmamun): the spec's
  tasks from its original build predate task reviews (proposal A11); the
  owner allowed this force for the CLI-TRACE and CLI-WORKFLOW fixes. All new
  tasks (4.4-4.6) have recorded task reviews.
- Review findings accepted: F9 (config.toml edits not dirty; owner, built
  next as D0051 A5), F14 (an unknown state counts as dirty, the safe
  reading of AC03), F16 (exit 9009 counts as not started). F10 part (b),
  ignored files, moved to proposal A13 (owner).
- Spec sync mismatch (quick lane counted the checked-out branch): owner
  chose "change the code"; fixed.
- Early task-review findings F1-F4 are fixed in the code (confirmed by the
  final review) but stay open in the record, because only a task-lens
  review can close them.
- Six older test fixtures now configure a test command (the new AC03 rule);
  no assertion was weakened.

## Follow-ups

- D0051 A5 (config.toml counts as a feature file), then A1, A4, A7, A8.
- Proposal items A11, A13, and a hardening idea: count the spec's own
  branch by ref whatever branch is checked out (would change AC02).
