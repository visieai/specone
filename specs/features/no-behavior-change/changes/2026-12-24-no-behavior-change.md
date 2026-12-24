# Change note: A fix with no behavior change waives only the red/green guard (NO-BEHAVIOR-CHANGE)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/no-behavior-change/spec.md`
- Commit range: 3eca73295cf4..HEAD (full lane)
- Review: no findings.

## What changed

v0.32 amended NO-BEHAVIOR-CHANGE-AC03 only (owner decision 2026-12-23, audit). A spec-scoped green run (`scope: "spec"` or the resolved `test_spec`, RUN-SCOPE) now satisfies `--no-behavior-change`, as the red/green guard counts it; the `green_missing` refusal names the testrun command the skills use.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| NO-BEHAVIOR-CHANGE-AC01: Only the red/green guard is waived | unchanged | plugin/cli/tests/test_no_behavior_change.py |
| NO-BEHAVIOR-CHANGE-AC02: Other refusals still apply | unchanged | plugin/cli/tests/test_no_behavior_change.py |
| NO-BEHAVIOR-CHANGE-AC03: A passing green run is still needed | changed | plugin/cli/tests/test_no_behavior_change.py |
| NO-BEHAVIOR-CHANGE-AC04: The flag is checked | unchanged | plugin/cli/tests/test_no_behavior_change.py |
| NO-BEHAVIOR-CHANGE-AC05: Fix steps use it | unchanged | plugin/cli/tests/test_no_behavior_change.py, plugin/cli/tests/test_skill_verify.py |

## Decisions made during the work

- Owner decision 2026-12-23 (audit): AC03 amended; re-approved, then rebuilt (commit c2d74c23).
- No waivers, no forced moves, no new dependency.

## Follow-ups

- None.
