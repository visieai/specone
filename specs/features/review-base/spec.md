---
id: REVIEW-BASE
title: A reopened spec's review covers only its own branch
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/findings.py]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: []
last_reviewed: 2026-12-08
---

# A reopened spec's review covers only its own branch

## Purpose

`specone findings scope <ID>` writes the diff a review reads. It starts
from the spec's last review. When a finished spec is reopened later, its
new branch starts from a newer `main`, so the last review is older than the
branch. The review then also gets every change merged into `main` since
that review: on 2026-12-08 a 3-file fix came with more than 200 files. This
fix starts the review at the branch's merge base with `main` in that case,
so a review reads only the spec's own change.

## Users and scenarios

- A developer reopens a done spec, fixes it on a new branch and runs the
  review: the reviewers see only the files of that branch.
- A spec reviewed earlier on the same branch: the next review still starts
  from that last review, as before.

## Requirements

- When the last review is older than the merge base of the spec's branch
  with `main`, the system shall start the review scope at the merge base.

## Acceptance criteria

### REVIEW-BASE-AC01: An older last review does not widen the review

- **Given** a spec on its build branch whose last review commit is an
  ancestor of the branch's merge base with `main` (other than the merge
  base itself), and commits on `main` after that review
- **When** `specone findings scope <ID> --json` runs without `--base`
- **Then** `base` is the merge base, `base_from` is `merge_base:main`, and
  `changed_files` lists only files changed on the branch; when the last
  review is the merge base or newer, `base` stays the last review and
  `base_from` stays `last_review`

## Constraints and non-goals

- `--base` still wins, and the merge base still comes before the first red
  run, as in SKILL-REVIEW's review base order.
- Only the end review scope changes; per-task scopes (`--task`) and
  `--full` already start at the branch.
- With no merge base (not on the spec's branch, or no `main`), the last
  review is used as before.
- No new dependency.

## Glossary

- **Merge base**: the newest commit that both the spec's branch and `main`
  contain; where the branch left `main`.

## Open questions

## History

- 2026-12-08: Created (owner: "fix it"; found when the SKILL-TICKET review
  scope held 200+ files of `main` for a 3-file change).
- 2026-12-08: Done (quick lane); change note changes/2026-12-08-review-base.md.
