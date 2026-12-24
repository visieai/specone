feat(RUN-SCOPE): Red and green run only the spec's own tests

## What changed

Red and green runs now run only the test files that cite the spec's ACs (`make test-spec` and the narrowed runner command), and the red-green guard accepts these spec-scoped runs. Verify and done keep the full command. The skills no longer ask for the full suite in red and green. An app may set `test_spec`, a spec-scoped command with `{id}`; its runs count by hash, also runs recorded before this change.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| RUN-SCOPE-AC01 | Red and green run the spec's own tests | plugin/cli/tests/test_run_scope.py |
| RUN-SCOPE-AC02 | The red-green guard accepts spec-scoped runs | plugin/cli/tests/test_run_scope.py, scripts/test_spec.py |
| RUN-SCOPE-AC03 | Verify and done keep the full command | plugin/cli/tests/test_run_scope.py |
| RUN-SCOPE-AC04 | The skills stop asking for the full suite in red and green | plugin/cli/tests/test_run_scope.py |
| RUN-SCOPE-AC05 | An app may set a spec-scoped test command | plugin/cli/tests/test_run_scope.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `make -C ../.. test-spec SPEC=RUN-SCOPE` | 2 | 2026-12-23T00:52:05Z |
| green (last) | `make -C ../.. test-spec SPEC=RUN-SCOPE` | 0 | 2026-12-23T17:56:41Z |

## Review

Review: 2 findings; by severity: blocker 0, major 0, minor 2, nit 0; by lens: spec-compliance 2; open 0, fixed 2, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-run-scope.md](changes/2026-12-24-run-scope.md)
