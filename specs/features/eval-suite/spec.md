---
id: EVAL-SUITE
title: Evaluation suite for review quality and stability
status: draft
owner: akmamun
app: action
code: [review/src/specone_review/evalsuite/*.py, review/evals/README.md]
tests: [review/tests/test_eval_suite.py]
depends_on: [REVIEW-CHECKS, FINDINGS-STORE, REVIEW-INCREMENTAL, COST-NOISE]
last_reviewed: 2026-12-01
---

# Evaluation suite for review quality and stability

## Purpose

We claim specone-review gives better, more stable reviews than other tools.
The evaluation suite proves or disproves this with numbers. It runs the
review on pull requests with known, seeded problems and on clean ones,
compares it with two baselines, and publishes the results, losses
included (specone D0030). It is the gate for v1 release.

## Users and scenarios

- The lead engineer runs the suite before each release.
- The owner reads the published results to decide on the v1 release.

## Requirements

- When the suite runs, the system shall review every pull request in the corpus without calling GitHub.
- When the suite finishes, the system shall report precision, recall, verdict accuracy, comments, cost and time per pull request.
- When the suite runs the stability tests, the system shall report every re-raised finding and the agreement rate between fresh runs.
- When the suite runs, the system shall run the same corpus through the baselines.
- When results are final, the system shall write them to `docs/research/eval-results.md`.

## Acceptance criteria

### EVAL-SUITE-AC01: Seeded corpus

- **Given** the corpus folder
- **When** a person inspects it
- **Then** it holds recorded pull requests (base, head, specs) for each seeded defect type: AC test deleted, AC implemented wrongly, unrequested behavior added, approved AC changed; plus clean pull requests, some of which only rename or reformat code
- **And** each has a label file listing the findings a human expects (AC, lens, file and line range); a clean pull request's label file lists none, so a rename must not get an `unrequested-change` comment

### EVAL-SUITE-AC02: Quality metrics and gate

- **Given** the corpus and a model and API key
- **When** the suite runs with one command
- **Then** it runs the whole corpus K = 3 times and reports, as the median of the 3 runs: precision of posted comments, recall per defect type, AC verdict accuracy against labels, comments, cost and time per pull request
- **And** a posted comment is correct when it matches a labelled finding (same AC, same lens, same file and an overlapping line range); a comment that matches no label counts as wrong, so no person has to judge comments during a run
- **And** the suite fails unless median precision is at least 80%, median recall is at least 60% for every defect type, and every clean pull request gets a median of 0 comments

### EVAL-SUITE-AC03: Stability with reuse on

- **Given** the corpus, with reuse on (REVIEW-INCREMENTAL-AC04)
- **When** each pull request is reviewed twice at the same head SHA
- **Then** the second run makes 0 LLM calls and posts 0 new comments
- **And** an unrelated push (one that changes only files no spec covers) gets 0 new comments; moved code keeps its fingerprints; a waived finding is never posted again; the re-raised count is reported and must be 0

### EVAL-SUITE-AC04: Agreement with reuse off

- **Given** the corpus, with reuse off
- **When** each pull request is reviewed twice from scratch at the same head SHA
- **Then** the agreement rate is reported: fingerprints posted by both runs ÷ fingerprints posted by either run
- **And** the suite fails unless the agreement rate over the whole corpus is at least 80%

### EVAL-SUITE-AC05: Baselines

- **Given** the same corpus, model and key
- **When** the suite runs the baselines
- **Then** PR-Agent and a plain-prompt reviewer are scored with the same metrics and shown side by side with specone-review

### EVAL-SUITE-AC06: Published results

- **Given** a finished suite run
- **When** results are published
- **Then** `docs/research/eval-results.md` lists date, versions, model, corpus size and every metric, including cases where a baseline wins

### EVAL-SUITE-AC07: Runs offline from GitHub

- **Given** no GitHub token and no network access except the LLM provider
- **When** the suite runs
- **Then** it completes, using the recorded pull requests and a local stand-in for the GitHub API that records what would have been posted

## Constraints and non-goals

- Corpus pull requests are synthetic or from repos whose owners agreed; no customer code.
- Online metrics from real use (accepted, waived, ignored per lens) are v2.

## Glossary

- **Precision:** posted comments that match a labelled finding (same AC, lens, file and an overlapping line range) ÷ all posted comments.
- **Agreement rate:** fingerprints posted by both of two fresh runs ÷ fingerprints posted by either.
- **Recall:** the share of seeded defects that the review found.
- **Baseline:** another reviewer run on the same input for comparison.

## Open questions

- [x] Is 60% the right recall target per defect type (EVAL-SUITE-AC02)? **Decided 2026-12-01:** yes for v1; it guards against a reviewer that posts nothing to keep precision high.
- [x] Is 80% the right agreement target for two fresh runs (EVAL-SUITE-AC04), and is K = 3 enough runs for the gate? **Decided 2026-12-01:** yes for v1; raise both once the first results are in.
- [x] How big is the v1 corpus, and who labels it? **Decided 2026-12-01:** 30 pull requests (5 per defect type plus 10 clean), labelled by the lead engineer and spot-checked by the owner.

## History

- 2026-12-01: Created.
- 2026-12-01: Review fixes: precision matched against labels and gated on the median of 3 runs; stability split into reuse on (AC03) and reuse off agreement (AC04); rename-only clean pull requests added to the corpus. ACs renumbered (not yet approved).
- 2026-12-01: ACs approved by the product owner; open questions decided with the suggested answers.
- 2026-12-02: Moved from the fspec-review repo into this repo as `review/` ([D0038](../../../docs/decisions/0038-review-is-free-and-in-specone.md)); front matter paths now start with `review/`; "decision 000N" here means [`docs/decisions/review/`](../../../docs/decisions/review/). ACs unchanged.
- 2026-12-02: Users and scenarios: the results decide the v1 release, not a Marketplace listing or hosted App (the Action is free, [D0038](../../../docs/decisions/0038-review-is-free-and-in-specone.md)). ACs unchanged.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
