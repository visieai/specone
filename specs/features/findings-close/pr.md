feat(FINDINGS-CLOSE): A finding closes only when its code changed, and says which review closed it

## What changed

Amended in v0.32 only. AC01 gets two Ands: an unreported `drift_ac` finding closes when that AC's text changed since it was last reported (DRIFT-CHECK-AC03), and a finding kept open as `file unchanged` closes on a fixed claim confirmed by a full two-lens review at a newer commit (FIX-FIRST-AC01). AC04 follows WAIVE-ONE: `findings accept` is removed, old accepted findings read as waived, and waive takes `--type` and several findings. The behavior was built and proven by those specs.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| FINDINGS-CLOSE-AC01 | Unchanged code keeps a finding open | plugin/cli/tests/test_findings_close.py |
| FINDINGS-CLOSE-AC02 | Changed code closes a finding | plugin/cli/tests/test_findings.py, plugin/cli/tests/test_findings_close.py |
| FINDINGS-CLOSE-AC03 | A finding without a file | plugin/cli/tests/test_findings_close.py |
| FINDINGS-CLOSE-AC04 | Each closure names its review | plugin/cli/tests/test_findings_close.py |
| FINDINGS-CLOSE-AC05 | The baseline moves with each report | plugin/cli/tests/test_findings_close.py |
| FINDINGS-CLOSE-AC06 | Findings recorded before this change | plugin/cli/tests/test_findings_close.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `PYTHONPATH=src python3 -m unittest tests.test_findings_close` | 1 | 2026-12-07T08:30:13Z |
| green | `make -C ../.. test-spec SPEC=FINDINGS-CLOSE` | 0 | 2026-12-23T17:12:51Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-findings-close.md](changes/2026-12-24-findings-close.md)
