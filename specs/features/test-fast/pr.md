feat(TEST-FAST): tests run faster: per spec and in parallel

## What changed

`make test-spec SPEC=<ID>`; parallel per-file test workers for `make test` and `make coverage` (strict settings, coverage combined, GUARD-COVERAGE kept); lint, typecheck and coverage concurrent in `make check`. `make test`: 352 s before, about 115 s after.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| TEST-FAST-AC01 | make test-spec runs only one spec's tests | plugin/cli/tests/test_test_fast.py |
| TEST-FAST-AC02 | The full suite runs in parallel with the same result | plugin/cli/tests/test_test_fast.py |

## Red and green

- red: `make -C ../.. test` exit 2, 352 s (old Makefile)
- green: `make -C ../.. test` exit 0, 111 s

## Review

Review: no findings (spec-compliance, security).

## Waivers

Waivers: none

## Change note

[2026-12-11-test-fast.md](changes/2026-12-11-test-fast.md)
