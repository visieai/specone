# Proposal: one verify run at a commit counts for every spec at that commit (v0.32)

Status: accepted for v0.32 (owner, 2026-12-22).

## Problem

The done guard needs a passing verify run at HEAD for each spec
(`_done_guard` in `plugin/cli/src/specone/workflow.py`). When several specs
close together (D0055-style batches), each spec runs the same app `check`
at the same commit. In the v0.31.0 batch, 16 specs ran `make check` at one
commit: 16 identical runs of about 5 minutes each, in two worktrees to fit
the time, and any later commit to a shared file (another spec's `pr.md`,
`docs/PROGRESS.md`) made every run stale again. The batch spent about two
hours on repeated identical runs.

`testrun --phase verify --skip-proven` already skips a run, but only when
the same spec has a clean passing run of that command at HEAD
(`workflow.py:2100-2113`, `test_proven` reads that spec's own state).

## Proposal

1. `--skip-proven` also accepts a passing, clean verify or green run of the
   same command (same `command_sha256`) at the same commit recorded by
   any other spec (the command is what ran, so the app does not matter). The spec records a `verify` run marked
   `proven_by: <other spec ID>` with that run's commit, command, exit code
   and time, so the proof stays per spec and readable.
2. The run still counts only when the worktree was clean (`dirty` false)
   and no failed run of that command at that commit is recorded by any
   spec.
3. The done guard accepts such a run as it accepts the spec's own.

## Standard

CI systems treat a build as a property of the commit, not of the change
request: GitHub's required checks are reported per commit SHA and shared by
every pull request at that SHA; Bazel and Nx cache a test result by its
inputs. Recording the shared run per spec keeps specone's per-spec proof.

## Impact

CLI change in `testrun` and the done guard, with tests; the verify skill
needs no new step (it already passes `--skip-proven`). No new dependency.
A batch of N specs at one commit runs `check` once instead of N times.

## Expected result

- A batch of N specs at one commit runs `check` once per round, not N
  times (v0.31.0: 16 runs of about 5 minutes per round).
- Each spec's `state.json` shows the reused run: `proven_by`, commit,
  command, exit code and time.
- A dirty tree, a different command, or a failed run of that command at
  that commit by any spec refuses the reuse; the spec runs `check` itself.

## Open for the spec

- Same app only, or any app whose `check` command is byte-identical
  (recommended: same command hash, any app, since the command is what ran).
- Whether `/specone:status` shows `proven_by` (recommended: yes, one word).
