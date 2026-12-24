# Change note: Specs from before the state machine are not shown as waiting work (LEGACY-SPECS)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/legacy-specs/spec.md`
- Commit range: 3eca7329..6844407c
- Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 1, fixed 0, waived 0.

## What changed

Amended only in v0.32, no new behavior in this spec. A spec whose `state.json` holds only a baseline approval (state `draft`, empty history) is still legacy: `specone next` skips it (AC01) and `status` labels it (AC02). The behavior was built and tested by LEGACY-BASELINE.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| LEGACY-SPECS-AC01 | changed | `plugin/cli/tests/test_context.py`, `plugin/cli/tests/test_legacy_baseline.py`, `plugin/cli/tests/test_legacy_specs.py` |
| LEGACY-SPECS-AC02 | changed | `plugin/cli/tests/test_legacy_baseline.py`, `plugin/cli/tests/test_legacy_specs.py`, `plugin/cli/tests/test_workflow.py` |
| LEGACY-SPECS-AC03 | unchanged | `plugin/cli/tests/test_legacy_specs.py` |
| LEGACY-SPECS-AC04 | unchanged | `plugin/cli/tests/test_lost_state.py` |

## Decisions made during the work

- Waivers: none.

## Follow-ups

- F1 (minor) stays open from the review.
