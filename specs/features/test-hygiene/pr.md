feat(TEST-HYGIENE): CI and test hygiene: no stuck jobs, no timing flakes, no fake AC IDs, no leaked resources

## What changed

Nothing changes for specone's users. For contributors and CI:

- The `mass` CI job has a 30-minute limit; every CI job now has one.
- The two HUMAN-ONLY speed tests keep a 10 s limit plus an at-most-20x check
  against a short command timed on the same machine, so a slow runner no
  longer fails them.
- `specone validate` on this repository reports no made-up AC IDs from test
  files (fake IDs are built from parts; docstrings name the real ACs). The
  scanner is unchanged.
- `make test` and `make check` run both suites through `scripts/strict_tests.py`
  with `-X dev -W error::ResourceWarning` and a forced garbage collection after
  each test: a leaked file or response fails its test. Leaks it found were
  closed: the `specone testrun` output pipe and the review Action's HTTP error
  responses. The macOS and Windows jobs are unchanged.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| TEST-HYGIENE-AC01 | Every CI job has a time limit | `plugin/cli/tests/test_test_hygiene.py` |
| TEST-HYGIENE-AC02 | The guard's speed test does not depend on the machine | `plugin/cli/tests/test_test_hygiene.py`, `plugin/cli/tests/test_human_only.py` |
| TEST-HYGIENE-AC03 | Test files name no made-up AC IDs | `plugin/cli/tests/test_test_hygiene.py` |
| TEST-HYGIENE-AC04 | Test suites leave nothing open | `plugin/cli/tests/test_test_hygiene.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 (12 assertion failures, all new tests) | 2026-12-09T07:37:50Z |
| green | `make -C ../.. test` | 0 | 2026-12-09T08:17:41Z |

## Review

Findings: 0 blockers, 0 majors, 3 minor, 1 nit (task: 2, spec-compliance: 2;
security: none). Fixed: 2 (runner late leaks and non-leak warnings); open: 2
(minor: the spec's `code:` list, since filled by `specone map --fill`; nit:
design rows for review test fakes that needed no change). Verify: `make -C ../.. check` and the spec's test passed;
`specone validate --require-tests`: 0 errors.

## Waivers

Waivers: none

## Change note

[changes/2026-12-09-test-hygiene.md](changes/2026-12-09-test-hygiene.md)
