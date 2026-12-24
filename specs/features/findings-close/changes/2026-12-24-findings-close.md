# Change note: A finding closes only when its code changed, and says which review closed it (FINDINGS-CLOSE)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/findings-close/spec.md`
- Commit range: 3eca7329..HEAD
- Review: no findings.

## What changed

Amended in v0.32 only. AC01 gets two Ands: an unreported `drift_ac` finding closes when that AC's text changed since it was last reported (DRIFT-CHECK-AC03), and a finding kept open as `file unchanged` closes on a fixed claim confirmed by a full two-lens review at a newer commit (FIX-FIRST-AC01). AC04 follows WAIVE-ONE: `findings accept` is removed, old accepted findings read as waived, and waive takes `--type` and several findings. The behavior was built and proven by those specs.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| FINDINGS-CLOSE-AC01 | changed | plugin/cli/tests/test_findings_close.py |
| FINDINGS-CLOSE-AC02 | unchanged | plugin/cli/tests/test_findings.py, plugin/cli/tests/test_findings_close.py |
| FINDINGS-CLOSE-AC03 | unchanged | plugin/cli/tests/test_findings_close.py |
| FINDINGS-CLOSE-AC04 | changed | plugin/cli/tests/test_findings_close.py |
| FINDINGS-CLOSE-AC05 | unchanged | plugin/cli/tests/test_findings_close.py |
| FINDINGS-CLOSE-AC06 | unchanged | plugin/cli/tests/test_findings_close.py |

## Decisions made during the work

- Owner approvals of DRIFT-CHECK, FIX-FIRST and WAIVE-ONE (2026-12-23): AC01 and AC04 amended.
- Waivers: none. Forced moves: none.

## Follow-ups

- None.
