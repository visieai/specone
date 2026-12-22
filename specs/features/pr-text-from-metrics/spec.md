---
id: PR-TEXT-FROM-METRICS
title: The CLI writes the review counts of pr.md and the change note
status: draft
owner: akmamun
app: cli
code: []
tests: []
depends_on: [CLI-METRICS, SKILL-DONE, CLI-WORKFLOW]
last_reviewed: 2026-12-22
---

# The CLI writes the review counts of pr.md and the change note

## Purpose

The done step writes the `## Review` section of `pr.md` by hand from the `summary` of `specone metrics record` (`plugin/skills/done/SKILL.md` steps 5 and 6). In the v0.31.0 batch several `pr.md` files said "no findings" while their specs had fixed findings. They were fixed by hand. With this spec the CLI gives the exact Review line, and the done step copies it into `pr.md` and the change note. The done guard refuses a `pr.md` whose line does not match the recorded findings.

## Users and scenarios

- A reader of a PR sees the real number of findings, including fixed, waived and accepted ones.
- The done step copies one line instead of counting.
- A hand-edited or stale `pr.md` stops the move to done with a message that names the expected line.

## Requirements

- When `specone metrics record` runs, the system shall return the exact Review line built from the recorded findings.
- When the done step writes `pr.md` and the change note, the system shall use that line unchanged.
- When a spec moves to done with a `pr.md` whose Review line differs from the line built from `review.sarif`, or whose `metrics.json` counts differ from `review.sarif`, the system shall refuse the move.

## Acceptance criteria

### PR-TEXT-FROM-METRICS-AC01: metrics record returns the Review line

- **Given** a spec with `review.sarif` (or none)
- **When** `specone metrics record <ID> --json` runs
- **Then** its result has `review_text`, one line built only from the findings `summary`
- **And** it is `Review: no findings.` when there are none, also with no `review.sarif`
- **And** else it is `Review: <n> <finding|findings>; by severity: blocker <a>, major <b>, minor <c>, nit <d>; by lens: <lens> <count>, ...; open <o>, fixed <f>, waived <w>, accepted <x>.`
- **And** the count word is `finding` for exactly 1, else `findings`; every severity and status is printed, also when 0
- **And** each lens with a count above 0 is listed, sorted by code point (task and ac-tested findings included)
- **And** for example, one waived security major and one accepted task minor give `Review: 2 findings; by severity: blocker 0, major 1, minor 1, nit 0; by lens: security 1, task 1; open 0, fixed 0, waived 1, accepted 1.`
- **And** a spec whose findings are all waived, accepted or fixed still shows them
- **And** `review_text` is not stored in `metrics.json` (it is computed from its summary, so a re-run keeps the file byte for byte); `docs/schemas/metrics-1.schema.json` names the field

### PR-TEXT-FROM-METRICS-AC02: The done step copies the line

- **Given** the done step after `specone metrics record <ID> --json`
- **When** it writes `pr.md` (step 6) and the change note (step 2)
- **Then** in `pr.md`, the first non-empty line after the first line that is exactly `## Review` is `review_text` exactly; text may follow it in that section
- **And** the change-note template (`plugin/templates/change-note.md` and its generated skill copy `plugin/cli/src/specone/templates/skills/specone-done/references/change-note.md`) has a line `- Review: {{REVIEW}}`
- **And** that line is filled with `review_text` minus its leading `Review: `; the skill never counts findings itself
- **And** because the change note is written before metrics in today's order, step 5 (metrics) runs before steps 2 and 6 write their Review lines

### PR-TEXT-FROM-METRICS-AC03: The done guard refuses wrong counts

- **Given** `specone state set <ID> done` and `_done_guard` in `plugin/cli/src/specone/workflow.py`
- **When** the spec folder has `pr.md`
- **Then** the move is refused with the forceable code `done_review_counts` in each of these cases
- **And** the first non-empty line after the first line that is exactly `## Review` differs from the line built from the current `review.sarif`; the message names the expected line
- **And** `pr.md` has no `## Review` line, or that section is empty
- **And** `metrics.json` is missing, unreadable or not valid JSON, or has no summary; the message names the file and `specone metrics record <ID>`
- **And** the summary's `findings` lacks `by_severity`, `by_lens` or `by_status`; the message names the file and `specone metrics record <ID>`
- **And** `summary.findings` in `metrics.json` (`by_severity`, `by_lens` and `by_status`) differs from the counts built from the current `review.sarif`, for example a finding recorded after `metrics record`
- **And** `pr.md` cannot be read or is not UTF-8; the message names the file
- **And** a matching `pr.md`, including `Review: no findings.` with no `review.sarif`, adds no refusal; a spec folder with no `pr.md` adds no refusal from this check
- **And** an invalid `review.sarif` keeps today's guard behaviour, and this check adds no second refusal

## Constraints and non-goals

- Amends SKILL-DONE-AC04 (the Review section comes from `review_text`; metrics run before the change note), CLI-METRICS-AC02 (the record result has `review_text`) and CLI-WORKFLOW-AC03 (a new done refusal); each gets a History line.
- Both lanes: a quick-lane spec runs the same done step, so it gets the same `review_text`, the same `pr.md` and change-note line, and the same `done_review_counts` check. The quick lane has no exemption.
- The guard checks the change note's line only through the skill (AC02); the guard checks `pr.md` alone, because a change note's file name varies (`-2`, `-3`) and older notes must never be rewritten.
- No `pr.md` means no check: specone used without the done skill writes no PR text, and refusing would block plain CLI use. The done skill always writes `pr.md` (SKILL-DONE-AC04), so the check always runs on the done-skill path.
- On `done_review_counts` the done step stops like any other refusal (SKILL-DONE-AC01). The next run re-records metrics and rewrites `pr.md`, which clears it. Only a human may pass `--force`.
- A heading such as `## Reviews` or `## review` does not count as the Review section. A second `## Review` heading is ignored; only the first counts.
- Whitespace at the end of the Review line is ignored when comparing; any other difference refuses.
- No new user command and no new dependency; `review_text` is an output field of an existing command. `pr.md` files of done specs are not rewritten.

## Glossary

- **Review line**: the first non-empty line under `## Review` in `pr.md`; it gives the finding counts.
- **Done guard**: the CLI checks that run before a spec may move to done (CLI-WORKFLOW-AC03).
- **Change note**: the file `changes/<date>-<slug>.md` written when a spec is done.
- **Lens**: the review angle that found a finding, such as security or task.
- **Severity**: how serious a finding is: blocker, major, minor or nit.
- **Finding status**: open, fixed, waived (closed by the owner with a reason) or accepted (risk accepted by the owner).
- **Forceable**: a refusal that `--force` can override.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-22: Created (v0.32 plan item F2).
- 2026-12-22: Spec review applied: exact line format ("1 finding"), quick lane checked the same way, guard failure cases, both template copies.
