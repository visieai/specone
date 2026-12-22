# Follow-ups from the v0.16.0 batch

**Triage 2026-12-12 (v0.21.0 plan in `docs/PROGRESS.md`):** Items 1 (FINDING-SAME-AS, v0.18), 3 (SWAP-ROLLBACK-FAIL, v0.18), 4 (per-spec patterns) and 5, 6 (TEST-FAST, v0.20) are done; item 2 (`out_of_diff`) is a feature, frozen.

**Closed 2026-12-20 (proposals audit). Shipped: 1 (FINDING-SAME-AS), 3 (SWAP-ROLLBACK-FAIL), 4 (`patterns/` folder), 5 (TEST-FAST), 6 (CI-FAST). Item 2 (`out_of_diff` findings) is a frozen idea in PROGRESS.**

**Earlier status (closed, see the line above): proposed 2026-12-09 (release v0.16.0).** Decide at the next
checkpoint (D0034). Nothing here changes an accepted decision or an approved
AC until the owner accepts it.

## 1. Findings re-recorded under a new ID when the line moves

**Problem.** When a fix moves the code a finding points at, the next review
records the same problem again under a new finding ID instead of matching
the open one. The record then shows two findings for one problem, and the
old one has to be closed by hand.

**Proposal.** Match a new finding to an open one by file, lens and a short
hash of the reported problem text (not by line), and keep the old ID when
they match. Write it as a small spec with one AC.

## 2. Findings kept open when the diff no longer touches the file

**Problem.** A finding on a file that the branch no longer changes (the
change was taken out, or the file went back to `main`'s copy) stays open,
because a finding closes only when its code changed (FINDINGS-CLOSE).

**Proposal.** `specone findings` reports such a finding as `out_of_diff`
(a warning, not a close), so the reviewer or the owner decides. No automatic
close: FINDINGS-CLOSE stays as it is.

## 3. SKILL-UPGRADE F14: the double-failure case

**Problem.** When both the swap and the rollback fail, the skill's path is
empty and the old copy is only in the named hidden folder. The spec says "a
failure leaves the old copy in place", which does not cover this case (open
minor F14).

**Proposal.** The owner adds one Constraints line to SKILL-UPGRADE: "When
both the swap and the rollback fail, the old copy is kept in the named
hidden folder and `init` exits 1 naming it." The code already does this; the
line only makes the spec say so. The nits F9/F13 (design.md's staging
layout) can be closed with the same edit.

## 4. The CLI app's patterns.md is over its token budget

**Problem.** `.specone/knowledge/apps/cli/patterns.md` is over the
1,500-token file budget (`file_over_budget` warning). New entries now go to
per-spec files (PATTERNS-PER-SPEC), but the old file stays large.

**Proposal.** One knowledge pass that moves the old entries into the
per-spec files they came from (or drops the outdated ones), so the warning
goes away. No CLI change.

## 5. CI: parallel test suites

**Problem.** One CI run takes about 5 to 8 minutes; the CLI and review test
suites run one after the other in each job.

**Proposal.** Split the `check` job's tests into parallel jobs (CLI suite,
review suite, lint and typecheck), keeping the coverage floor (D0025) by
combining the coverage data in one final job. No new dependency.

## 6. Slow-test profiling

**Problem.** A few tests take most of the suite's time, and nobody has
measured which.

**Proposal.** Record the 20 slowest tests once (`unittest --durations`,
Python 3.12 or newer), then fix or move the slowest ones (for example to
`make mass`). A report first; changes only after the owner looks at it.
