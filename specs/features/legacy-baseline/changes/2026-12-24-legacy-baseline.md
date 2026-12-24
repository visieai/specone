# Change note: One-time baseline approval for legacy specs (LEGACY-BASELINE)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/legacy-baseline/spec.md`
- Commit range: 3eca732..HEAD (on v032)
- Review: 1 finding; by severity: blocker 0, major 0, minor 0, nit 1; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## What changed

- `specone approve --baseline [IDs]` (owner only) records a one-time baseline approval for legacy specs and leaves them in `draft`; with no ID it covers every legacy spec.
- A spec that is not legacy, or a broken one, is refused with its own reason and nothing is written; a matching baseline is left as it is.
- A spec with only a baseline approval shows as `legacy` and stays out of `specone next`; guards and `specone amend` work for it (changed ACs go to `spec_review`).
- `context-1` and `approve-1` JSON schemas gain `approval.baseline`.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| LEGACY-BASELINE-AC01 | new | plugin/cli/tests/test_legacy_baseline.py |
| LEGACY-BASELINE-AC03 | new | plugin/cli/tests/test_legacy_baseline.py |
| LEGACY-BASELINE-AC04 | new | plugin/cli/tests/test_legacy_baseline.py |
| LEGACY-BASELINE-AC05 | new | plugin/cli/tests/test_legacy_baseline.py |
| LEGACY-BASELINE-AC06 | new | plugin/cli/tests/test_legacy_baseline.py |
| LEGACY-BASELINE-AC07 | new | plugin/cli/tests/test_legacy_baseline.py, plugin/cli/tests/test_owner_commands_cli.py |

## Decisions made during the work

- Owner put proposal P1 into v0.32 on 2026-12-23.
- Spec review folded AC02 (no ID) into AC01; redundancy pass cut `--dry-run`.
- No waivers and no forced moves.

## Follow-ups

- None.
