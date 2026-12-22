# Design: A docs-only pull request runs the macOS check on Linux (CI-DOCS-FAST)

## Host plan

None.

## Approach

- `.github/workflows/ci.yml`, job `os-tests`: set `runs-on: ${{ matrix.os == 'macos-latest' && (github.event_name == 'merge_group' || needs.changes.outputs.code == 'false') && 'ubuntu-latest' || matrix.os }}`. The matrix, `needs`, `if`, timeout, step conditions and the job's lack of a `name:` stay, so the check is still `os-tests (macos-latest)`. The comment gains the docs-only reason and the fail-closed rule (only an explicit `false` moves it; empty or `true` keeps macOS).
- New `plugin/cli/tests/test_ci_docs_fast.py`: reads `runs-on` exactly (AC01), and evaluates it per case with a tiny evaluator of GitHub's `==`, `&&`, `||` and parentheses (case-insensitive string compare, `''` falsy), checking runner and step conditions agree.
- The `runs-on` tests of CI-QUEUE-MACOS, CI-FAST-AC01 and CI-CACHE-AC02 now expect this expression; CI-CACHE still counts both runners for the macOS entry and rejects any other `runs-on` with `github.` or `needs.`. History lines in CI-QUEUE-MACOS, CI-FAST and CI-CACHE (AC text unchanged).

Rejected: `exclude` on docs-only (drops the required check); a separate docs job with the same name (two jobs, harder to guard). Risk: a wrong expression lets code skip macOS; the per-case evaluation test guards it.

## Files to change

| File | Change | ACs |
|---|---|---|
| .github/workflows/ci.yml | `os-tests` `runs-on` expression, comment | CI-DOCS-FAST-AC01, CI-DOCS-FAST-AC02 |
| plugin/cli/tests/test_ci_queue_macos.py | expect the new `runs-on` | CI-DOCS-FAST-AC01 |
| plugin/cli/tests/test_ci_fast.py | AC01 test accepts the new `runs-on` | CI-DOCS-FAST-AC01 |
| plugin/cli/tests/test_ci_cache.py | AC02 parser reads the new `runs-on`; rejects other `needs.` | CI-DOCS-FAST-AC01 |
| specs/features/ci-queue-macos/spec.md | History line | CI-DOCS-FAST-AC01 |
| specs/features/ci-fast/spec.md | History line | CI-DOCS-FAST-AC01 |
| specs/features/ci-cache/spec.md | History line | CI-DOCS-FAST-AC01 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| GitHub Actions expressions (`&&`, `||`, `==`, `needs.<job>.outputs`) | hosted runners | already used in ci.yml (`os-tests` `runs-on`, step `if:`) |

## New dependencies

None.

## Tasks

- [ ] 1.1 Write failing tests in `plugin/cli/tests/test_ci_docs_fast.py` and update the CI-QUEUE-MACOS, CI-FAST, CI-CACHE `runs-on` tests (covers: CI-DOCS-FAST-AC01, CI-DOCS-FAST-AC02; reuse: `job_block` (plugin/cli/tests/test_ci_tool_check.py), `step_if`/`job_keys` (plugin/cli/tests/test_ci_hygiene.py))
- [ ] 2.1 Change the `os-tests` `runs-on` and comment in ci.yml (covers: CI-DOCS-FAST-AC01, CI-DOCS-FAST-AC02; reuse: the CI-QUEUE-MACOS `runs-on` expression (.github/workflows/ci.yml:93))
- [ ] 2.2 History lines in CI-QUEUE-MACOS, CI-FAST, CI-CACHE specs (covers: CI-DOCS-FAST-AC01; reuse: the CI-QUEUE-MACOS History line in specs/features/ci-fast/spec.md)
