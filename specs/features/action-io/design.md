# Design: Action packaging, inputs and outputs (ACTION-IO)

## Host plan

None.

## Approach

A composite `review/action.yml` runs `actions/setup-python` (SHA-pinned), installs
specone-review from `$GITHUB_ACTION_PATH` and specone from
`$GITHUB_ACTION_PATH/../plugin/cli`, the CLI of the same commit (D0038), so
the release tag pins both, then runs `specone-review` once. Each input reaches
the tool as an environment variable `SPECONE_REVIEW_<NAME>`, set in the
step's `env:` (no `${{ }}` inside `run`). `cli.main` calls
`inputs.parse_inputs` and `event.load_event` before any client is built,
so an invalid input stops before any LLM or GitHub write (AC03). `run.py`
holds the pipeline of `review/ARCHITECTURE.md` (Flow); in R1 it covers
inputs, event, mapping, deterministic checks, store, gate, summary and
outputs. Later releases add steps to the same function.

- **Gate (AC05):** `gate.counted(findings)` keeps open findings with
  `origin == "deterministic"` or `passes >= reproduce`; `gate.exit_code`
  returns 1 when one is at or above `fail_on`, else 0. Runs after
  publishing; on a reused run it is applied to the carried-over findings.
- **Degraded runs (AC07):** empty `api_key` in `mode: both` sets
  `llm_enabled = False` and a summary note; a fork pull request, or a
  `GitHubError` 403 that is not a rate limit on a write, switches the run
  to "summary only" with the note from AC07. Neither changes the exit code.
- **Path validation (AC03):** reject backslashes in `specs-path`. The
  existing POSIX-only check otherwise accepts `..\\outside`, which Windows
  treats as parent-directory traversal. Reuse `_relative_path`.
- **Windows drive paths (AC03):** reject drive-qualified `specs-path` values
  such as `C:/outside`, which are not absolute to `PurePosixPath` but select a
  drive outside the checkout on Windows.
- **No specs (AC06):** no `spec.md` under `specs_path` at head: summary
  "No specone specs found in `<path>`; add one with `specone new`", outputs,
  exit 0, no client calls.
- **Exit codes:** 0 pass, 1 gate or `ReviewError`, 2 `InputError`.

Rejected: reading inputs with `INPUT_*` variables (composite actions do
not set them); a YAML library for `review/action.yml` (tests read it with a small
line parser; stdlib only).

Risks: `pip install` of `plugin/cli` needs its own README and package
data inside `plugin/cli` (D0039 item 3); this landed on 2026-12-02, and the
build backend is installed hash-pinned from `review/build-requirements.txt`
before the builds (no build isolation). Windows paths in `GITHUB_OUTPUT` need the CI smoke
job.

## Files to change

| File | Change | ACs |
|---|---|---|
| `review/action.yml` | Composite action: setup-python, install, one `specone-review` step, inputs, outputs | ACTION-IO-AC01, ACTION-IO-AC02, ACTION-IO-AC04 |
| `review/pyproject.toml` | Build backend (after approval) and `specone-review` console script | ACTION-IO-AC01 |
| `review/src/specone_review/cli.py` | `main(argv) -> int`, error to exit code mapping | ACTION-IO-AC01, ACTION-IO-AC03 |
| `review/src/specone_review/inputs.py` | `Inputs`, `parse_inputs`, defaults, allowed values | ACTION-IO-AC02, ACTION-IO-AC03 |
| `review/src/specone_review/event.py` | `Event`, `load_event`, fork detection | ACTION-IO-AC07 |
| `review/src/specone_review/outputs.py` | `write_outputs`, `append_summary` | ACTION-IO-AC04, ACTION-IO-AC06 |
| `review/src/specone_review/gate.py` | `counted`, `exit_code` | ACTION-IO-AC05 |
| `review/src/specone_review/run.py` | R1 pipeline, no-spec path, degraded runs | ACTION-IO-AC05, ACTION-IO-AC06, ACTION-IO-AC07 |
| `review/src/specone_review/summary.py` | Minimal job summary (notes, counts) | ACTION-IO-AC06, ACTION-IO-AC07 |
| `review/src/specone_review/findings.py`, `review/src/specone_review/errors.py` | Shared types | ACTION-IO-AC03, ACTION-IO-AC05 |
| `review/tests/test_action_io.py` | Tests | ACTION-IO-AC01, ACTION-IO-AC02, ACTION-IO-AC03, ACTION-IO-AC04, ACTION-IO-AC05, ACTION-IO-AC06, ACTION-IO-AC07 |
| `.github/workflows/ci.yml` | Smoke job: the action on ubuntu, macos and windows against a fixture repo | ACTION-IO-AC01 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `os.environ`, `json`, `decimal.Decimal`, `pathlib` | Python 3.11+ stdlib | Python docs |
| `GITHUB_OUTPUT`, `GITHUB_STEP_SUMMARY`, `GITHUB_EVENT_PATH`, `GITHUB_ACTION_PATH` | GitHub Actions runner | GitHub Actions docs (workflow commands, composite actions) |
| `actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` (v7.1.0) | same pin as specone CI | specone `.github/workflows/ci.yml` |

## New dependencies

None at runtime. A build backend for `pip install` from the checkout is a
build-time dependency and needs the owner's approval (decision 0006).

## Tasks

- [x] 1.1 Write failing tests: `review/action.yml` has one `specone-review` run step, installs from `$GITHUB_ACTION_PATH` and the pinned specone, every `uses:` is a 40-hex SHA (covers: ACTION-IO-AC01)
- [x] 1.2 Write `review/action.yml`, build backend (after approval) and console script; CI smoke job on three OSes (covers: ACTION-IO-AC01) — setuptools approved (D0039) and hash-pinned; the CI smoke job is ready and is turned on with the repository variable `SPECONE_REVIEW_SMOKE`
- [x] 1.3 Write failing tests: only `api-key` and `llm-model` set gives every default of AC02, `specs-path` from `.specone/config.toml` or `specs/features`, `llm-base-url` per provider; missing `llm-model` in `both`/`publish` is invalid (covers: ACTION-IO-AC02)
- [x] 1.4 Implement `Inputs` and `parse_inputs` defaults (covers: ACTION-IO-AC02)
- [x] 1.5 Write failing tests: `max-comments: -1`, `mode: deploy`, bad provider, bad severity each exit 2 naming the input and allowed values, with `StubLlm` and `FakeGitHub` showing zero calls and writes (covers: ACTION-IO-AC03)
- [x] 1.6 Implement validation and `cli.main` exit codes (covers: ACTION-IO-AC03)
- [x] 1.7 Write failing tests: reviewed, reused and analyze runs each write all 8 outputs; `sarif-file` empty with `sarif: false` (covers: ACTION-IO-AC04)
- [x] 1.8 Implement `outputs.py` and output values in `run.py` (covers: ACTION-IO-AC04)
- [x] 1.9 Write failing tests: gate counts deterministic and reproduced findings regardless of `min-severity`/`max-comments`, ignores unconfirmed, applies to carried-over findings, passes with `fail-on: never`, runs after the publish calls in `FakeGitHub.writes` order, logs the failing findings (covers: ACTION-IO-AC05)
- [x] 1.10 Implement `gate.py` and its place in `run.py` (covers: ACTION-IO-AC05)
- [x] 1.11 Write failing tests: repo with no spec makes no LLM call, summary says no specs and how to add one, exit 0 (covers: ACTION-IO-AC06)
- [x] 1.12 Implement the no-spec path (covers: ACTION-IO-AC06)
- [x] 1.13 Write failing tests: empty `api-key` runs deterministic checks only with the note and no failure for that reason; fork pull request and a non-rate-limit 403 write give summary only with the note (covers: ACTION-IO-AC07)
- [x] 1.14 Implement degraded runs (covers: ACTION-IO-AC07)
- [x] 1.15 Run `make check` and `specone validate` (covers: ACTION-IO-AC01, ACTION-IO-AC02, ACTION-IO-AC03, ACTION-IO-AC04, ACTION-IO-AC05, ACTION-IO-AC06, ACTION-IO-AC07) — ruff, mypy and 59 tests pass; branch coverage is 80% (gate 90%) until REVIEW-MAP and FINDINGS-STORE tests cover `gitcmd.Git` and `HttpGitHub`; `specone validate` reports 12 `unknown_ac` errors for the fixture IDs `GREET-AC01` and `A-AC01` in the test files; 2026-12-01 R3/R4 fixer: `make check` green (923 tests, branch coverage 95%), `specone validate --require-tests` 0 errors, 0 warnings
- [x] 1.16 Write a failing test that rejects Windows-style `..\\outside` in `specs-path` before any review call (covers: ACTION-IO-AC03; reuse: `input_env` (`review/tests/test_action_io.py:131`))
- [x] 1.17 Reject backslashes in `_relative_path` and keep the error within the existing input-validation path (covers: ACTION-IO-AC03; reuse: `_relative_path` (`review/src/specone_review/inputs.py:134`))
- [x] 1.18 Run `make -C .. check` and `specone validate --require-tests` (covers: ACTION-IO-AC01, ACTION-IO-AC02, ACTION-IO-AC03, ACTION-IO-AC04, ACTION-IO-AC05, ACTION-IO-AC06, ACTION-IO-AC07; reuse: project check (`Makefile:54`))
- [x] 1.19 Write a failing test for a drive-qualified `specs-path` and reject Windows drive prefixes (covers: ACTION-IO-AC03; reuse: `_relative_path` (`review/src/specone_review/inputs.py:134`))
