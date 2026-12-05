---
id: PARTIAL-RUNS
title: LLM errors, GitHub rate limits and very large pull requests
status: draft
owner: akmamun
app: action
code: []
tests: []
depends_on: [COST-NOISE, REVIEW-PUBLISH]
last_reviewed: 2026-12-01
---

# LLM errors, GitHub rate limits and very large pull requests

## Purpose

A review cannot always finish. The LLM provider can fail or be slow,
GitHub can rate-limit writes, and some pull requests are too big to review
in one run. In each case specone-review says plainly what it did not review,
posts what it can, and has a clear pass or fail rule, so a team never
mistakes a partial review for a full one.

## Users and scenarios

- The LLM provider has an outage; the developer sees a partial review that
  names the ACs it could not check, and the job fails.
- A run that resolves many fixed threads hits GitHub's secondary rate
  limit; it waits, retries, and writes the job summary if it still fails.
- A pull request touches 2,000 generated files; the review covers what fits
  and names what it skipped, and the job does not fail for size alone.

## Requirements

- When an LLM call fails with a server error, a 429 or a timeout, the system shall retry it with backoff, then post a partial review.
- When GitHub answers with a secondary rate limit, the system shall wait, retry, then write the job summary.
- When a pull request is over `max-files` or `max-diff-lines`, the system shall review what fits under the caps and name what it skipped.

## Acceptance criteria

### PARTIAL-RUNS-AC01: LLM errors and timeouts

- **Given** an LLM call that returns a 5xx or 429 status, or gets no reply within 120 seconds
- **When** the call fails
- **Then** it is retried up to 3 times, waiting 2, 4 and 8 seconds (or the provider's `retry-after`, if longer); no wait is longer than 300 seconds
- **And** if it still fails, no further LLM calls are made; the review is posted as partial, with the findings it has and a list of the ACs not reviewed; no reuse key is recorded; and the job fails with exit code 1, or passes when `fail-on: never`

### PARTIAL-RUNS-AC02: GitHub rate limits

- **Given** a GitHub API call that returns 403 or 429 for a secondary rate limit
- **When** the call fails
- **Then** the action waits for `retry-after` (60 seconds when absent, at most 300 seconds) and retries up to 3 times; GitHub write calls are always sent one at a time
- **And** if it still fails, the action makes no more GitHub writes, writes the job summary with all findings and a note naming the writes that failed, records no reuse key, and the job fails with exit code 1, or passes when `fail-on: never`

### PARTIAL-RUNS-AC03: Very large pull requests

- **Given** a pull request with more changed files than `max-files` (default 300) or more changed lines than `max-diff-lines` (default 5000), after the skipped files of REVIEW-MAP-AC04
- **When** the action runs
- **Then** touched ACs are reviewed in a fixed order (ACs that already have a finding from a check that needs no LLM first, then the rest by AC ID), adding each AC's hunks only while the totals stay within both caps
- **And** the review is posted as partial and names the ACs and files skipped; the job does not fail for size alone
- **And** in `mode: analyze`, the artifact holds only the capped data, lists what it left out and stays under the 10 MB limit of FORK-PUBLISH-AC03

## Constraints and non-goals

- No queue and no retry across runs in v1; a re-run of the workflow is the next retry (REVIEW-INCREMENTAL-AC07).
- GitHub's secondary limit is about 80 content-creating requests per minute (research, 1.4); one review per run keeps most runs far below it.

## Glossary

- **Partial review:** a review posted with a note that names what was not reviewed and why.
- **Secondary rate limit:** a GitHub limit on bursts of requests, separate from the hourly limit; GitHub answers 403 or 429.
- **Backoff:** waiting longer before each retry.

## Open questions

- [x] Should an LLM outage fail the job (fail closed, as in AC01) or pass it with a warning (fail open)? **Decided 2026-12-01:** fail closed, so a missed review is never mistaken for a clean one; teams that prefer to pass set `fail-on: never`.
- [x] Are the size caps right (`max-files: 300`, `max-diff-lines: 5000`)? **Decided 2026-12-01:** yes for v1; revisit with eval and dogfood data.

## History

- 2026-12-01: Created during review, to cover LLM errors, GitHub rate limits and very large pull requests.
- 2026-12-01: ACs approved by the product owner; open questions decided with the suggested answers.
- 2026-12-01: Changed by owner-accepted recommendation (docs/PROGRESS.md owner question 10): AC01 and AC02, a `retry-after` wait is capped at 300 seconds.
- 2026-12-02: Moved from the fspec-review repo into this repo as `review/` ([D0038](../../../docs/decisions/0038-review-is-free-and-in-specone.md)); front matter paths now start with `review/`; "decision 000N" here means [`docs/decisions/review/`](../../../docs/decisions/review/). ACs unchanged.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
