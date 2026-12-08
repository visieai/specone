# Change note: A reopened spec's review covers only its own branch (REVIEW-BASE)

- Type: fix
- Date: 2026-12-08
- Spec: `specs/features/review-base/spec.md`
- Commit range: cac60dd..HEAD

## What changed

`specone findings scope <ID>` now starts the review at the branch's merge
base with `main` when the spec's last review is older than that merge base,
as happens when a finished spec is reopened on a new branch. The review then
reads only the spec's own change, not everything merged into `main` since
the last review. A last review on the branch itself, or at the merge base,
stays the base as before; `--base`, `--task` and `--full` are unchanged.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| REVIEW-BASE-AC01 | new | `plugin/cli/tests/test_review_base.py` |

## Decisions made during the work

- Found while reviewing SKILL-TICKET on 2026-12-08 (200+ files of `main`
  for a 3-file change); the owner asked for the fix ("fix it").
- No waivers and no forced moves.

## Follow-ups

- Nit (open): if the earlier branch was squash-merged or rebased, the last
  review is not an ancestor of the merge base and the review stays wide, as
  before. This repository uses merge commits.
