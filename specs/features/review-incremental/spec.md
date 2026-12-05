---
id: REVIEW-INCREMENTAL
title: Incremental review and result reuse
status: draft
owner: akmamun
app: action
code: []
tests: []
depends_on: [FINDINGS-STORE]
last_reviewed: 2026-12-01
---

# Incremental review and result reuse

## Purpose

A pull request often gets many pushes. Reviewing everything each time costs
money and produces new, different comments. specone-review reviews only what
changed since the last reviewed commit. When nothing relevant changed, it
reuses the last result and calls no AI at all (decision 0004).

## Users and scenarios

- A developer pushes a fix for one comment; only that change is reviewed.
- A workflow re-runs on the same commit; nothing new is posted and no
  tokens are spent.
- A team raises `budget-usd` and re-runs a review that stopped early; the
  review runs again instead of reusing the partial result.
- A developer rebases and force-pushes; the review starts fresh but keeps
  all waived and accepted findings settled.

## Requirements

- When a pull request was reviewed before, the system shall re-check only the ACs touched by changes since the last reviewed commit, each with its full pull request hunks.
- When the last reviewed commit is gone or the merge base moved, the system shall review the whole pull request again.
- When the reuse key is unchanged, the system shall make no LLM call and post nothing new.
- When a run fails or stops early, the system shall not move the last reviewed commit forward and shall record no reuse key.

## Acceptance criteria

### REVIEW-INCREMENTAL-AC01: First review

- **Given** a pull request with no earlier specone-review result
- **When** the action runs
- **Then** the whole pull request diff against its merge base is reviewed, and the head SHA is recorded as the last reviewed commit

### REVIEW-INCREMENTAL-AC02: Only ACs touched by new changes

- **Given** a pull request last reviewed at commit A, now at head B, with A an ancestor of B
- **When** the action runs
- **Then** the changes in `A..B` only choose which ACs are checked again, and each chosen AC is checked with all its hunks from merge base to B
- **And** open findings of ACs not chosen are carried over as they are, without asking the LLM again
- **And** for example, an AC implemented in commit 1 and given a test in commit 2 gets no `ac-implemented` finding on the run for commit 2

### REVIEW-INCREMENTAL-AC03: Full review after force-push or new base

- **Given** a last reviewed commit that is no longer an ancestor of head, or a merge base that moved
- **When** the action runs
- **Then** the whole pull request is reviewed again, and accepted and waived fingerprints still stay settled

### REVIEW-INCREMENTAL-AC04: Reuse with no AI call

- **Given** a reuse key equal to the key recorded by the last complete run
- **When** the action runs
- **Then** no LLM call is made, no new comment is posted, the output `reused` is `true` and `cost-usd` is `0`

### REVIEW-INCREMENTAL-AC05: What the reuse key covers

- **Given** a reviewed pull request
- **When** any of these change: content of a touched file, text of a touched spec or AC, specone-review version, `llm-provider`, `llm-base-url`, `llm-model`, prompt version, or the inputs `correctness`, `min-severity`, `max-comments`, `reproduce`, `budget-usd`, `max-input-tokens`, `max-files` or `max-diff-lines`
- **Then** the reuse key changes and the review runs again
- **And** a change to any other file does not change the key

### REVIEW-INCREMENTAL-AC06: Failed and partial runs do not advance

- **Given** a run that fails or stops early (a budget limit, an LLM error or a size cap)
- **When** the next run starts
- **Then** its last reviewed commit is the one before the failed or partial run, so nothing is skipped
- **And** the failed or partial run recorded no reuse key, in the store or in the summary marker

### REVIEW-INCREMENTAL-AC07: Re-run after a budget stop

- **Given** a run on head SHA S that stopped on `budget-usd`
- **When** the workflow runs again on S
- **Then** the run is not reused; it reviews again, and findings whose markers already exist on the pull request are not posted twice (REVIEW-PUBLISH-AC04)

## Constraints and non-goals

- The last reviewed commit and reuse key live in the findings store and in the hidden summary marker; markers are read only from the action's own comments (FINDINGS-STORE-AC06).
- Squashing or matching commits by patch content after a force-push is out of scope for v1.

## Glossary

- **Merge base:** the newest commit that the pull request branch and its target branch share.
- **Reuse key:** a hash of everything that could change the review result.

## Open questions

## History

- 2026-12-01: Created.
- 2026-12-01: Review fixes: `A..B` only chooses which ACs to re-check (AC02); the reuse key covers the inputs that change results (AC05); failed or partial runs record no reuse key (AC06); new AC07 for a re-run after a budget stop.
- 2026-12-01: ACs approved by the product owner; open questions decided with the suggested answers.
- 2026-12-01: AC05: the reuse key also covers `llm-base-url`, the input added to ACTION-IO-AC02 by the decided provider answer (decision 0006).
- 2026-12-02: Moved from the fspec-review repo into this repo as `review/` ([D0038](../../../docs/decisions/0038-review-is-free-and-in-specone.md)); front matter paths now start with `review/`; "decision 000N" here means [`docs/decisions/review/`](../../../docs/decisions/review/). ACs unchanged.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
