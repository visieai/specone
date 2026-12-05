---
id: REVIEW-PUBLISH
title: Post one review, SARIF and a job summary
status: draft
owner: akmamun
app: action
code: [review/src/specone_review/publish.py, review/src/specone_review/sarif.py]
tests: [review/tests/test_review_publish.py]
depends_on: [FINDINGS-STORE]
last_reviewed: 2026-12-01
---

# Post one review, SARIF and a job summary

## Purpose

Findings must reach people where they already look, without flooding them.
Each run posts at most one pull request review with inline comments, uploads
the findings to GitHub code scanning as SARIF, and writes a short job
summary. Hidden markers in every comment let the next run find and update
its own comments instead of posting duplicates.

## Users and scenarios

- A developer opens the pull request and sees one review with an AC table
  and a few inline comments.
- A security lead sees the same findings in the code scanning tab.
- A developer fixes a finding; the next run marks its thread as fixed.

## Requirements

- When a run has new findings to post, the system shall post exactly one review with event `COMMENT`.
- When the system writes quoted or model text into a comment, it shall escape marker and mention syntax.
- When an inline comment is posted, the system shall place it on a changed line and add a hidden fingerprint marker.
- When a run has no new inline comments, the system shall update the last summary instead of posting a new review, or post one review without inline comments when there is no summary yet and the run has open findings or fails the gate.
- When a reused run would write the same summary and SARIF as the last run, the system shall send neither.
- When a finding becomes fixed, the system shall reply on its thread and resolve it.
- When `sarif: true` is set, the system shall upload a SARIF 2.1.0 file to code scanning.
- When a run ends, the system shall write a job summary.

## Acceptance criteria

### REVIEW-PUBLISH-AC01: One batched review

- **Given** a run with new findings to post
- **When** it publishes
- **Then** exactly one review is created with event `COMMENT` and all inline comments in it
- **And** inline comments use `line` and `side` on lines in the diff; the action never sends `APPROVE` or `REQUEST_CHANGES`

### REVIEW-PUBLISH-AC02: Inline comment content

- **Given** a posted finding
- **When** a developer reads it
- **Then** it shows severity, lens, the AC ID and title, an explanation of at most 3 sentences, the evidence, how many passes found it, the short fingerprint and how to waive it
- **And** in quoted evidence and model text, `<!--`, `-->` and `@` mentions are escaped, so they cannot form a marker or notify anyone
- **And** it ends with a hidden marker `<!-- specone-review:fp=<fingerprint> -->`

### REVIEW-PUBLISH-AC03: Summary body

- **Given** any finished run
- **When** the review is posted or updated
- **Then** its body has a table `AC | touched | tested | verdict`, counts by severity, cost, "N earlier findings still open, M fixed, K settled", files no spec covers, and findings over the comment limit
- **And** it ends with a hidden marker holding the last reviewed SHA and the reuse key; a failed or partial run writes neither (REVIEW-INCREMENTAL-AC06)

### REVIEW-PUBLISH-AC04: No duplicate posts

- **Given** a run with no new inline comments, or findings whose markers already exist on the pull request in comments written by the action's own account (FINDINGS-STORE-AC06)
- **When** it publishes
- **Then** no duplicate comment is created; the last specone-review summary is updated in place, or, when there is none and the run has open findings or fails the gate, one review with event `COMMENT` and no inline comments is created
- **And** a reused run (REVIEW-INCREMENTAL-AC04) whose summary text and SARIF equal the last run's sends neither
- **And** a marker in a comment written by anyone else does not stop a finding from being posted

### REVIEW-PUBLISH-AC05: Fixed findings close their threads

- **Given** an open finding with a thread that the current run marks `fixed` (FINDINGS-STORE-AC04)
- **When** it publishes
- **Then** the thread gets one reply "Fixed in <short SHA>" and is resolved

### REVIEW-PUBLISH-AC06: SARIF upload

- **Given** `sarif: true`
- **When** the run publishes
- **Then** a SARIF 2.1.0 file is uploaded with category `specone-review`; it holds every open finding that passed reproduction, at every severity, so `min-severity` and `max-comments` limit only inline comments
- **And** each result has `ruleId` `<lens>/<rule>`, the specone level mapping (blocker and major = error, minor = warning, nit = note) and `partialFingerprints.primaryLocationLineHash` set to our fingerprint; an AC-level finding points at the AC's heading in its `spec.md`
- **And** a reused run (REVIEW-INCREMENTAL-AC04) whose summary text and SARIF equal the last run's uploads nothing (REVIEW-PUBLISH-AC04)
- **And** when code scanning is not available, the file fails local SARIF schema validation, or GitHub rejects the upload (for example over 10 MB gzipped or over 25,000 results), the upload is skipped, the summary says why, and the run does not fail for that reason

### REVIEW-PUBLISH-AC07: Job summary

- **Given** any finished run, including a reused or analyze-only run
- **When** the action ends
- **Then** the job summary page shows the AC table, counts by severity, cost and a link to the review

## Constraints and non-goals

- No Checks API check runs in v1; the job result and job summary are the gate (research, 1.6).
- Suggested-change blocks only when the fix is local and mechanical.
- No auto-fix commits.

## Glossary

- **SARIF:** a standard JSON format for code analysis results that GitHub code scanning reads.
- **Hidden marker:** an HTML comment in a review comment, invisible on the page, that the action reads on later runs.

## Open questions

## History

- 2026-12-01: Created.
- 2026-12-01: Review fixes: checkable comment length and escaping of markers and mentions (AC02); no reuse key from partial runs (AC03); only the action's own markers count (AC04); SARIF uses `primaryLocationLineHash`, includes all reproduced findings and survives a rejected upload (AC06).
- 2026-12-01: ACs approved by the product owner; open questions decided with the suggested answers.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-e2e-review-followups.md item 1): AC04, a first run with open findings or a failing gate and no summary to update creates one review with event `COMMENT` and no inline comments.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-e2e-review-followups.md item 2): AC04 and AC06, a reused run whose summary text and SARIF equal the last run's sends neither.
- 2026-12-02: Moved from the fspec-review repo into this repo as `review/` ([D0038](../../../docs/decisions/0038-review-is-free-and-in-specone.md)); front matter paths now start with `review/`; "decision 000N" here means [`docs/decisions/review/`](../../../docs/decisions/review/). ACs unchanged.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
