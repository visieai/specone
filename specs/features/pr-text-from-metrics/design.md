# Design: The CLI writes the review counts of pr.md and the change note (PR-TEXT-FROM-METRICS)

## Host plan

None.

## Approach

`specone metrics record` gains one output field, `review_text`, built by a
new pure function `review_text(summary)` in `metrics.py` from the summary's
`findings` (`by_severity`, `by_lens`, `by_status`). It is added to the
result data only, after the file is written, so `metrics.json` stays byte
for byte the same on a re-run. Severities and statuses print in the fixed
order of `SEVERITIES` and `STATUSES` (findings.py); lenses with a count
above 0 sort by code point. The done skill runs metrics first in its change
note step, fills the new `- Review: {{REVIEW}}` template line with
`review_text` minus `Review: `, and makes `review_text` the first line of
`## Review` in `pr.md`. Rejected: storing the line in `metrics.json` (spec:
computed, not stored); a done-guard check (AC03 dropped by the owner).
Risk: the done route skill size budget (SKILL-TRIM): the rule text goes in
`change-note-rules.md`, and the route text gets shorter.

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/metrics.py | `review_text()`; `record` output field | PR-TEXT-FROM-METRICS-AC01 |
| docs/schemas/metrics-1.schema.json | `review_text` (output only) | PR-TEXT-FROM-METRICS-AC01 |
| docs/cli-json.md | `specone.metrics/1` row names `review_text` | PR-TEXT-FROM-METRICS-AC01 |
| plugin/templates/change-note.md (+ generated copy) | `- Review: {{REVIEW}}` line | PR-TEXT-FROM-METRICS-AC02 |
| plugin/skills/done/SKILL.md, plugin/skills/done/change-note-rules.md (+ portable copies) | metrics before the change note; copy `review_text` | PR-TEXT-FROM-METRICS-AC02 |
| plugin/cli/tests/test_skill_done.py | SKILL-DONE-AC04 Review line and step order follow the amendment | PR-TEXT-FROM-METRICS-AC02 |
| specs/features/skill-done/spec.md, specs/features/cli-metrics/spec.md | History line for the amendment | PR-TEXT-FROM-METRICS-AC01, PR-TEXT-FROM-METRICS-AC02 |
| plugin/cli/tests/test_pr_text_from_metrics.py | new tests | PR-TEXT-FROM-METRICS-AC01, PR-TEXT-FROM-METRICS-AC02 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python `sorted` on `str` (code point order) | stdlib 3.11 | Python docs, sorting HOW TO |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for PR-TEXT-FROM-METRICS-AC01 and PR-TEXT-FROM-METRICS-AC02 (covers: PR-TEXT-FROM-METRICS-AC01, PR-TEXT-FROM-METRICS-AC02; reuse: `DoneCase` (plugin/cli/tests/test_skill_done.py), `skill_copies` (plugin/cli/tests/test_flow_trim.py))
- [x] 1.2 `review_text` in `metrics record`, schema and `docs/cli-json.md` (covers: PR-TEXT-FROM-METRICS-AC01; reuse: `summarize` (plugin/cli/src/specone/metrics.py), `SEVERITIES`, `STATUSES` (plugin/cli/src/specone/findings.py))
- [ ] 1.3 Done skill and change-note template copy `review_text`; History lines in SKILL-DONE and CLI-METRICS (covers: PR-TEXT-FROM-METRICS-AC02; reuse: done step 2 **Change note** (plugin/skills/done/SKILL.md))
