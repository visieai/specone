# Change note: Reuse a spec's last review when a change does not touch its files (REVIEW-REUSE)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/review-reuse/spec.md`
- Commit range: 3eca73295cf46909e9ec878e321dbef74493eb08..HEAD
- Review: 4 findings; by severity: blocker 0, major 1, minor 3, nit 0; by lens: spec-compliance 4; open 0, fixed 4, waived 0.

## What changed

- `specone findings scope <ID>` reuses a spec's last end review when the files changed since are outside the spec's `code`, `tests` and own folder and its ACs are unchanged, using REVIEW-SCOPE's kept-file rule (files the spec's commits changed or that name its AC IDs still block reuse).
- A spec with no `code` and no `tests` may reuse; `changed_files` lists the kept files and `left_out` counts the rest.
- The done guard accepts a review that `findings scope` would reuse, with one git diff per commit.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| REVIEW-REUSE-AC01 Reuse when the change is outside the spec's files | new | `plugin/cli/tests/test_review_reuse.py`, `plugin/cli/tests/test_review_skip.py` |
| REVIEW-REUSE-AC02 No reuse when the spec's files or proof inputs change | new | `plugin/cli/tests/test_review_reuse.py` |
| REVIEW-REUSE-AC03 The done guard accepts a reusable review | new | `plugin/cli/tests/test_done_shared_files.py`, `plugin/cli/tests/test_hardening_batch.py`, `plugin/cli/tests/test_review_reuse.py` |

## Decisions made during the work

- Spec review (2026-12-22): done files are exempt only in the spec's own folder; the import gap is kept (owner).
- AC01 to AC03 amended by REVIEW-SCOPE and REVIEW-SKIP (owner approval).
- End review: F1 (major, duplicate review paths) and F2 to F4 (minor) fixed. No waived findings and no forced moves.

## Follow-ups

- None.
