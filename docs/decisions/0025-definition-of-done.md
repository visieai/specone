# 0025: Definition of done for every step (world-class quality gates)

- Status: accepted; amended 2026-12-01 (see Amendment)
- Date: 2026-12-01
- Decided by: product owner ("make sure our approach is world-class development")

## Decision
A Phase 1+ step is done only when all of these hold:

1. **Spec first:** the step's specs are approved; each has a `design.md`
   whose Tasks cover every AC and are all checked off.
2. **Tests first:** tests were written by a separate test-writer and failed
   for the right reason before the implementation existed.
3. **Traceability:** `fspec validate` passes on this repo, and every AC of
   the step's specs is covered by at least one test (`fspec trace`).
4. **Quality gates:** `make check` is green: ruff (Google style, bandit
   rules), `mypy --strict`, all tests, and **branch coverage of the CLI at
   least 90%** (coverage.py 7.17.3, dev-only, Apache-2.0, approved
   2026-12-01).
5. **Independent review:** spec-compliance and security reviewers in fresh
   contexts; every finding fixed or explicitly rejected with a reason.
6. **Contracts and docs:** JSON schemas and `docs/cli-json.md` updated for
   new outputs; `CHANGELOG.md` updated; `docs/PROGRESS.md` updated.
7. **Verified by the lead**, not only by the agents' own reports: the lead
   reruns `make check`, the spec checker and `fspec validate` after each
   workflow.
8. **Rollback point:** the owner commits (owner's choice, 2026-12-01); the
   lead takes a snapshot of the repo before each step so any step can be
   undone.

## Amendment (2026-12-01, product owner, cleanup proposal item 12)

Item 7: the interim spec checker was removed in Step 1.1. The lead reruns
`make check` and `fspec validate` only.
