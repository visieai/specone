---
id: SKILL-REVIEW
title: Review step: run the reviewers and act on findings
status: draft
owner: akmamun
app: cli
code: [plugin/skills/review/, plugin/agents/reviewer-spec-compliance.md, plugin/agents/reviewer-security.md, plugin/cli/src/specone/findings.py]
tests: [evals/review/, plugin/cli/tests/test_skill_review.py]
depends_on: [SKILL-IMPLEMENT, CLI-FINDINGS]
last_reviewed: 2026-11-30
---

# Review step: run the reviewers and act on findings

## Purpose

After the tests pass, two reviewers check the change. One checks it against
the spec, the other checks it for security problems. Each starts fresh, so
it does not share the implementer's assumptions. The user decides which
findings to fix. How findings are stored (SARIF), and how an open blocker
stops the spec, is in CLI-FINDINGS.

## Users and scenarios

- The build flow of `/specone:spec` reaches the review step for a full-lane spec.
- A quick-lane build runs the same two fresh reviewers; a tool without subagents runs both reviews inline, in the main session.

## Requirements

- When reviewing a spec in a tool with subagents (full or quick lane), the system shall run each reviewer in a fresh read-only context on the branch diff.
- When the tool has no subagents, the system shall run both reviews inline, one after the other.
- When the user picks findings to fix, the system shall send the spec back to `implementing`.
- When a blocker is waived, the system shall use only a reason the user typed.

## Acceptance criteria

### SKILL-REVIEW-AC01: Two reviewers on the diff

- **Given** a spec on a branch with changes against the base
- **When** the review step runs
- **Then** in a tool with subagents, for a full-lane spec, the spec-compliance and security reviewers each review the diff in a fresh read-only context, in parallel where the tool supports it; for a quick-lane spec, one fresh read-only reviewer checks both lenses and returns findings per lens, and only its blockers and majors get the second pass. The reviewers get the knowledge of `specone context --role review` (CLI-CONTEXT-AC08), and the spec-compliance reviewer gets the `patterns` from `specone context`. In a tool without subagents, both reviews run inline in the main session, one after the other. Every finding is recorded with `specone findings add`.
- **And** with no diff against the base, zero findings are recorded and it reports "nothing to review".

### SKILL-REVIEW-AC02: Rejected reviewer output

- **Given** reviewer output that `specone findings add` rejects
- **When** the step runs
- **Then** the reviewer is run once more with the rejection reason. If that output is also rejected, the skill stops and asks the user.

### SKILL-REVIEW-AC03: No more than the ACs

- **Given** a diff with code that no AC needs (speculative options, unused abstractions, extra layers, features nobody asked for)
- **When** the spec-compliance reviewer runs
- **Then** each such piece is reported as a finding that names the code and says that no AC requires it (D0021).
- **And** a duplicated helper, or a known thing done a different way (a `patterns` entry or a helper the code already has), is a major finding that names both places as `file:line`

### SKILL-REVIEW-AC04: Fixes without a question

- **Given** blocker, major, minor and nit findings
- **When** the review step decides
- **Then** every blocker and major, and each minor in a file the change already touches, is fixed without a question; the owner is asked only about a finding that needs their choice (its fix would change an approved AC, or it needs a product decision). Fixes send the spec back to `implementing`, counted as rework; after 3 such fix rounds the CLI refuses the move with `review_round_limit` (REVIEW-LOOP-AC02), and the step asks the owner and returns `stopped`, never forcing past it. A fix that changes behavior first gets a test that fails without it, and its red and green runs are recorded as usual. A fix that changes no behavior (a minor or nit finding, or a removal from AC03) is committed and runs the green test run. It then leaves `implementing` with `--no-behavior-change --note "review fix <finding-id>, no behavior change"` (CLI-APPROVE-AC04), which is logged; the step never uses `--force`. The other findings stay open; only the owner waives one (`/specone:waive`).
- **And** when nothing is to be fixed and no blocker is open, including when there are no findings, the spec moves to `verifying` through the CLI (CLI-FINDINGS-AC03).

### SKILL-REVIEW-AC05: Waivers come from the user

- **Given** an open blocker finding the owner chose not to fix
- **When** the owner wants it waived
- **Then** the skill shows the owner's waive command (`/specone:waive`, with a reason type and reason, WAIVE-ONE-AC01) holding only a reason the user typed in this session, never a reason it wrote itself; the skill never runs `specone findings waive` itself (HUMAN-ONLY).

### SKILL-REVIEW-AC06: Written conventions are checked

- **Given** a change that breaks a rule written in a `conventions.md` of the spec's knowledge
- **When** the spec-compliance review runs
- **Then** it records a `minor` finding that quotes the rule and names the `file:line`; style that no written rule covers is not reported

## Constraints and non-goals

- The finding format, the `review.sarif` file and the open-blocker guard are in CLI-FINDINGS.
- Reviews converge (D0034 item 2): a finding is recorded only when a second independent pass for the same lens reproduces it; a review covers only the diff since the last approved review; with unchanged code and an unchanged spec, the previous result is reused and no reviewer runs. The other review lenses are Phase 2.
- The review base (`specone findings scope`) is, in order: `--base`, the last review, the merge base with the main branch, then the first red run whose result matched its phase; so a first review shows the tests too, and a red run that could not start is never the base.
- `reviewer-security.md` is owned here; `/specone:security` reuses it (SKILL-SECURE).

## Glossary

- **Finding:** one problem a reviewer reports, with a severity: blocker, major, minor or nit.
- **Lens:** the point of view of a reviewer, for example spec compliance or security.
- **Waive:** decide on purpose not to fix a finding, with a recorded reason.
- **Rework:** a move back to an earlier state; it is counted in the metrics.

## Open questions

## History

- 2026-11-30: Created in Step 0.4.
- 2026-11-30: Revised after product-owner review (findings [5], [7], [29], [44], [47]). Moved the finding format, SARIF file and blocker guard to CLI-FINDINGS to stay within 7 ACs; ACs renumbered.
- 2026-11-30: Fixed cross-spec issues and trimmed (7 to 5 ACs: merged fresh reviewers, inline review and "nothing to review" into AC01; depends on SKILL-IMPLEMENT now that SKILL-IMPLEMENT-CODE is merged into it).
- 2026-11-30: Final consistency pass (AC04 moves the spec to `verifying` when no fix is chosen and no blocker is open).
- 2026-12-01: ACs approved by the product owner (akmamun) to start Phase 1.
- 2026-12-01: Changed by the approved cleanup proposal (item 23).
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-6-followups.md item 9): front matter `code:` and `tests:` name `findings.py` and `test_skill_review.py` (no AC text).
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-7-followups.md item 10): Constraints: the review base order (merge base before the first matched red run).
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-02: Changed by the product owner (owner plan 2026-12-02 (PROGRESS sections C1 and C5)): AC03 flags a duplicated helper or a known thing done another way as major; AC04 fixes blockers and majors without a question and asks only about findings that need the owner's choice; AC05 a waiver follows that choice.
- 2026-12-02: Prose only, no AC text changed (owner plan 2026-12-02 (PROGRESS section B.3)): names the build flow of `/specone:spec` and `/specone:security` instead of the removed `/specone:build` and the old `/specone:secure`.
- 2026-12-02: Changed for the owner plan 2026-12-02 (PROGRESS sections C.2 and C.5, recheck round 2): AC01 the quick lane also uses the two fresh reviewer agents when the tool has subagents (inline only without them), and the spec-compliance reviewer gets the `patterns`.
- 2026-12-05: Changed by owner-accepted proposal (docs/proposals/2026-12-05-agents-follow-conventions.md): new AC06, the spec-compliance reviewer checks the written conventions.
- 2026-12-05: Changed by owner approval of `docs/proposals/2026-12-05-fewer-agent-calls.md` items 1 and 4 (D0047): AC01 one reviewer for both lenses in the quick lane, second pass for its blockers and majors; reviewers get the `--role review` context.
- 2026-12-07: Amended by NO-BEHAVIOR-CHANGE (D0051 item 4): AC04's no-behavior fix leaves `implementing` with `--no-behavior-change --note`, not `--force`.
- 2026-12-07: Changed by HUMAN-ONLY (owner-approved, D0051 item 5): AC04: findings not fixed stay open (no `findings accept --by specone`); AC05: the owner runs `findings waive` with their own reason.
- 2026-12-13: CLI-HARDENING-AC02 makes a non-object history or runs item a clean error (exit 1 naming the file); AC text unchanged.
- 2026-12-21: Changed by CONTEXT-TRIM (owner decision D0056 item 3): the constraint "recorded only when a second independent pass reproduces it" now holds for blocker and major findings only; minor and nit findings are recorded as found, with `"verified": false`, in both lanes (CONTEXT-TRIM-AC05). AC text unchanged.
- 2026-12-22: Amended by EARLY-SYNC-AC03: AC01's step 1 also starts the spec sync agent, right after the green run. AC text unchanged.
- 2026-12-23: Amended by REVIEW-LOOP-AC02/AC04: SKILL-REVIEW-AC04: review fixes stop after 3 rounds (`review_round_limit`); the owner is asked. Applies only through `specone amend` after the owner approves REVIEW-LOOP. AC text unchanged.
- 2026-12-23: Changed by REVIEW-LOOP-AC04: SKILL-REVIEW-AC04: review fixes stop after 3 rounds (`review_round_limit`); the owner is asked.
- 2026-12-23: SKILL-REVIEW-AC04 amended: WAIVE-ONE: findings accept removed (the text still named it; HUMAN-ONLY had already stopped it)
- 2026-12-23: SKILL-REVIEW-AC04 updated to today's behavior before baseline approval: a no-behavior fix is committed and leaves `implementing` with `--no-behavior-change`, never `--force` (the AC text still named `--force`).
- 2026-12-23: SKILL-REVIEW-AC05 updated to today's behavior before baseline approval: the owner runs the waiver (`/specone:waive` with a reason type, WAIVE-ONE); the skill only shows it with the user's own reason and never runs `findings waive`.
