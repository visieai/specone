---
id: TEST-HYGIENE
title: "CI and test hygiene: no stuck jobs, no timing flakes, no fake AC IDs, no leaked resources"
status: active
owner: akmamun
app: cli
code: [.github/workflows/ci.yml, Makefile, plugin/cli/tests/support.py, review/tests/, plugin/cli/src/specone/workflow.py, review/src/specone_review/github.py, review/src/specone_review/llm.py, scripts/strict_tests.py]
test: make -C ../.. test
tests: [plugin/cli/tests/, review/tests/]
depends_on: []
last_reviewed: 2026-12-09
---

# CI and test hygiene: no stuck jobs, no timing flakes, no fake AC IDs, no leaked resources

## Purpose

Four small problems made CI slower or noisier on 2026-12-08 and 2026-12-09.
The `mass` CI job has no time limit, so a stuck run could hold CI for hours.
A HUMAN-ONLY test failed on a slow CI runner because it checks a 1-second
wall-clock limit. `specone validate` on this repository reports errors for
made-up AC IDs written in test files. And test runs print `ResourceWarning`s
for files and HTTP responses left open. This change fixes all four, with no
change to what specone does for its users.

## Users and scenarios

- A contributor opens a pull request: every CI job ends within its time
  limit, and a slow runner does not fail a test that is not slow.
- A maintainer runs `specone validate` on this repository: it reports only
  real problems.

## Requirements

- Every CI job shall have a time limit.
- The guard's speed test shall not depend on how fast the machine is.
- Test files shall not name AC IDs of specs that do not exist.
- The test suites shall leave no file or response open.

## Acceptance criteria

### TEST-HYGIENE-AC01: Every CI job has a time limit

- **Given** `.github/workflows/ci.yml`
- **When** its jobs are read
- **Then** every job, `mass` included, sets `timeout-minutes` (30 for `mass`)

### TEST-HYGIENE-AC02: The guard's speed test does not depend on the machine

- **Given** the HUMAN-ONLY speed tests for long commands
  (`test_HUMAN_ONLY_AC01_near_cap_commands_checked_fast` and
  `test_HUMAN_ONLY_AC01_huge_command_checked_fast`)
- **When** they run on a slow machine
- **Then** neither keeps an absolute limit below 10 seconds; each may also
  assert that the long command's check takes at most 20 times as long as a
  short command's, both timed on the same machine with the short one repeated
  so its time is not near zero

### TEST-HYGIENE-AC03: Test files name no made-up AC IDs

- **Given** this repository
- **When** `specone validate --json` runs
- **Then** it reports no `unknown_ac` error from a test file, and the changed
  test files still assert the same things and still cite the real AC IDs they
  prove; the AC scanner itself is not changed

### TEST-HYGIENE-AC04: Test suites leave nothing open

- **Given** the CLI and the review Action test suites
- **When** `make check` runs them with leaks made fatal (`-X dev
  -W error::ResourceWarning`, with a forced garbage collection after each
  test so a leak is reported while the test runs)
- **Then** both pass on both CI Python versions, and a scratch check that
  leaks one open file on purpose fails under the same setting (the macOS and
  Windows test jobs are not changed)

## Constraints and non-goals

- No behaviour of the CLI, the skills or the review Action changes for users;
  only tests, test helpers, the Makefile and CI change (plus a closed file or
  response in product code if a leak is found there).
- Warnings that come from Python or a library and cannot be fixed in this
  repository may be filtered by exact message, each with a comment naming why.
- No new dependency.

## Glossary

- **`ResourceWarning`**: a Python warning when a file, socket or subprocess is
  garbage-collected without being closed.

## History

- 2026-12-09: Created (owner chose "small ones now" from the follow-up list).
- 2026-12-09: Spec review applied: both HUMAN-ONLY speed tests with a 10 s floor and a 20x ratio, AC03 as an outcome, AC04 made enforceable, Makefile and helpers in scope.
- 2026-12-09: Done (full lane); change note changes/2026-12-09-test-hygiene.md.
