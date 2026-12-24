fix(CLI-TRACE): Trace acceptance criteria to tests

## What changed

- Amended only in v0.32: CLI-TRACE-AC04's trace report gives each AC row `amended_by`, the later specs that amend that AC (AMENDED-BY-AC03).
- TRACE-TIMING: the linear-time test of CLI-TRACE-AC02 compares a small and a 4 times larger input instead of a fixed 5 s limit; AC text unchanged.
- No behavior change in this spec in v0.32: the AC text was amended by later specs, whose own red and green runs prove the behavior; this spec got a green rebuild and a clean end review.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| CLI-TRACE-AC01 | Test file discovery | plugin/cli/tests/test_trace.py |
| CLI-TRACE-AC02 | Hyphen and underscore forms | plugin/cli/tests/test_trace.py |
| CLI-TRACE-AC03 | Unknown and untested ACs | plugin/cli/tests/test_trace.py, plugin/cli/tests/test_validate.py |
| CLI-TRACE-AC04 | Trace report | plugin/cli/tests/test_trace.py |
| CLI-TRACE-AC05 | Cited Python test file that does not parse | plugin/cli/tests/test_trace.py |
| CLI-TRACE-AC06 | Cancelled specs need no tests | plugin/cli/tests/test_fast_status.py, plugin/cli/tests/test_trace.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | none in v0.32 (amended AC text only) | | |
| green (last) | `make -C ../.. test` | 0 | 2026-12-23T09:58:19Z |

Verify: `make -C ../.. check` passed (exit 0) at 2026-12-24T00:45:07Z.

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-cli-trace.md](changes/2026-12-24-cli-trace.md)
