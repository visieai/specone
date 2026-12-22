# Token plan: measure, then cut where the proof stays the same

**Status: accepted 2026-12-12: steps 1 and 2 and the cheap wins go into v0.21.0 (specs H and D); step 3 (the paid D0050 A/B gate) and step 4 come after v0.21.0.** Update 2026-12-22: steps 3 and 4 are not scheduled; per the owner's lean-testing rule a paid A/B run happens only when the owner asks (see also 2026-12-22-harness-measure.md). First proposed the same day (owner: "token optimization plan"). Builds on D0050 and
`2026-12-06-leaner-standard-flow.md`. Under the feature freeze, steps 1
and 2 are measurement and fixes; steps 3 and 4 change defaults and need the
gate first.

## Problem

Token cost is known only from single builds (SKILL-TICKET: 16 agent runs,
332k subagent tokens for 2 ACs; D0050). D0050 item 8 (measure every build
the same way) and the item 4 gate (risk-based reviews after 3 A/B runs per
side per task) are still open, so no default can be cut with evidence. Two
audits on 2026-12-12 reached the same view: measure first, keep the
independent security pass.

## What stays (not up for cutting)

The spec review, the owner's AC approval, red/green proof, the security
reviewer on every change that touches input handling, auth, files, network
or secrets, and `make check` before done (D0050 item 4 of Decision).

## Plan, in order

1. **One measurement per build (D0050 item 8).** `specone metrics` records,
   per step: tokens (when the host shows them), agent runs, wall time,
   findings found and findings later proven wrong, and verify rounds. A
   short `specone metrics summary --json` gives medians per lane. No new
   dependency. Budget: none; this is a CLI fix to data already half
   recorded.
2. **Baselines.** Collect 5 comparable builds per lane from normal v0.21
   work (no paid eval runs; lean-testing rule). Record them in
   `docs/research/token-baseline-<date>.md`.
3. **The D0050 gate, then risk-based reviews.** Run the approved A/B (3 runs
   per side per task). Only if quality is the same (no missed blocker or
   major, same false-positive rate): low-risk changes (docs, tests only,
   one file under a size limit, no security-relevant path) get one combined
   review lens instead of two. Security-relevant changes keep two
   independent lenses.
4. **Smaller context, measured.** `specone context` already loads only the
   spec, its patterns (PATTERN-PATHS) and the stack. Measure the bytes each
   agent gets per step; cut the largest item only when step 3's quality
   check holds with the smaller context.

## Cheap wins with no quality risk (can go in v0.21 as fixes)

- ~~Re-use the last review when nothing changed since it~~: checked
  2026-12-12, the review step already does this in both lanes
  (`plugin/skills/review/SKILL.md`, `reuse`).
- Focused tests while iterating (`make test-spec SPEC=<ID>`, v0.20) and the
  full `make check` only at verify; say so in the implement step.
- Profile the slow CLI tests (`2026-12-09-follow-ups.md` item 6) before
  restructuring them.

## Decision (2026-12-12)

Accept steps 1 and 2 (measurement, part of v0.21 as fixes) and the cheap
wins; schedule step 3's paid A/B run after v0.21 ships. Suggested: accept.
