# Change note: Measure how well the security audit finds real issues, on a seeded benchmark app (SECURITY-BENCH)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/security-bench/spec.md`
- Commit range: 3eca73295cf46909e9ec878e321dbef74493eb08..HEAD
- Review: no findings.

## What changed

- A seeded benchmark app with planted issues, decoys and a ground truth; it never runs and holds no real secret.
- A scorer prints recall and precision per class.
- `make security-bench-audit` scores the dependency part with `specone audit` and starts no model; `make security-bench` is the paid full run, started only by the owner.
- `docs/security.md` says what the security check finds.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| SECURITY-BENCH-AC01 A seeded app with planted issues, decoys and a ground truth | new | `plugin/cli/tests/test_security_bench.py` |
| SECURITY-BENCH-AC02 The fixture never runs and holds no real secret | new | `plugin/cli/tests/test_security_bench.py` |
| SECURITY-BENCH-AC03 The scorer prints recall and precision per class | new | `plugin/cli/tests/test_security_bench.py` |
| SECURITY-BENCH-AC04 The dependency part runs without a model | new | `plugin/cli/tests/test_security_bench.py` |
| SECURITY-BENCH-AC05 The full run is paid and only the owner starts it | new | `plugin/cli/tests/test_security_bench.py` |
| SECURITY-BENCH-AC06 docs/security.md says what the check finds | new | `plugin/cli/tests/test_security_bench.py` |

## Decisions made during the work

- The model name is a result label only; an unused `audit --json` call was dropped.
- No waived findings and no forced moves.

## Follow-ups

- None.
