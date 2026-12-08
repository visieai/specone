fix(BRANCH-BASE): Measure a spec's branch from where it started

## What changed

`specone branch <ID>` records where the spec's branch started
(`branch_base`), and the quick-lane count, review scope, verify diff, task
count and `map --fill` measure from there instead of the merge base with
`main`. A branch started on unmerged work (a setup branch) no longer counts
that work as its own, and `map --fill` works without a local `main`. The
start counts only when it is a full hash, an ancestor of the branch, not
older than the merge base with `main`, and not after the first matched red
run; otherwise everything falls back to the merge base with `main`. Found in
the website pilot (2 changed files counted as 6).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| BRANCH-BASE-AC01 | The branch's start is recorded | `plugin/cli/tests/test_branch.py` |
| BRANCH-BASE-AC02 | Measures start at the recorded start | `plugin/cli/tests/test_branch_base.py` |
| BRANCH-BASE-AC03 | Without a valid start, main is used as before | `plugin/cli/tests/test_branch_base.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 (14 assertion failures) | 2026-12-08T18:39:59Z |
| green | `make -C ../.. test` | 0 | 2026-12-08T18:53:36Z |
| red (review fixes) | `make -C ../.. test` | 2 (1 assertion failure) | 2026-12-08T19:02:22Z |
| green (review fixes) | `make -C ../.. test` | 0 (1626 + 981 passed) | 2026-12-08T19:09:50Z |

## Review

Full lane: spec review (6 findings applied before approval), task reviews of
2.1 to 2.5, end review on two lenses. Findings: 0 blockers, 1 major (a
duplicated git helper, now one shared `secrets.git_text`), 2 minor (a start
after the red run, security; a missing review-base test), 2 nits; all fixed,
re-review clean. Verify: `make -C ../.. check` and the spec's test passed;
`specone validate --require-tests`: 0 errors.

## Waivers

Waivers: none

## Change note

[changes/2026-12-09-branch-base.md](changes/2026-12-09-branch-base.md)
