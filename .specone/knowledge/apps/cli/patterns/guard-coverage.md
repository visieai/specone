# Patterns: GUARD-COVERAGE

## How a test runs coverage in a subprocess

- Use: `plugin/cli/tests/test_guard_coverage.py:228` (the canonical example): build the child env without the inherited `COVERAGE_*` variables, set `COVERAGE_RCFILE` and `COVERAGE_FILE` to absolute paths (data file in a temp folder), run `coverage run` then `coverage combine -q`, and check that no `.coverage.*` file is left.
- Paths: `plugin/cli/tests/test_guard_coverage.py`

<!-- source: plugin/cli/tests/test_guard_coverage.py:228, updated: 2026-12-09 -->
