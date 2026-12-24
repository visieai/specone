---
id: PR-TEXT-FROM-METRICS
title: The CLI writes the review counts of pr.md and the change note
status: active
owner: akmamun
app: cli
code: []
tests: []
depends_on: [CLI-METRICS, SKILL-DONE]
last_reviewed: 2026-12-24
---

# The CLI writes the review counts of pr.md and the change note

## Purpose

The done step writes the `## Review` section of `pr.md` by hand from the `summary` of `specone metrics record` (`plugin/skills/done/SKILL.md` steps 5 and 6). In the v0.31.0 batch several `pr.md` files said "no findings" while their specs had fixed findings. They were fixed by hand. With this spec the CLI gives the exact Review line, and the done step copies it into `pr.md` and the change note.

## Users and scenarios

- A reader of a PR sees the real number of findings, including fixed, waived and accepted ones.
- The done step copies one line instead of counting.

## Requirements

- When `specone metrics record` runs, the system shall return the exact Review line built from the recorded findings.
- When the done step writes `pr.md` and the change note, the system shall use that line unchanged.

## Acceptance criteria

### PR-TEXT-FROM-METRICS-AC01: metrics record returns the Review line

- **Given** a spec with `review.sarif` (or none)
- **When** `specone metrics record <ID> --json` runs
- **Then** its result has `review_text`, one line built only from the findings `summary`
- **And** it is `Review: no findings.` when there are none, also with no `review.sarif`
- **And** else it is `Review: <n> <finding|findings>; by severity: blocker <a>, major <b>, minor <c>, nit <d>; by lens: <lens> <count>, ...; open <o>, fixed <f>, waived <w>.`, followed, when `<w>` is above 0, by ` Waived: false-positive <a>, accepted-risk <b>, wont-fix <c>.` (WAIVE-ONE-AC02)
- **And** the count word is `finding` for exactly 1, else `findings`; every severity and status is printed, also when 0
- **And** each lens with a count above 0 is listed, sorted by code point (task and ac-tested findings included)
- **And** for example, one security major waived as false-positive and one task minor waived as accepted-risk give `Review: 2 findings; by severity: blocker 0, major 1, minor 1, nit 0; by lens: security 1, task 1; open 0, fixed 0, waived 2. Waived: false-positive 1, accepted-risk 1, wont-fix 0.`
- **And** a spec whose findings are all waived or fixed still shows them
- **And** `review_text` is not stored in `metrics.json` (it is computed from its summary, so a re-run keeps the file byte for byte); `docs/schemas/metrics-1.schema.json` names the field

### PR-TEXT-FROM-METRICS-AC02: The done step copies the line

- **Given** the done step after `specone metrics record <ID> --json`
- **When** it writes `pr.md` (step 6) and the change note (step 2)
- **Then** in `pr.md`, the first non-empty line after the first line that is exactly `## Review` is `review_text` exactly; text may follow it in that section
- **And** the change-note template (`plugin/templates/change-note.md` and its generated skill copy `plugin/cli/src/specone/templates/skills/specone-done/references/change-note.md`) has a line `- Review: {{REVIEW}}`
- **And** that line is filled with `review_text` minus its leading `Review: `; the skill never counts findings itself
- **And** because the change note is written before metrics in today's order, step 5 (metrics) runs before steps 2 and 6 write their Review lines

## Constraints and non-goals

- Amends SKILL-DONE-AC04 (the Review section comes from `review_text`; metrics run before the change note) and CLI-METRICS-AC02 (the record result has `review_text`); each gets a History line.
- Both lanes: a quick-lane spec runs the same done step, so it gets the same `review_text` and the same `pr.md` and change-note line.
- A heading such as `## Reviews` or `## review` does not count as the Review section. A second `## Review` heading is ignored; only the first counts.
- No done-guard check of the Review line (owner decision 2026-12-22): the CLI builds the line and the skill copies it, so a guard that counts again adds code for little gain.
- No new user command and no new dependency; `review_text` is an output field of an existing command. `pr.md` files of done specs are not rewritten.

## Glossary

- **Review line**: the first non-empty line under `## Review` in `pr.md`; it gives the finding counts.
- **Change note**: the file `changes/<date>-<slug>.md` written when a spec is done.
- **Lens**: the review angle that found a finding, such as security or task.
- **Severity**: how serious a finding is: blocker, major, minor or nit.
- **Finding status**: open, fixed, waived (closed by the owner with a reason) or accepted (risk accepted by the owner).

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-22: Created (v0.32 plan item F2).
- 2026-12-22: Spec review applied: exact line format ("1 finding"), quick lane checked the same way, guard failure cases, both template copies.
- 2026-12-22: Amended (owner decision 2026-12-22): AC03 (the `done_review_counts` guard) dropped; the CLI still builds the Review line and the done step copies it.
- 2026-12-23: PR-TEXT-FROM-METRICS-AC01 amended: WAIVE-ONE: accepted is no longer a status; waivers counted by type
- 2026-12-23: PR-TEXT-FROM-METRICS-AC01 amended: WAIVE-ONE (2026-12-23): accept removed; waive takes --type and several findings; help lists commands only
- 2026-12-24: Done (full lane); change note changes/2026-12-24-pr-text-from-metrics.md.
