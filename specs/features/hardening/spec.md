---
id: HARDENING
title: Review and proof hardening
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/findings.py, plugin/cli/src/specone/context.py, plugin/cli/src/specone/workflow.py, plugin/cli/src/specone/trace.py, docs/cli-json.md]
tests: [plugin/cli/tests/]
depends_on: [CLI-FINDINGS, CLI-WORKFLOW, CLI-TRACE, FULL-DIFF]
last_reviewed: 2026-12-24
---

# Review and proof hardening

## Purpose

Five small gaps found by the project review (items A12 to A15) and the
FULL-DIFF security review (F5) are closed in one spec. A renamed secret
file no longer shows in review diffs. An ignored file that a test runner
loads is reported with each run. Finishing a spec no longer makes its last review
look stale. The quick-lane file count sees the spec's branch from any
branch. And the rule for which files count as tests is written exactly.

## Users and scenarios

- A branch renames `.env` to `notes.txt`. The review diff leaves it out and
  lists both names under `secret_files`.
- A root `conftest.py` is git-ignored and edited. Each test run lists it
  and warns that it can change the run unseen.

## Requirements

- When a review or verify reads the branch's changes, the system shall
  treat secret renames, test-runner files and the spec's own edits as
  described below.

## Acceptance criteria

### HARDENING-AC01: Renamed secret files stay out of review diffs

- **Given** a change where a file was renamed or copied from or to a name
  on the secret list (for example `.env` to `notes.txt`), committed or
  uncommitted
- **When** `specone findings scope <ID>` runs, with or without `--task` or
  `--full`
- **Then** the changed files are listed with rename and copy detection on
  (both paths of every rename or copy, in commits and in `git status`);
  when either path is on the secret list, both paths are listed in
  `secret_files` and neither path's content is in the diff file

### HARDENING-AC02: Ignored files a test runner loads are reported

- **Given** a git-ignored file that a test runner loads (`conftest.py`,
  `pytest.ini`, `setup.cfg`, `tox.ini`, `vitest.setup.*`, `jest.setup.*`,
  `vitest.config.*`, `jest.config.*`, or `__init__.py` in a folder named
  `test`, `tests` or `__tests__`), outside virtual environments,
  `node_modules` and build output
- **When** `specone testrun` records a run
- **Then** the run lists those files in `ignored_loaders` and the text
  output warns that they can change the run without showing in git (a run
  in a clean checkout of HEAD lists none and does not warn: those files are
  not in the checkout, CLEAN-RUN-AC01); the run is still recorded and
  nothing is refused

### HARDENING-AC03: The done step's own edits keep the review current

- **Given** a recorded end review, after which only the spec's status line,
  its History section, other text outside the Acceptance criteria and the
  test fields, and non-feature files changed
- **When** the spec moves to `done`, or `specone findings scope` decides
  whether the review can be reused
- **Then** the move is not refused with `done_review_missing` and the scope
  does not report the spec as changed; the review records `ac_sha256` (a
  hash of the Acceptance criteria section and the test fields) in
  `last_review`, both checks compare it, and an older review without it
  keeps the whole-file check; a change to an AC, to the test fields, or to
  a feature file still refuses the move

### HARDENING-AC04: The quick-lane count sees the spec's branch

- **Given** a spec whose local branch (`feat/<id-lower>`, else
  `fix/<id-lower>`) exists but is not checked out
- **When** `specone lane <ID> quick --check --json` counts the changed
  files
- **Then** it counts that branch's committed changes since its merge base
  with `main` (or `master`), as when the branch is checked out; the
  checked-out branch's uncommitted files are not counted; with no merge
  base only `--estimated-files` counts, as today

### HARDENING-AC05: Which files count as tests

- **Given** a project whose `specs_dir` is `.` (the project root), or
  another folder
- **When** `specone trace` or `specone validate` looks for tests
- **Then** files in a spec's own folder never count as tests, files under
  `specs_dir` never count when `specs_dir` is not the project root, and
  every other test file counts

## Constraints and non-goals

- AC05 writes down what CLI-TRACE-AC01's "under the specs folder" means
  (project review A12); the code already behaves so. CLI-TRACE gets a
  History line.
- AC03 narrows CLI-WORKFLOW-AC03's "review at HEAD": the review records a
  hash of the Acceptance criteria and test fields; an older review without
  it keeps the whole-file check.
- Non-goal: other ignored files (build output, virtual environments);
  blocking a run on an ignored file (it cannot be committed).
- An exact copy of an untracked or ignored secret file is matched by
  content (git's blob IDs; specone never reads a secret file); an edited
  copy of an untracked secret is not.
- No new dependency.

## Glossary

- **Secret list:** the CLI's list of secret file names (SECRET-GUARD).
- **Feature file:** a file whose change needs a new review and verify
  (everything but specone's own record files and caches).
- **Test fields:** the `test` and `tests` front matter fields.
- **Dirty check:** the CLI's check that every feature file is committed.
- **Quick lane:** the small-change path with no plan (D0017).
- **Merge base:** the last commit a branch shares with `main`.
- **Done guard:** the checks before a spec moves to `done` (CLI-WORKFLOW-AC03).

## Open questions

## History

- 2026-12-07: Created (owner: "do those left", project review A12-A15 and
  FULL-DIFF F5; ACs approved in advance by the owner: "approval ok").
- 2026-12-07: Spec review applied: rename and copy detection named (AC01);
  ignored loaders reported, never blocking (AC02); `ac_sha256` for done and
  scope (AC03); `lane --check` and branch rules (AC04); glossary.
- 2026-12-07: End review: exact copies of untracked secrets are matched;
  the review hash covers every AC line; loaders in ignored folders are
  listed (Constraints and scenario wording; no AC change).
- 2026-12-23: To be amended by CLEAN-RUN (CLEAN-RUN-AC01): HARDENING-AC02 lists no `ignored_loaders` for a run in a clean checkout, where those files are absent. Applies only through `specone amend` after the owner approves CLEAN-RUN; AC text unchanged now.
- 2026-12-23: Amended by CLEAN-RUN (CLEAN-RUN-AC01): AC02 lists no `ignored_loaders` and gives no warning for a run in a clean checkout, where those files are absent (owner approval of CLEAN-RUN, D0034).
- 2026-12-24: Done (full lane); change note changes/2026-12-24-hardening.md.
