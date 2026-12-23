## How a CI job skips its slow steps on a pull request and still fails closed

- Use: `.github/workflows/ci.yml:122` (`mass`: no `needs` and no job-level `if:`, so the job always runs and its required check reports; each step after checkout has `if: github.event_name != 'pull_request'`, so any other event runs them; CI-SPEED replaced the docs-only `changes` job)
- Paths: `.github/workflows/ci.yml`
<!-- source: .github/workflows/ci.yml:122, updated: 2026-12-23 -->

## How a slow end-to-end test class shares one built fixture

- Use: `plugin/cli/tests/test_tools.py:299` (`setUpClass` builds the source repo and project once in `cls.enterClassContext(tempfile.TemporaryDirectory())`; each test clones into its own subfolder of `cls.tmp`)
- Helper: `dist_project` in `plugin/cli/tests/test_tools.py` (a `@staticmethod` taking the temp folder; asserts through a plain `unittest.TestCase()` because no test instance exists yet)
- Paths: `plugin/cli/tests/test_tools.py`
<!-- source: plugin/cli/tests/test_tools.py:299, updated: 2026-12-22 -->
