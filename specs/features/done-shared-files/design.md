# Design: Shared batch files never make another spec's proof stale (DONE-SHARED-FILES)

## Host plan

None.

## Approach

Extend the at-HEAD check `unchanged_since` (`plugin/cli/src/specone/workflow.py`)
only. The diff gains `--no-renames`, so a rename lists both paths. A changed path
is allowed when it is allowed today (`review.sarif`, `not_proof_file`) or is
a shared batch file: `<specs_dir>/<folder>/pr.md`; `<specs_dir>/<folder>/changes/<name>.md`
(no deeper folder); or another spec's `<specs_dir>/<folder>/spec.md` whose
`ac_hashes` and `test_field_hashes` (approve.py) are equal when parsed from
`git show <commit>:./<path>` and `git show <head>:./<path>` (missing on either
side: not shared). The spec's own `pr.md` and change notes now count for the
verify run too, so `_done_file` is replaced by the general rule. All matching is
exact text on the git paths. Rejected: a config setting for more paths (spec
non-goal); touching `not_proof_file` (used by scope and the quick lane).
Risk: a too-wide rule hides a real change; tests cover every AC02 path.

Amendment (owner decision 2026-12-22): no fixed docs path is shared
(`SHARED_DOCS` goes), and the end review uses one rule: `review_at_head`
asks only `review_untouched` (REVIEW-REUSE-AC03), after dropping the spec's
own done files (DONE-LEAN-AC01: `spec.md`, `pr.md`, `changes/*.md`). The
shared batch rule (`_only_allowed`) is no longer part of the review check,
and the `spec_file` switch of `unchanged_since` goes, since no caller needs it.

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/workflow.py | `unchanged_since`: `--no-renames`, shared batch file rule | DONE-SHARED-FILES-AC01, DONE-SHARED-FILES-AC02, DONE-SHARED-FILES-AC03 |
| plugin/cli/tests/test_done_shared_files.py | new tests | DONE-SHARED-FILES-AC01, DONE-SHARED-FILES-AC02, DONE-SHARED-FILES-AC03 |
| plugin/cli/tests/test_hardening_batch.py | the old "other spec's pr.md is stale" test now follows the amended DONE-LEAN rule | DONE-SHARED-FILES-AC01 |
| specs/features/done-lean/spec.md, specs/features/cli-workflow/spec.md | History line naming the amendment | DONE-SHARED-FILES-AC01 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| git diff `--no-renames`, `--relative`, `-z`; `git show <rev>:./<path>` | git 2.x | git-diff and git-show docs; `./` form already used in approve.py `_baseline_fields` |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for DONE-SHARED-FILES-AC01, DONE-SHARED-FILES-AC02, DONE-SHARED-FILES-AC03 (covers: DONE-SHARED-FILES-AC01, DONE-SHARED-FILES-AC02, DONE-SHARED-FILES-AC03; reuse: `ReviewHelpers` (plugin/cli/tests/test_hardening_batch.py:211), `GitProject` (plugin/cli/tests/test_done_lean.py:86))
- [x] 1.2 Add the shared batch file rule and `--no-renames` to `unchanged_since` (covers: DONE-SHARED-FILES-AC01, DONE-SHARED-FILES-AC02, DONE-SHARED-FILES-AC03; reuse: `ac_hashes`, `test_field_hashes` (approve.py:129, approve.py:203), `parse_spec` (spec.py:233))
- [x] 1.3 History lines in DONE-LEAN and CLI-WORKFLOW (covers: DONE-SHARED-FILES-AC01; new pattern: doc-only History lines, no code)
- [x] 2.1 Change the tests for the amended ACs: `docs/PROGRESS.md` makes the verify run stale; the end review follows REVIEW-REUSE-AC03 only (covers: DONE-SHARED-FILES-AC01, DONE-SHARED-FILES-AC02, DONE-SHARED-FILES-AC03; reuse: `ReviewSide`, `VerifySide` (plugin/cli/tests/test_done_shared_files.py))
- [x] 2.2 Drop `SHARED_DOCS`; `review_at_head` uses only `review_untouched` plus own done files; drop the `spec_file` switch (covers: DONE-SHARED-FILES-AC01, DONE-SHARED-FILES-AC02, DONE-SHARED-FILES-AC03; reuse: `review_untouched` (plugin/cli/src/specone/findings.py))

### Amend (2026-12-24)

- [x] 4.1 reuse: `_shared_file` (plugin/cli/src/specone/workflow.py:694): another spec's `review.sarif` is a shared batch file; test first in plugin/cli/tests/test_done_shared_files.py (covers: DONE-SHARED-FILES-AC01)
