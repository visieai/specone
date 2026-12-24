---
id: FIX-FIRST
title: A full review closes a finding that was fixed before it was recorded
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/findings.py, docs/schemas/findings-1.schema.json, docs/cli-json.md, plugin/agents/reviewer-spec-compliance.md, plugin/agents/reviewer-security.md, plugin/skills/review/SKILL.md, plugin/cli/src/specone/templates/skills/]
test: make -C ../.. test-spec SPEC=FIX-FIRST
tests: [plugin/cli/tests/]
depends_on: [FINDINGS-CLOSE, CLI-FINDINGS, FINDING-SAME-AS, SKILL-REVIEW, CLI-WORKFLOW]
last_reviewed: 2026-12-24
---

# A full review closes a finding that was fixed before it was recorded

## Purpose

A finding closes only when a later review leaves it out and its file changed since the finding was last reported (FINDINGS-CLOSE). That stops a careless review from closing a real problem. But a review can record a finding after the commit that already fixed it: the reviewer read an older diff while the fix landed. The finding's baseline is then the fixed file, so it can never close; today it stays open with "file unchanged" until the owner waives it or forces `done`. This spec lets a later full review close such a finding, with proof: the reviewer of that lens reports it as fixed, with evidence of what its `file:line` shows now; the review's commit is newer than the one where the finding was last reported; and both lenses review that same commit on a clean tree. Expected outcome: an already-fixed finding closes at the next full review, with no waiver and no `--force`. Measure: findings that stay open as `file unchanged` and are later waived or forced at `done` though already fixed, per batch; target 0.

## Users and scenarios

- Review round 1 records F4 at commit S, but F4's fix was committed just before. In round 2, at a later commit R, the security reviewer reports F4 as fixed with evidence; the spec-compliance review is also recorded at R; F4 closes.
- A reviewer reports a finding as fixed in a per-task review, or at the same commit where it was recorded: the claim does not close it.
- A finding not reported at all, with its file unchanged, stays open as today.

## Requirements

- When an end review reports an open finding as fixed with evidence, at a commit newer than the finding's last report, the system shall store the claim.
- When both lenses have a clean end review at that commit, the system shall mark the claimed finding fixed.
- When any of these conditions fails, the system shall keep the finding open and say why.

## Acceptance criteria

### FIX-FIRST-AC01: A fixed claim closes after a full two-lens review

- **Given** an open finding F of lens L, last reported at commit S, that FINDINGS-CLOSE keeps open (`file unchanged` or `no feature file changed`)
- **When** an end review of lens L at commit R, where S is an ancestor of R and not R, records an item with `"fixed": true`, `"same_as": "F"` and an `evidence` that says what F's `file:line` shows now
- **Then** F stores the claim `fix_claim: {"lens", "commit": R, "evidence", "at"}`; when the other lens's end review is already recorded at R and neither lens is in `dirty_lenses`, F is marked fixed now, else at the first later clean end review of the other lens at R
- **And** a closed F has `fixed_by` as FINDINGS-CLOSE-AC04, plus `"claim": true`; a claimed finding that FINDINGS-CLOSE would close anyway (its code changed) closes at once, as today
- **And** each finding now stores `seen_commit`, the HEAD of the run that last reported it (null outside git); a finding without it uses the commit FINDINGS-CLOSE-AC06 finds from `first_seen`

### FIX-FIRST-AC02: A claim that cannot close keeps the finding open

- **Given** a fixed claim as in AC01
- **When** any AC01 condition fails
- **Then** F stays open and is listed in `kept_open` with one reason: `claim at the reported commit` (R is S or not after it), `claim waits for the other lens` (no clean review of the other lens at R yet), `claim dropped` (the claiming end review is dirty, or the other lens's next end review is at another commit or dirty; the claim is removed or not stored), or `claim needs git` (outside git, or HEAD cannot be read)
- **And** `"fixed": true` in a `--task` run, without `same_as`, with an empty `evidence`, or naming a finding that is not open or of another lens, is rejected with exit 1, an error naming `fixed`, and nothing written
- **And** a later run of lens L that reports F normally removes F's claim and resets its baseline, as FINDINGS-CLOSE-AC05; one that neither reports nor claims F removes the claim and applies FINDINGS-CLOSE as today

### FIX-FIRST-AC03: Unclaimed findings keep today's rule

- **Given** an open finding with no claim
- **When** a later run of its lens does not report it
- **Then** it closes or stays open exactly as FINDINGS-CLOSE-AC01 to AC03 and AC06 say; leaving a finding out alone never closes it while its file is unchanged
- **And** the review skill gives each reviewer its lens's `open_findings` as today, and the reviewer agents (`plugin/agents/reviewer-spec-compliance.md`, `plugin/agents/reviewer-security.md` and their placed copies) say: re-check each open finding at its `file:line`; report it again when still present; report it with `"fixed": true` and evidence only when the line no longer shows the problem

## Constraints and non-goals

- Proofs stay at least as strong. Today an unreported finding closes on any change to its file, with no evidence. A claim adds a positive, recorded statement from the lens's reviewer, needs a newer commit than the report, and needs both lenses' clean end reviews at that commit (owner: only a full two-lens review closes it). Silence alone never closes an unchanged-file finding, as today.
- Quick lane: one reviewer covers both lenses, recorded as two `findings add` runs at the same commit, which counts as a full two-lens review.
- Waivers and acceptances are unchanged; a waived or accepted finding cannot be claimed fixed.
- Amends FINDINGS-CLOSE-AC01 (an unchanged-file finding may close by a claim), CLI-FINDINGS-AC01 (the input item field `fixed`; new stored fields `seen_commit` and `fix_claim`) and FINDING-SAME-AS-AC01 (`same_as` with `fixed: true` closes rather than re-reports). Each gets a History line; the amend applies only through `specone amend` after approval (D0034).
- Similar tools: GitHub code scanning and Semgrep close an alert when a later scan no longer finds it at that location; specone keeps its stricter rule and adds an explicit, evidenced close.
- Non-goal: the CLI reading code to judge a fix; that is the reviewer's job, and its evidence is stored.
- No new dependency.
- Tests: 1-2 per Then/And clause; no repeated cases; no layout checks.

## Glossary

- **Fixed claim**: a reviewer's report that an open finding is no longer present, with evidence (`"fixed": true`).
- **Full two-lens review**: clean end reviews of both lenses (spec-compliance and security) recorded at the same commit.
- **`seen_commit`**: the commit at which a finding was last reported.
- **End review**: a review run without `--task`.

## Open questions

## History

- 2026-12-23: Created (owner: all 8 improvements in v0.32).
- 2026-12-23: AC02: `claim dropped` also names a claim made in a dirty end review, which is not stored (review F2; docs/cli-json.md already says so).
- 2026-12-23: FIX-FIRST-AC02 amended: AC text aligned with the code after the v0.32 integration (merge fixes, 2026-12-23)
- 2026-12-24: Done (full lane); change note changes/2026-12-24-fix-first.md.
