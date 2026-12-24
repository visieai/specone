---
id: FINDING-SAME-AS
title: A review can re-report a known finding under its ID
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/findings.py, plugin/skills/review/SKILL.md, docs/schemas/, docs/cli-json.md, plugin/agents/reviewer-security.md, plugin/agents/reviewer-spec-compliance.md, plugin/cli/src/specone/templates/skills/specone-review/SKILL.md, plugin/cli/src/specone/templates/skills/specone-review/references/reviewer-security.md, plugin/cli/src/specone/templates/skills/specone-review/references/reviewer-spec-compliance.md, plugin/cli/src/specone/templates/skills/specone-security/references/reviewer-security.md, plugin/cli/src/specone/templates/skills/specone-verify/references/reviewer-spec-compliance.md]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [CLI-FINDINGS, FINDINGS-CLOSE]
last_reviewed: 2026-12-24
---

# A review can re-report a known finding under its ID

## Purpose

`specone findings add` matches a reported finding to a stored one by lens,
slug, file and AC. Reviewers choose the slug, so the same problem reported
again with other words gets a new ID (on 2026-12-09, F8 came back as F12 and
F9 as F13), and the old one stays open. This change lets a review say which
stored finding it is re-reporting.

## Acceptance criteria

### FINDING-SAME-AS-AC01: A re-reported finding keeps its ID

- **Given** a stored open or fixed finding `F8`
- **When** a review run (same lens and, for a per-task review, same task)
  records a finding with `"same_as": "F8"` and the same file (or no file on
  both)
- **Then** `F8` takes the reported slug, line, AC, summary, severity and other
  fields, is reopened if it was fixed, and counts as reported in that run, so
  the close step does not mark it fixed; no new ID is added, and later runs
  match it by its new key
- **And** an item with `"fixed": true` and `same_as` records a fixed claim
  on that finding instead of reporting it again (FIX-FIRST-AC01)

### FINDING-SAME-AS-AC02: A wrong same_as is refused before any change

- **Given** a run where any `same_as` is not a string `F<number>` (null counts
  as absent), names no stored finding, names one of another lens, file or
  task, names a waived or accepted finding, is used twice in the run, or would
  give `F8` the key of another stored finding
- **When** `specone findings add` runs
- **Then** it checks every `same_as` before writing anything, exits 2 with the
  `specone.error/1` code `bad_same_as` naming the reported finding and the
  reason, and records nothing from that run

### FINDING-SAME-AS-AC03: The review step passes known IDs

- **Given** the review skill and its portable copies
- **When** a review runs
- **Then** the skill gives each reviewer the open findings' IDs from
  `specone findings scope` (or `findings list`) and tells it to set `same_as`
  when it reports one of them again; a test checks both instructions in every
  copy

## Constraints and non-goals

- Without `same_as`, matching works exactly as today.
- The findings input schema and `docs/cli-json.md` gain the optional
  `same_as` field (additive); a test checks old input still validates.
- No new dependency.

## History

- 2026-12-09: Created (owner: "draft all" follow-ups after v0.17.0).
- 2026-12-09: Spec review applied: counts as reported for the close step, task scope, collision and duplicate refused, all checks before writing, error shape, ID source and portable copies.
- 2026-12-09: Done (full lane); change note changes/2026-12-09-finding-same-as.md.
- 2026-12-23: AC02 amended by APPROVE-PR (owner-approved with that spec). AC text unchanged.
- 2026-12-23: Amended by FIX-FIRST-AC01: FINDING-SAME-AS-AC01: `same_as` with `"fixed": true` records a fixed claim instead of a re-report. Applies only through `specone amend` after the owner approves FIX-FIRST. AC text unchanged.
- 2026-12-23: Changed by FIX-FIRST-AC01: FINDING-SAME-AS-AC01 gets an And: `same_as` with `"fixed": true` records a fixed claim instead of a re-report.
- 2026-12-23: FINDING-SAME-AS-AC01 amended: FIX-FIRST (approved): a reviewer's evidenced fixed claim, confirmed by a full two-lens review at a newer commit, closes an unchanged-file finding; findings store seen_commit and fix_claim; same_as with "fixed": true records a claim.
- 2026-12-24: Done (full lane); change note changes/2026-12-24-finding-same-as.md.
