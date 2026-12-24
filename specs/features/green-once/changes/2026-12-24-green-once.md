# Change note: One full green run at a commit proves green for every spec (GREEN-ONCE)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/green-once/spec.md`
- Commit range: 3eca7329..HEAD
- Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 1, fixed 0, waived 0.

## What changed

`specone testrun <ID> --phase green --skip-proven` now records a green run marked `proven_by` when another spec has a clean passing run of the same command, in the same folder, at the current commit. A failed run of that command at that commit, by any spec, spoils the reuse. The `--no-behavior-change` move from `implementing` counts such an unspoiled reused green run, and the no-behavior fix steps in the skills reuse it. Expected outcome: one full-suite green run per commit instead of one per spec.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| GREEN-ONCE-AC01 | new | plugin/cli/tests/test_done_lean.py, plugin/cli/tests/test_fix_batch_two.py, plugin/cli/tests/test_green_once.py |
| GREEN-ONCE-AC02 | new | plugin/cli/tests/test_green_once.py |
| GREEN-ONCE-AC03 | new | plugin/cli/tests/test_green_once.py |
| GREEN-ONCE-AC04 | new | plugin/cli/tests/test_green_once.py, plugin/cli/tests/test_skill_verify.py |

## Decisions made during the work

- Owner: all 8 improvements in v0.32 (2026-12-23). DONE-LEAN-AC02 amended to allow `--phase green` (40ee65c2).
- Review F1 (minor, open): FIX-BATCH-TWO-AC01 still described `--phase green --skip-proven` as a usage error. Commit 28b76728 updated that AC text to `--phase red`; the finding stays open in `review.sarif`. No waivers, no forced moves.

## Follow-ups

- Close GREEN-ONCE F1 in `review.sarif` (FIX-BATCH-TWO-AC01 text updated in 28b76728).
