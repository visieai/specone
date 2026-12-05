---
id: REVIEW-CHECKS
title: The spec checks and optional correctness check
status: draft
owner: akmamun
app: action
code: []
tests: []
depends_on: [REVIEW-MAP]
last_reviewed: 2026-12-01
---

# The spec checks and optional correctness check

## Purpose

These checks are what make specone-review different. For every touched AC
they ask: is it tested, is it implemented, did the change add something no
AC asked for, and do the code and spec still agree? A small correctness
check for likely bugs can be turned on too. Each finding must show its
evidence, so a reader can check it quickly.

## Users and scenarios

- A developer forgets the test for LOGIN-AC02 and gets one clear comment.
- A developer adds an admin endpoint no spec mentions; the review asks
  which AC needs it.
- A reviewer edits an approved AC without re-approval; the review flags it
  as a blocker.

## Requirements

- When a touched AC has no test that mentions its ID, the system shall report an `ac-tested` finding without calling the LLM.
- When a touched AC is reviewed, the system shall ask the model for a verdict: implemented, partly, not implemented or unclear.
- When the model marks a changed hunk as behavior no touched AC asks for, the system shall report an `unrequested-change` finding.
- When an AC approved on the base branch changed without re-approval, the system shall report a blocker `spec-drift` finding without calling the LLM.
- When the model says changed code contradicts an AC, the system shall report a major `spec-drift` finding.
- When `correctness: true` is set, the system shall also report likely bugs that the model returns for changed lines.
- When a finding has no evidence, the system shall drop it.

## Acceptance criteria

These ACs test what the system does with the model's reply, using a stubbed
model. How good the model's judgment is (for example, that a rename is not
flagged) is measured by the corpus labels in EVAL-SUITE.

### REVIEW-CHECKS-AC01: ac-tested

- **Given** a touched AC that no test at head mentions, according to `specone trace --json`
- **When** the checks run
- **Then** an `ac-tested` finding of severity major names the AC and cites the trace result as evidence
- **And** no LLM call is made for this check

### REVIEW-CHECKS-AC02: ac-implemented

- **Given** a stubbed model that returns verdict `partly` for LOGIN-AC02 with hunk H as evidence
- **When** the checks run
- **Then** LOGIN-AC02 gets the verdict `partly`, and an `ac-implemented` finding of severity major quotes the AC text and is placed as an inline comment on a line in hunk H
- **And** `not implemented` gives the same kind of finding; `implemented` and `unclear` give no finding; the verdict is shown in the AC table

### REVIEW-CHECKS-AC03: unrequested-change

- **Given** a stubbed model that marks hunk H as `unrequested` with a reason
- **When** the checks run
- **Then** an `unrequested-change` finding of severity major is placed on a line in hunk H and asks which AC needs the change
- **And** a hunk the model marks `no-behavior-change` gives no finding

### REVIEW-CHECKS-AC04: spec-drift

- **Given** an AC that is approved on the base branch (the base state file `<spec folder>/state.json` has `approval.ac_hashes[<AC ID>]`) and whose AC hash at head differs from it
- **When** the checks run
- **Then** if head has no approval with the matching hash (that is, `specone validate --json` at head reports `approval_stale` for that spec), a `spec-drift` finding of severity blocker is reported for that AC, with no LLM call
- **And** on a pull request from a fork, which controls its head state file, a head approval counts only when the base approval already holds the AC's head hash; a pull request from a branch of the same repository was pushed by a user with write access, so its head approval counts
- **And** given a stubbed model that returns `contradicts` for an AC with hunk H, a `spec-drift` finding of severity major is placed on a line in hunk H

### REVIEW-CHECKS-AC05: Optional correctness

- **Given** `correctness: true` and a stubbed model that returns a bug on a changed line with an input that would fail
- **When** the checks run
- **Then** a `correctness` finding is reported on that line, showing the failing input; a returned bug without a failing input, or not on a changed line, is dropped
- **And** with the default `correctness: false` no correctness prompt is sent

### REVIEW-CHECKS-AC06: Every finding has evidence

- **Given** any finding from any check
- **When** it is recorded
- **Then** it has lens, rule, severity, summary, evidence, and either file and line or an AC ID, and it passes the specone findings format check
- **And** a finding without evidence, or with a file or line outside the diff, is dropped and counted in the run log

## Constraints and non-goals

- The model gets no tools; it only reads the text it is given (decision 0003).
- Style, naming and formatting comments are out of scope.
- Severities follow specone's findings format: blocker, major, minor, nit.

## Glossary

- **Lens:** one kind of check, such as `ac-tested`; it becomes the first part of the SARIF `ruleId`.
- **Evidence:** a file and lines, a quoted AC, or a trace result that shows the finding is true.
- **Approved on base:** the base branch's specone state file holds an approval hash for that AC (specone CLI-APPROVE-AC01).
- **Stubbed model:** a fake LLM that returns a fixed reply, used in tests.

## Open questions

- [x] Should `unrequested-change` be major (shown by default) or minor (hidden by default)? **Decided 2026-12-01:** major, because it is the main difference from other reviewers; revisit with eval precision data.

## History

- 2026-12-01: Created.
- 2026-12-01: Review fixes: AC02 to AC05 test the system against a stubbed model reply, and quality claims moved to EVAL-SUITE; "approved" and "re-approval" now follow specone's approval hashes and `approval_stale` (AC04).
- 2026-12-01: ACs approved by the product owner; open questions decided with the suggested answers.
- 2026-12-01: Changed by owner-accepted recommendation (docs/PROGRESS.md owner question 17): AC04, a re-approval in a fork's head state file does not count unless the base approval already holds the AC's head hash.
- 2026-12-02: Moved from the fspec-review repo into this repo as `review/` ([D0038](../../../docs/decisions/0038-review-is-free-and-in-specone.md)); front matter paths now start with `review/`; "decision 000N" here means [`docs/decisions/review/`](../../../docs/decisions/review/). ACs unchanged.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-05: Changed by owner decision D0045 (per-spec files in the spec folder): AC04, the base state file is `<spec folder>/state.json`; no fallback to the old path.
