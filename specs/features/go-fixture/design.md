# Design: Go end to end: a Go fixture in the matrix and one live Go scenario (GO-FIXTURE)

## Host plan

None.

## Approach

Go detection, init, the spec-scoped Go run and the Go audit already exist (GO-STACK, GO-AUDIT, AUDIT-GO-STDLIB, RUN-SCOPE). This spec adds test data, one scenario and the `skipped` result; the only code change is in `scripts/release_eval.py`.

- Fixtures (AC01): `go-module` (`go.mod` with `go 1.22.0` on line 3, `toolchain go1.22.5` on line 5, a `require` block with `github.com/google/uuid v1.6.0` and `golang.org/x/sys v0.15.0 // indirect`, a `go.sum` with their real published `h1:` lines, `greet/greet.go`, `greet/greet_test.go` with `TestHello` (it names no AC; the AC03 test gives the copy's test the GREET AC name, so this repository's validate stays clean), `cmd/greeter/main.go`; stdlib imports only) and `go-workspace` (`go.work` with `go 1.23.4` using `./api` and `./worker`; `api/go.mod` `go 1.22.3`, `worker/go.mod` `go 1.21.6`). `go.work`'s version appears nowhere else, so a test proves it is never read. `evals/mass/runner.py` finds fixtures by their `expected.json`: no runner change.
- Fixture tests (AC01 to AC04) in `evals/mass/tests/test_go_fixture.py`, run by `make mass`: the matrix on both fixtures (`run_matrix`); init and validate in a subprocess; `testrun GREET --phase red` on an initialised copy; `go test ./...` with `GOPROXY=off` under `skipUnless(shutil.which("go"), "go not installed")`; audit in process with `specone.audit.http_fetch` replaced by a small fake and `PATH` set to an empty folder (no `go`).
- Scenario (AC05): `evals/build/13-go-quick-lane.toml` on `go-module` with the seed `go-greet-shout-spec` (spec `GREET-SHOUT`, app `proj`, quick lane via `states`), `[host] requires = ["go"]` (the runner already skips with `needs go`), checks `runs` (red, green, verify matched), `state` done, a `command` grep for `GREET[-_]SHOUT[-_]AC01` in `greet/*_test.go`, and a `command` `go test ./...` exit 0.
- Release eval (AC05): `SCENARIOS` gains the Go scenario last; `build_table` writes `skipped` for a row with `runs == 0`, never a regression; `check` already fails only on `FAIL (regression)`; docstrings and help say six.
- Docs (AC06): fixture README rows, README Quick start sentence, CONTRIBUTING "six eval scenarios", evals README seed row; checked by `plugin/cli/tests/test_go_fixture_docs.py`.
- Amends: AC text of QA-MASS-AC01 and RELEASE-EVAL-AC01, AC02, AC03, AC05 and the RELEASE-EVAL Constraint, then `specone amend` for each spec.

Rejected: a new CI job or `setup-go` step (Constraints); a runner option for Go (the `[host] requires` skip exists); listing dependencies in `stack.md` (CLI-STACK keeps them in `stack-deps.md`, which `stack.md` names; the AC02 test reads both).

## Files to change

| File | Change | ACs |
|---|---|---|
| evals/mass/fixtures/go-module/ | New fixture with expected.json | GO-FIXTURE-AC01, GO-FIXTURE-AC02, GO-FIXTURE-AC03, GO-FIXTURE-AC04 |
| evals/mass/fixtures/go-workspace/ | New fixture with expected.json | GO-FIXTURE-AC01, GO-FIXTURE-AC04 |
| evals/mass/fixtures/README.md | Two table rows | GO-FIXTURE-AC06 |
| evals/build/13-go-quick-lane.toml | New live scenario | GO-FIXTURE-AC05 |
| evals/seeds/go-greet-shout-spec/ | New seed: spec GREET-SHOUT | GO-FIXTURE-AC05 |
| evals/README.md | Seed table row | GO-FIXTURE-AC06 |
| scripts/release_eval.py | Sixth scenario, `skipped` result | GO-FIXTURE-AC05 |
| README.md | Quick start: Python, Node and Go tested end to end | GO-FIXTURE-AC06 |
| CONTRIBUTING.md | Six release scenarios | GO-FIXTURE-AC06 |
| evals/mass/tests/test_go_fixture.py | New: fixture tests | GO-FIXTURE-AC01, GO-FIXTURE-AC02, GO-FIXTURE-AC03, GO-FIXTURE-AC04 |
| plugin/cli/tests/test_release_eval.py | Six scenarios; Go row and `skipped` tests | GO-FIXTURE-AC05 |
| plugin/cli/tests/test_go_fixture_docs.py | New: docs and scenario file tests | GO-FIXTURE-AC05, GO-FIXTURE-AC06 |
| specs/features/qa-mass/spec.md | AC01 text (amend) | GO-FIXTURE-AC01 |
| specs/features/release-eval/spec.md | AC01, AC02, AC03, AC05 text and Constraint (amend) | GO-FIXTURE-AC05 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib `unittest`, `tomllib`, `subprocess` | python >=3.11 | already used in evals/mass/tests/test_runner.py and scripts/release_eval.py |
| `evals/mass/runner.py` `run_matrix` | in repo | evals/mass/runner.py:558 |
| `evals/agent/runner.py` `[host] requires` skip | in repo | evals/agent/runner.py:1318 |

## New dependencies

None.

## Tasks

### 1. Failing tests

- [x] 1.1 Write failing tests for the fixture matrix, init and validate, the Go run and the audit on the Go fixtures (covers: GO-FIXTURE-AC01, GO-FIXTURE-AC02, GO-FIXTURE-AC03, GO-FIXTURE-AC04; reuse: run_matrix (evals/mass/runner.py:558), prepare (evals/mass/runner.py:127))
- [x] 1.2 Write failing tests for the sixth scenario, the `skipped` result and the scenario file (covers: GO-FIXTURE-AC05; reuse: Eval (plugin/cli/tests/test_release_eval.py:144))
- [x] 1.3 Write failing tests for the docs (covers: GO-FIXTURE-AC06; reuse: new pattern: plain text reads of four docs)

### 2. Code

- [x] 2.1 The two Go fixtures (covers: GO-FIXTURE-AC01, GO-FIXTURE-AC02, GO-FIXTURE-AC03, GO-FIXTURE-AC04; reuse: python-flask fixture (evals/mass/fixtures/python-flask/expected.json))
- [x] 2.2 Go scenario, seed and the release eval's sixth row and `skipped` result (covers: GO-FIXTURE-AC05; reuse: build_table (scripts/release_eval.py:237), 02-quick-lane (evals/build/02-quick-lane.toml))
- [x] 2.3 Docs (covers: GO-FIXTURE-AC06; reuse: new pattern: prose edits)
