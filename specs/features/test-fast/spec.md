---
id: TEST-FAST
title: Tests run faster: per spec and in parallel
status: active
owner: akmamun
app: cli
code: [Makefile, scripts/, specs/features/next-one-step/spec.md, specs/features/pattern-paths/spec.md, specs/features/skill-trim/spec.md]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [TEST-HYGIENE]
last_reviewed: 2026-12-11
---

# Tests run faster: per spec and in parallel

## Purpose

The test audit (2026-12-11) measured 1,894 CLI tests at about 5.7 minutes run
one file after another, while a spec's own tests take seconds. Local runs were
slower still because the two suites, lint and type checks ran one after the
other. This change runs only a spec's tests while building, and runs the full
suite in parallel.

## Acceptance criteria

### TEST-FAST-AC01: make test-spec runs only one spec's tests

- **Given** a spec ID
- **When** `make test-spec SPEC=<ID>` runs
- **Then** it runs only the test files (CLI and review suites) that name one of
  that spec's AC IDs, with the same strict settings as `make test`, and fails
  when they fail; with no matching file it exits 2 naming the spec

### TEST-FAST-AC02: The full suite runs in parallel with the same result

- **Given** the CLI and review test suites
- **When** `make test` (and `make check`) runs
- **Then** test files run in parallel worker processes (standard library only),
  with the same strict settings, coverage combined as before, and a failure in
  any file fails the run with that file's output shown; lint and type checks
  run at the same time as the tests in `make check`

## Constraints and non-goals

- CI keeps running the full `make check`; per-spec runs are for local building.
- No new dependency; the coverage floor and GUARD-COVERAGE's per-file floor stay.
- Record before and after timings of `make test` in the change note.

## History

- 2026-12-11: Created from the v0.19.0 pilot tests and optimization audits (owner: "go").
- 2026-12-11: Done (quick lane); change note changes/2026-12-11-test-fast.md.
