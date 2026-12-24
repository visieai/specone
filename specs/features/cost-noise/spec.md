---
id: COST-NOISE
title: Cost and noise controls
status: draft
owner: akmamun
app: action
code: []
tests: []
depends_on: [REVIEW-CHECKS]
last_reviewed: 2026-12-01
---

# Cost and noise controls

## Purpose

Too many comments is the top complaint about AI reviewers, and unbounded
token use makes them expensive. specone-review posts few comments, only the
ones that matter and that a second pass confirms. It sends the AI only what
it needs, stops at a budget, and reports what each run cost.

## Users and scenarios

- A team lead wants at most 10 comments per review, highest severity first.
- A maintainer caps each run at one dollar.
- A developer sees how much each review cost in the summary.

## Requirements

- When a finding is below `min-severity`, the system shall not post it inline and shall count it in the summary.
- When there are more findings than `max-comments`, the system shall post the most severe and list the rest in the summary.
- When `reproduce` is 2, the system shall post an LLM finding only when a second independent pass finds it too.
- When the worst-case cost of the next LLM call would pass `budget-usd`, or its input would pass `max-input-tokens`, the system shall not make it and shall post a partial review.
- When a run ends, the system shall report its cost.

## Acceptance criteria

### COST-NOISE-AC01: Minimum severity

- **Given** `min-severity: major` and findings of every severity
- **When** the review is posted
- **Then** only blocker and major findings are inline comments; minor and nit are counted in the summary only

### COST-NOISE-AC02: Comment limit

- **Given** `max-comments: 10` and 14 findings at or above `min-severity`
- **When** the review is posted
- **Then** the 10 most severe are inline comments (ties broken by file path, then line), and the other 4 are listed in the summary

### COST-NOISE-AC03: Two-pass reproduction

- **Given** `reproduce: 2`
- **When** the LLM checks run
- **Then** two independent passes run, and a finding is posted only when both report the same fingerprint, or the same AC and location
- **And** a finding from one pass only is listed in a collapsed "unconfirmed" part of the summary; deterministic findings skip this; `reproduce: 1` runs one pass

### COST-NOISE-AC04: Budget stops

- **Given** a `budget-usd` and a `max-input-tokens` limit
- **When** the next LLM call is about to be made
- **Then** its worst-case cost is computed as input tokens (counted before the call, scaled up by the largest ratio of reported to counted input tokens seen so far) × the highest input price (base or cache-write) + `max_tokens` × output price, where every call sets `max_tokens` (its output cap)
- **And** the call is made only if cost spent so far + that worst-case cost ≤ `budget-usd`, and input tokens sent so far + its input tokens ≤ `max-input-tokens`; otherwise it is not made and the review is posted as partial, with a note listing the ACs that were not reviewed
- **And** so the run's reported cost never exceeds `budget-usd`, except with `llm-provider: openai`, whose input count is an estimate (REVIEW-HARDEN-AC05), so a run may pass either limit by at most one call; for a model missing from the price table only `max-input-tokens` is enforced, and the summary says so

### COST-NOISE-AC05: Only what is needed goes to the AI

- **Given** a touched AC
- **When** its prompt is built
- **Then** the prompt holds only that AC's text, its spec's changed hunks, its linked tests and the stack summary from specone, never whole unrelated files
- **And** the same stable prefix (instructions, the spec text and the spec's changed hunks) is sent first, so provider prompt caching can apply

### COST-NOISE-AC06: Cost reported

- **Given** any finished run
- **When** the action ends
- **Then** `cost-usd` and the summary show the run's cost from the provider's reported token counts and the release's price table
- **And** for a model missing from the price table, the token counts are shown and the cost says "unknown"

## Constraints and non-goals

- No learning from reactions or votes in v1; acceptance per lens is measured by the eval suite (EVAL-SUITE).
- Using a cheaper model for the first pass is allowed by the design but not required in v1.

## Glossary

- **Pass:** one independent run of the LLM checks over the same input.
- **Prompt caching:** a provider feature that charges less for a repeated prompt prefix.

## Open questions

- [x] Are the defaults in ACTION-IO-AC02 right: `budget-usd: 1.00` (US dollars per run) and `max-input-tokens: 200000`? **Decided 2026-12-01:** yes for v1; revisit with the eval suite's cost data.

## History

- 2026-12-01: Created.
- 2026-12-01: Review fixes: AC04 checks the worst-case cost (output cap `max_tokens`) before each call, so the budget test is exact.
- 2026-12-01: ACs approved by the product owner; open questions decided with the suggested answers.
- 2026-12-02: Moved from the fspec-review repo into this repo as `review/` ([D0038](../../../docs/decisions/0038-review-is-free-and-in-specone.md)); front matter paths now start with `review/`; "decision 000N" here means [`docs/decisions/review/`](../../../docs/decisions/review/). ACs unchanged.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-21: Changed by REVIEW-HARDEN ([D0056](../../../docs/decisions/0056-v030-owner-choices.md) item 5): the stable prefix (AC05) is now the instructions, the spec text and the spec's changed hunks; with `llm-provider: openai` the input count for AC04 is an estimate (bytes divided by 3), so a run may pass a limit by at most one call. AC text unchanged.
- 2026-12-23: AC04 updated to today's behavior before baseline approval: the worst case uses the highest input price and the largest reported-to-counted input ratio seen, and with `llm-provider: openai` a run may pass a limit by at most one call (REVIEW-HARDEN-AC05).
- 2026-12-23: AC05 updated to today's behavior before baseline approval: the stable prefix holds the spec's changed hunks too (REVIEW-HARDEN-AC04).
