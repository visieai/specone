# Change note: CI and test hygiene: no stuck jobs, no timing flakes, no fake AC IDs, no leaked resources (TEST-HYGIENE)

- Type: feature
- Date: 2026-12-09
- Spec: `specs/features/test-hygiene/spec.md`
- Commit range: 91336b8..HEAD

## What changed

Nothing changes for specone's users. For contributors and CI:

- The `mass` CI job now has a 30-minute limit, so every CI job ends within
  its time limit.
- The two HUMAN-ONLY speed tests no longer fail on a slow runner: they keep a
  10 s limit plus a check that a long command takes at most 20 times as long
  as a short one, both timed on the same machine.
- `specone validate` on this repository no longer reports made-up AC IDs from
  test files: fake IDs are built from parts and docstrings name the real ACs.
- `make test` and `make check` run both test suites through a new strict
  runner (`scripts/strict_tests.py`, `-X dev -W error::ResourceWarning`, a
  forced garbage collection after each test): a test that leaves a file or
  response open now fails. The leaks it found were closed: the test command's
  output pipe in `specone testrun` and the HTTP error responses in the review
  Action's GitHub and LLM clients.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| TEST-HYGIENE-AC01 | new | `plugin/cli/tests/test_test_hygiene.py` |
| TEST-HYGIENE-AC02 | new | `plugin/cli/tests/test_test_hygiene.py`, `plugin/cli/tests/test_human_only.py` |
| TEST-HYGIENE-AC03 | new | `plugin/cli/tests/test_test_hygiene.py` |
| TEST-HYGIENE-AC04 | new | `plugin/cli/tests/test_test_hygiene.py` |

## Decisions made during the work

- The strict run found a leak the plan did not expect (the `testrun` output
  pipe in `plugin/cli/src/specone/workflow.py`); the plan was revised to add
  that file (allowed by the spec's Constraints: a closed file in product code).
- Task review F1/F2 (minor): the runner now also fails a leak found after the
  last test, and counts only `ResourceWarning`s; fixed with tests.
- End review F3 (minor, the spec's `code:` list) is addressed by
  `specone map --fill` (the finding stays open in the record); F4 (nit, design rows for review test fakes that
  needed no change once the product code closes the errors) stays open.
- Verify spec sync noted that `make test` is strict too, not only
  `make check`; kept, as the spec's Requirement ("The test suites shall leave
  no file or response open") and its Makefile scope cover it.
- No waivers, no forced moves, no new dependency.

## Follow-ups

- None.
