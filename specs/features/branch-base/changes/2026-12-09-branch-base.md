# Change note: Measure a spec's branch from where it started (BRANCH-BASE)

- Type: fix
- Date: 2026-12-09
- Spec: `specs/features/branch-base/spec.md`
- Commit range: 4c0de7a..HEAD

## What changed

`specone branch <ID>` now records the commit the spec's branch started from
(`branch_base` in `state.json`, also in its output). The quick-lane file
count, the review scope, the verify diff (`findings scope --full`), the
task-commit count and `map --fill` measure from there instead of from the
merge base with `main`, so a branch started on top of unmerged work (a setup
branch) no longer counts that work as the spec's own; `map --fill` also works
without a local `main`. A recorded start counts only when it is a full commit
hash, an ancestor of the branch, not older than the merge base with `main`
(so `main` merged into the branch stays out) and, once there is a matched red
run, not after it. Without a valid start, every measure uses the merge base
with `main` as before.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| BRANCH-BASE-AC01 | new | `plugin/cli/tests/test_branch.py` |
| BRANCH-BASE-AC02 | new | `plugin/cli/tests/test_branch_base.py` |
| BRANCH-BASE-AC03 | new | `plugin/cli/tests/test_branch_base.py` |

## Decisions made during the work

- Owner chose "base recorded at branch time" over a `base:` field or
  guessing the nearest branch.
- Spec review: the five measures named, the fallback split into AC03,
  merging `main` into the branch and the review base order covered.
- End review: one shared `secrets.git_text` helper (major F3, with the nits
  F1/F2); a start must come before the first matched red run (security F5);
  a test for a last review older than the start (F4).
- `branch_base` added to the branch, state, state-list and move schemas
  (additive).
- No waivers and no forced moves.

## Follow-ups

- Specs created before this change keep the `main` measure until their branch
  is created again by `specone branch`.
