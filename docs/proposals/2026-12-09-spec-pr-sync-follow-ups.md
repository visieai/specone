# Follow-ups from SPEC-PR-SYNC (approval import)

**Triage 2026-12-12 (v0.21.0 plan in `docs/PROGRESS.md`):** Item 2 is done (APPROVE-PR-AC06); item 1 is half done (`pr_not_for_spec` shipped) and its open half (`pr_not_open`) was dropped on 2026-12-12: an already merged spec PR is the normal approval source, and the AC hash check already ties the approval to the current text.

**Closed 2026-12-20 (proposals audit). Item 1: `pr_not_for_spec` shipped (APPROVE-PR-AC05); `pr_not_open` rejected 2026-12-12. Item 2 shipped (APPROVE-PR-AC06).**

**Earlier status (closed, see the line above): proposed 2026-12-09 (SPEC-PR-SYNC end review).** Decide at the
next checkpoint (D0034). Nothing here changes an accepted decision or an
approved AC until the owner accepts it.

## 1. Tie the pull request to the spec (review finding `pr-not-tied-to-spec`)

**Problem.** `specone approval import` accepts any pull request whose head
commit holds a `spec.md` with the same AC hash. It does not check that the
pull request changes that `spec.md` or is still open, so an approval of an
unrelated or old pull request can become the spec's approval.

**Proposal.** Add to SPEC-PR-SYNC-AC02 two refusals: `pr_not_open` (the pull
request is not open) and `pr_misses_spec` (the spec's `spec.md` is not in
`pulls/<n>/files`). Suggested: accept; it is one more `gh api` read.

## 2. GitHub approvals made by an agent (review finding `gh-approval-not-human-only`)

**Problem.** The import trusts a GitHub approval, but an agent logged in to
`gh` as the owner could post one itself (`gh pr review --approve`, or
`gh api` to a reviews endpoint) on a pull request the owner did not author.
The HUMAN-ONLY guard does not cover these commands.

**Proposal.** Treat `gh pr review --approve` and `gh api` calls that post a
review with event `APPROVE` as human-only in the guard. Suggested: accept
as a small HUMAN-ONLY spec change.
