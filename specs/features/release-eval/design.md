# Design: One paid eval run per release on the built dist, compared with the previous release (RELEASE-EVAL)

## Host plan

None.

## Approach

A new dev script `scripts/release_eval.py` (standard library, like
`release_check.py`) has two modes. `make release-eval PY=<p>` runs it with
`--py <p>`: it reads `__version__` from `plugin/cli/src/specone/__init__.py`,
finds the `## [X.Y.Z]` section of `CHANGELOG.md` (missing: exit 2 naming
`make release VERSION=X.Y.Z`), reads `git rev-parse HEAD`, builds the dist
(`<p> scripts/dist.py build --repo .` with `PYTHONPATH=plugin/cli/src`), then
runs `evals/agent/runner.py --runs 1 --model-main --json --plugin-dir
build/dist/plugin <five scenarios>` with stdout captured (the runner's
progress lines stay on stderr). Only a runner exit 0 or 1 with the expected
JSON (five rows, in order) goes on; anything else exits 2. The new table is
built in memory and written with a temp file plus `os.replace`, so a stop
before the end leaves `CHANGELOG.md` unchanged; Ctrl-C stops the child and
exits 130.

A scenario's result is `pass` when the runner ran it and every run passed
(`runs > 0` and `passed == runs`); skipped checks are already left out by the
runner. The previous table is the first `### Evals` subsection in the version
sections below the current one; a table without rows or without `Scenario`
and `Result` columns counts as none with a warning naming its version. A
re-run removes the current section's old `### Evals` subsection and appends
the new one at the section's end, before its trailing blank lines, so every
other line is kept. The header line names the model as `main` (the runner's
`--model-main`).

`release_eval.py --check` is the last part of `release_check.parts()`. It
reads the version file, `CHANGELOG.md` and git only: no section, no table,
an unreadable table, a `FAIL (regression)` row, a `FAIL (accepted: )` row
without a reason, or a stale table fail it. Stale: the commit named in the
header line is missing, is not an ancestor of `HEAD`
(`git merge-base --is-ancestor`), git cannot run, or `git diff --name-only
<commit> HEAD -- plugin/ ':(exclude)plugin/cli/tests/'` lists a file
(amended AC05, 2026-12-24: the CLI tests are not shipped, so a change
there alone does not make the table stale). Each problem is one log line naming
the command to run. No option writes an acceptance.

The runner gains `--plugin-dir <folder>` (resolved to an absolute path, as
the agent runs in a temp project; not a folder: usage error) used by
`claude_agent` and `dry_run_plan` instead of `PLUGIN`, and `Outcome` gains
`agent_calls`, the sum of each run's turns (`run_once` returns it).

Rejected: a results file next to the CHANGELOG (the spec keeps one record);
an `--accept` option (owner-only process rule, AC06).

## Files to change

| File | Change | ACs |
|---|---|---|
| `evals/agent/runner.py` | `--plugin-dir`; `agent_calls` per scenario | RELEASE-EVAL-AC01 |
| `scripts/release_eval.py` | New: run mode and `--check` mode | RELEASE-EVAL-AC01, RELEASE-EVAL-AC02, RELEASE-EVAL-AC03, RELEASE-EVAL-AC04, RELEASE-EVAL-AC05 |
| `scripts/release_check.py` | Sixth part `release-eval` | RELEASE-EVAL-AC05 |
| `Makefile` | `release-eval` target | RELEASE-EVAL-AC01 |
| `CONTRIBUTING.md` | Release bullets name the eval run and the owner's acceptance | RELEASE-EVAL-AC06 |
| `plugin/cli/tests/test_release_eval.py` | New tests | all |
| `plugin/cli/tests/test_release_check.py` | Six parts in the order and summary checks | RELEASE-EVAL-AC05 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python standard library (`argparse`, `subprocess`, `json`, `re`, `tempfile`) | 3.11+ | already used by `scripts/release_check.py` and the runner |
| git (`rev-parse`, `merge-base --is-ancestor`, `diff --name-only`) | any supported | already run by `scripts/release_check.py` and `scripts/dist.py` |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for RELEASE-EVAL-AC01 to RELEASE-EVAL-AC06 (covers: RELEASE-EVAL-AC01, RELEASE-EVAL-AC02, RELEASE-EVAL-AC03, RELEASE-EVAL-AC04, RELEASE-EVAL-AC05, RELEASE-EVAL-AC06)
- [x] 1.2 Runner `--plugin-dir` and `agent_calls` (covers: RELEASE-EVAL-AC01; reuse: `claude_agent` (evals/agent/runner.py:319), `dry_run_plan` (evals/agent/runner.py:1484))
- [x] 1.3 `scripts/release_eval.py` run and check modes, `make release-eval` (covers: RELEASE-EVAL-AC01, RELEASE-EVAL-AC02, RELEASE-EVAL-AC03, RELEASE-EVAL-AC04, RELEASE-EVAL-AC05; reuse: `run_part` pattern (scripts/release_check.py:73))
- [x] 1.4 Sixth release-check part and the release rules in CONTRIBUTING.md (covers: RELEASE-EVAL-AC05, RELEASE-EVAL-AC06; reuse: `parts` (scripts/release_check.py:33))
- [x] 2.1 Failing test: a change only under `plugin/cli/tests/` keeps the table fresh (covers: RELEASE-EVAL-AC05; reuse: `test_RELEASE_EVAL_AC05_plugin_change_after_eval_commit_is_stale` (plugin/cli/tests/test_release_eval.py:534))
- [ ] 2.2 `stale_reason` leaves out `plugin/cli/tests/` with a git pathspec exclude (covers: RELEASE-EVAL-AC05; reuse: `stale_reason` (scripts/release_eval.py:366))
