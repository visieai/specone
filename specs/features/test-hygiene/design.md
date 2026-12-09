# Design: CI and test hygiene (TEST-HYGIENE)

## Host plan

None.

## Approach

- AC01: add `timeout-minutes: 30` to the `mass` job (.github/workflows/ci.yml:83); `check`, `os-tests` and `review-smoke` already set one.
- AC02: in plugin/cli/tests/test_human_only.py:109-139 a small helper times the short command `specone approve A --by me` with `time.perf_counter`, repeated (for example 20 times) and divided, so its time is not near zero. Each long command must take under 10 s (now 5 s and 1 s) and at most 20 times the short command's time, both on the same machine.
- AC03: every `unknown_ac` that `specone validate --json` reports from a test file today (test_branch_base.py:241 `DEMO-AC01`, test_findings_close.py:229 `AC02-AC06`, test_no_behavior_change.py:185 `AC01-AC05`, test_spec_review_guard.py:14 and :68 `GUARDED-AC01`) is rewritten: fake IDs are built from parts in code (as `SAMPLE_AC` in test_audit.py:45 does), docstring ranges name each real AC in full. Asserts and real AC citations stay. The scanner (trace.py) is not changed.
- AC04: a new runner `scripts/strict_tests.py` wraps `unittest.main` (argv passed through, so `discover -s tests -t . -q` still works). Its result class runs `gc.collect()` in `stopTest`, and a `sys.unraisablehook` collects warnings raised during collection (with `-W error` a `ResourceWarning` raised in `__del__` is only printed, never fails a test); anything collected fails that test. The Makefile `test` and `coverage` targets run both suites through it with `-X dev -W error::ResourceWarning` (`coverage run` through `$(BIN)python -X dev ... -m coverage run`). The only leaks found today (Python 3.15, `-W always`) are in the review suite: `HTTPError` objects never closed (handlers in review/src/specone_review/github.py:266, :533, :558 and llm.py:141, and the test fakes in review/tests/test_clients.py:55, test_partial_runs.py:1245) and one fake `_Response` (review/tests/support/fork_case.py:512). Product handlers call `err.close()`; test fakes close what they open. The CLI suite showed none under `-W always`, but the strict run (forced gc) finds one: `_execute` in plugin/cli/src/specone/workflow.py:1593 never closes the test command's stdout pipe (53 CLI tests fail); it is closed once the reader thread has ended (a reader still alive after the grace period keeps its pipe). CI jobs are unchanged apart from AC01; `os-tests` keeps its own commands.
- Rejected: a gc `tearDown` in every test class (many classes, two suites with no shared base); `PYTHONWARNINGS`/`PYTHONDEVMODE` env vars (child processes inherit them and every subprocess CLI test would change); `-W error` alone (cannot fail a test for a leak found in `__del__`); a ratio check alone (AC02 needs the 10 s floor).
- Risks: `gc.collect()` after each of ~2,600 tests adds run time; Python 3.11 may report leaks 3.15 does not (CI runs both); the 20x ratio may be tight on fast machines (the AC makes the ratio optional; keep the floor).
- Who edits what: test files (including the AC02 and AC03 rewrites and test fakes that leak) are changed only by the test-writer; the implementer changes ci.yml, the Makefile, scripts/strict_tests.py and the review product code.

## Files to change

| File | Change | ACs |
|---|---|---|
| .github/workflows/ci.yml | `mass`: timeout-minutes 30 | TEST-HYGIENE-AC01 |
| plugin/cli/tests/test_test_hygiene.py (new) | tests for AC01-AC04 | TEST-HYGIENE-AC01, TEST-HYGIENE-AC02, TEST-HYGIENE-AC03, TEST-HYGIENE-AC04 |
| plugin/cli/tests/test_human_only.py | 10 s floor + 20x check | TEST-HYGIENE-AC02 |
| plugin/cli/tests/test_branch_base.py | fake ID built from parts | TEST-HYGIENE-AC03 |
| plugin/cli/tests/test_findings_close.py | docstring names real AC IDs | TEST-HYGIENE-AC03 |
| plugin/cli/tests/test_no_behavior_change.py | docstring names real AC IDs | TEST-HYGIENE-AC03 |
| plugin/cli/tests/test_spec_review_guard.py | fake ID built from parts | TEST-HYGIENE-AC03 |
| scripts/strict_tests.py (new) | strict test runner | TEST-HYGIENE-AC04 |
| Makefile | `test` and `coverage` use the strict runner with leaks fatal | TEST-HYGIENE-AC04 |
| plugin/cli/src/specone/workflow.py | `_execute` closes the stdout pipe after its reader ends | TEST-HYGIENE-AC04 |
| review/src/specone_review/github.py | close `HTTPError` in its handlers | TEST-HYGIENE-AC04 |
| review/src/specone_review/llm.py | close `HTTPError` in its handler | TEST-HYGIENE-AC04 |
| review/tests/test_clients.py | test fakes close what they open | TEST-HYGIENE-AC04 |
| review/tests/test_partial_runs.py | test fakes close what they open | TEST-HYGIENE-AC04 |
| review/tests/support/fork_case.py | fake response closed | TEST-HYGIENE-AC04 |
| review/tests/test_fork_publish.py | test fakes close what they open (only if a leak stays after the product fix) | TEST-HYGIENE-AC04 |
| review/tests/test_fork_security.py | test fakes close what they open (only if a leak stays after the product fix) | TEST-HYGIENE-AC04 |
| review/tests/test_review_publish.py | test fakes close what they open (only if a leak stays after the product fix) | TEST-HYGIENE-AC04 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib: `unittest.main(testRunner=...)`, `TextTestResult.stopTest`, `gc.collect`, `sys.unraisablehook`, `time.perf_counter`, `-X dev`, `-W` | >=3.11 (CI 3.11, 3.15) | stack.md; .github/workflows/ci.yml |
| coverage `run <script>` | 7.17.5 | requirements-dev.txt (already pinned) |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests: every job in ci.yml sets timeout-minutes, `mass` 30 (covers: TEST-HYGIENE-AC01)
- [x] 2.1 Write failing tests: the two HUMAN-ONLY speed tests keep no absolute limit under 10 s, read with ast (covers: TEST-HYGIENE-AC02)
- [x] 3.1 Write failing tests: `validate --json` on this repo reports no `unknown_ac` from a test file (covers: TEST-HYGIENE-AC03)
- [x] 4.1 Write failing tests: the Makefile `test` and `coverage` targets run both suites through scripts/strict_tests.py with `-X dev -W error::ResourceWarning`; the runner fails a scratch test that leaks one open file and passes a clean one (covers: TEST-HYGIENE-AC04)
- [x] 2.2 Test change (test-writer): 10 s floor and 20x check against the repeated short command in both speed tests (covers: TEST-HYGIENE-AC02; reuse: denied/bash (plugin/cli/tests/test_human_only.py:28))
- [x] 3.2 Test change (test-writer): fake IDs built from parts, docstrings name real AC IDs; same asserts (covers: TEST-HYGIENE-AC03; reuse: SAMPLE_AC (plugin/cli/tests/test_audit.py:45))
- [x] 1.2 Add timeout-minutes: 30 to `mass` (covers: TEST-HYGIENE-AC01; reuse: timeout-minutes (.github/workflows/ci.yml:17))
- [x] 4.2 Add scripts/strict_tests.py and point the Makefile `test` and `coverage` targets at it (covers: TEST-HYGIENE-AC04; reuse: load_script (plugin/cli/tests/test_tool_check.py:27); new pattern: no per-test runner hook exists yet)
- [ ] 4.3 Close the leaks the strict run reports: `err.close()` in the review handlers and the stdout pipe in workflow.py `_execute` (implementer); runner reports leaks after the last test (task review F1); the review test fakes (test-writer) (covers: TEST-HYGIENE-AC04; reuse: with-closed response (review/src/specone_review/github.py:263))
