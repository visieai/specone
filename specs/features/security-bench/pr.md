feat(SECURITY-BENCH): Measure how well the security audit finds real issues, on a seeded benchmark app

## What changed

- A seeded benchmark app with planted issues, decoys and a ground truth; it never runs and holds no real secret.
- A scorer prints recall and precision per class.
- `make security-bench-audit` scores the dependency part with `specone audit` and starts no model; `make security-bench` is the paid full run, started only by the owner.
- `docs/security.md` says what the security check finds.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| SECURITY-BENCH-AC01 | A seeded app with planted issues, decoys and a ground truth | plugin/cli/tests/test_security_bench.py |
| SECURITY-BENCH-AC02 | The fixture never runs and holds no real secret | plugin/cli/tests/test_security_bench.py |
| SECURITY-BENCH-AC03 | The scorer prints recall and precision per class | plugin/cli/tests/test_security_bench.py |
| SECURITY-BENCH-AC04 | The dependency part runs without a model | plugin/cli/tests/test_security_bench.py |
| SECURITY-BENCH-AC05 | The full run is paid and only the owner starts it | plugin/cli/tests/test_security_bench.py |
| SECURITY-BENCH-AC06 | docs/security.md says what the check finds | plugin/cli/tests/test_security_bench.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `make -C ../.. test-spec SPEC=SECURITY-BENCH` | 2 | 2026-12-23T09:39:23Z |
| green (last) | `make -C ../.. test-spec SPEC=SECURITY-BENCH` | 0 | 2026-12-23T09:44:01Z |

Verify: `make -C ../.. test-spec SPEC=SECURITY-BENCH` passed (exit 0).

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-security-bench.md](changes/2026-12-24-security-bench.md)
