# Patterns (cli): CI-HYGIENE

## How CI skips slow jobs on a pull request and still reports the checks

- Use: `.github/workflows/ci.yml:59` (each `os-tests` step after checkout has `if: github.event_name != 'pull_request'`; `runs-on` is `ubuntu-latest` on a pull request, else `matrix.os`; no `needs` and no job-level `if:`, so its required check names still report; CI-SPEED replaced the docs-only `changes` job)
- Paths: `.github/workflows/ci.yml`

<!-- source: .github/workflows/ci.yml:59, updated: 2026-12-23 -->

## Parallel OS checks

The macOS and Windows jobs run `python scripts/par_tests.py plugin/cli review`
from the repository root, in the merge queue; each Windows job adds
`--jobs 8 --shard <n>/2` (CI-SPEED). The runner sets each suite's working directory
and import path. Check both job logs for module, test and worker counts.
Pull requests and merge groups run CI. Tag releases run independent checks.

<!-- source: .github/workflows/ci.yml:120, updated: 2026-12-23 -->

## How a test loads a repo script

- Use: `plugin/cli/tests/test_ci_hygiene.py:201` (`load("release")` to take `VERSION_PLACES`/`DOC_FILES` from the script, not a copy)
- Helper: `load` in `plugin/cli/tests/test_test_fast.py` (imports `scripts/<name>.py` from its file with `importlib.util.spec_from_file_location`; fails with `scripts/<name>.py missing`)
- Paths: `plugin/cli/tests/test_test_fast.py`, `plugin/cli/tests/test_ci_hygiene.py`

<!-- source: plugin/cli/tests/test_test_fast.py:57, updated: 2026-12-12 -->

## How a test reads a CI job from ci.yml

- Use: `plugin/cli/tests/test_ci_hygiene.py:116` (`job_block(self.text, "os-tests")`, then `steps(block)` to check each step)
- Helper: `job_block` and `steps` in `plugin/cli/tests/test_ci_tool_check.py` (plain text by indentation, no YAML dependency)
- Paths: `plugin/cli/tests/test_ci_tool_check.py`, `plugin/cli/tests/test_ci_hygiene.py`

<!-- source: plugin/cli/tests/test_ci_tool_check.py:17, updated: 2026-12-12 -->
