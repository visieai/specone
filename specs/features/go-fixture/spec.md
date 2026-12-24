---
id: GO-FIXTURE
title: Go end to end: a Go fixture in the matrix and one live Go scenario
status: active
owner: akmamun
app: cli
code: [evals/mass/fixtures/go-module/, evals/mass/fixtures/go-workspace/, evals/mass/fixtures/README.md, evals/build/13-go-quick-lane.toml, evals/seeds/go-greet-shout-spec/, evals/README.md, scripts/release_eval.py, README.md, CONTRIBUTING.md]
tests: [evals/mass/tests/test_go_fixture.py, plugin/cli/tests/test_release_eval.py, plugin/cli/tests/test_go_fixture_docs.py]
test: make -C ../.. test-spec SPEC=GO-FIXTURE && cd ../.. && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -q evals.mass.tests.test_go_fixture
depends_on: [QA-MASS, GO-STACK, GO-AUDIT, AUDIT-GO-STDLIB, RUN-SCOPE, RELEASE-EVAL]
last_reviewed: 2026-12-24
---

# Go end to end: a Go fixture in the matrix and one live Go scenario

## Purpose

specone detects Go apps (GO-STACK) and audits Go modules (GO-AUDIT, AUDIT-GO-STDLIB), but only unit tests cover that. No Go project goes through specone end to end, as the Python and Node fixtures do in the fixture matrix. So a Go break between commands, such as init writing a config that validate rejects, would reach users. This spec adds two Go fixtures to the free fixture matrix and one paid live Go scenario to the release eval. Measured by: in CI, the Go fixtures pass the same fixture-matrix checks as the Python and Node fixtures; the Go scenario passes in the release eval table; and the docs name Go as covered.

## Users and scenarios

- CI runs `make mass` on every pull request; the Go fixtures run with the others, at no cost.
- The owner runs `make release-eval` once per release; the Go scenario is one of its rows.
- A contributor reads the fixture list or the README and sees that Go is tested like Python and Node.

## Requirements

- When the fixture matrix runs, the system shall run every CLI command on the Go fixtures and compare the results with their `expected.json`.
- When the Go fixture checks run, the system shall check init, validate, a spec-scoped test run and an offline audit on the Go fixture.
- If Go is not installed, the system shall skip the checks that run Go and not fail them.
- When `make release-eval` runs, the system shall run the Go scenario after the five existing scenarios.

## Acceptance criteria

### GO-FIXTURE-AC01: Two Go fixtures in the fixture matrix

- **Given** two new fixtures in `evals/mass/fixtures/`, each with an `expected.json` in the `specone.mass-fixture/1` format: `go-module` (one module `example.com/greeter` with `go 1.22.0` on line 3 and `toolchain go1.22.5` on line 5, two packages `greet/` and `cmd/greeter/`, a `greet/greet_test.go`, a `require` block with one direct and one `// indirect` module, and a `go.sum`) and `go-workspace` (a root `go.work` that uses `./api` and `./worker`, each folder its own module with its own `go` line)
- **When** the fixture matrix (`evals/mass/runner.py`) runs
- **Then** every CLI command runs on both fixtures with no crash, as for every other fixture (QA-MASS-AC01)
- **And** for `go-module`, `stack detect` and `init` match `expected.json`: one root app with language `go`, runtime `go` `1.22.0` from `go.mod` line 3, both modules as dependencies (the indirect one in group `indirect`, the direct one resolved from `go.sum`), test command `go test ./...` and lint command `go vet ./...`
- **And** for `go-workspace`, they match two apps, `api` and `worker`, none at the root, each with its own Go version; `go.work` is not read

### GO-FIXTURE-AC02: init and validate work on the Go fixture

- **Given** a copy of `go-module`, named after the fixture
- **When** `specone init --json` runs on it, then `specone validate --json`
- **Then** init exits 0 and writes `.specone/config.toml` with one `[[apps]]` row for `go-module` whose `test` is `go test ./...`, and a `stack.md` for it that names Go `1.22.0`, the toolchain `go1.22.5`, the module path `example.com/greeter` and its `stack-deps.md`, which names both required modules
- **And** validate then exits 0 with no errors

### GO-FIXTURE-AC03: A spec-scoped Go test run names the right packages

- **Given** the initialised `go-module` copy, a spec `GREET` with one AC `GREET-AC01` written by the test, and the copy's `greet/greet_test.go`, whose test the test names `TestGREET_AC01_says_hello` (the stored fixture's test names no AC, so this repository's `validate` reports no unknown AC, TEST-HYGIENE-AC03)
- **When** `specone testrun GREET --phase red --json` runs
- **Then** the recorded run's command is `go test ./greet` (only the package folder of the file that names the AC, not `./cmd/greeter`) and it has `scope: "spec"` (RUN-SCOPE-AC01), with or without `go` on `PATH` (without it the run exits 127)
- **And** with `go` on `PATH`, `go test ./...` on the copy exits 0 with `GOPROXY=off`, so the fixture's own tests pass with no network
- **And** with no `go` on `PATH`, the check that needs Go is reported as skipped with the reason `go not installed`, and the rest of the Go fixture checks still run and pass

### GO-FIXTURE-AC04: audit reads the Go fixtures offline

- **Given** a copy of `go-module` and of `go-workspace`, and the OSV call replaced by a fake answer in the test, as `plugin/cli/tests/test_go_audit.py` does (no network)
- **When** `specone audit --json` runs on each copy
- **Then** for `go-module` the OSV queries are the two required modules at their go.mod versions (ecosystem Go) and one `stdlib` query at `1.22.5`, and `go_stdlib` has one item with directive `toolchain`, written `go1.22.5`, source `go.mod` and line 5 (AUDIT-GO-STDLIB-AC01)
- **And** a fake advisory for the indirect module shows as an advisory whose `upgrade_to` keeps its leading `v` (GO-AUDIT-AC01)
- **And** for `go-workspace`, `go_stdlib` has one item for `api` and one for `worker`, each with its own module's version
- **And** the test runs with no `go` on `PATH`, so no Go command runs and the result never depends on a Go install or a module cache

### GO-FIXTURE-AC05: One live Go scenario in the release eval

- **Given** the eval scenario `evals/build/13-go-quick-lane.toml`: fixture `go-module`, the seed `go-greet-shout-spec` (spec `GREET-SHOUT`, approved in the quick lane, one AC: `greet.Shout("ana")` returns `"HELLO ANA!"`), `[host] requires = ["go"]`, and the user script `/specone:spec GREET-SHOUT`
- **When** the eval runner runs it
- **Then** it passes when: a red run of `GREET-SHOUT` is recorded with `matched` true (its new test failed as a red run should), then a green run and a verify run with `matched` true; the spec ends in state `done`; a `_test.go` file under `greet/` names `GREET-SHOUT-AC01`; and `go test ./...` exits 0 in the project
- **And** without `go` on `PATH` the runner reports the scenario as skipped (`needs go`), never as failed
- **And** `make release-eval` runs it once with the main model, as the sixth scenario after the five of RELEASE-EVAL-AC01, and the result table has a row `build/13-go-quick-lane`; its first previous result is `-`
- **And** a scenario the runner skipped (0 runs) gets the result `skipped` in the table, not `FAIL`: it is not a pass, never a regression, does not change the exit code and does not fail `make release-check`; a later `FAIL` after a previous `skipped` is a plain `FAIL`

### GO-FIXTURE-AC06: The docs name Go as covered

- **Given** the docs that list what is tested
- **When** a reader looks for which languages specone tests end to end
- **Then** `evals/mass/fixtures/README.md` has one table row for `go-module` and one for `go-workspace`, with their shape and main checks
- **And** the README's Quick start says that Python, Node and Go projects are each tested end to end in CI on fixture projects
- **And** `CONTRIBUTING.md`'s release bullets name six release scenarios, and `evals/README.md`'s seed table names the `go-greet-shout-spec` seed

## Constraints and non-goals

- CI job: the `mass` job of `.github/workflows/ci.yml` (`make mass` on `ubuntu-latest`), which already runs the fixture matrix and `evals/mass/tests/`; the release workflow's `mass` job runs it too. No new job and no new CI step.
- Go in CI: the `ubuntu-latest` runner image ships Go, so the Go-run check of AC03 runs there. No `setup-go` step is added. If a later image drops Go, that check is skipped (AC03) and the rest still runs.
- No network in CI: the fixture code imports only the standard library, so `go test` needs no module download (checked with `GOPROXY=off`); the audit check uses a fake OSV answer. The two required modules are real public modules, and `go.sum` holds their real published `h1:` lines, so Go accepts the file. Writing those lines once at build time is a read-only lookup on `sum.golang.org`.
- The paid scenario runs only when the owner starts `make release-eval` (RELEASE-EVAL Constraints). No CI job, other make target or skill runs it. Cost: one quick-lane build run per release with the main model, about the cost of one run of `evals/build/02-quick-lane.toml` (an estimate: roughly 20 to 40 agent calls). The table's `Agent calls` column shows the real number.
- The Go scenario needs Go on the owner's machine. Without it the row reads `skipped` (AC05); it is not a regression, but the Go measure is then not met for that release.
- The fixtures are made up and small: one or two lines of code per file, as the fixture README asks. Nothing is copied from pilot projects or real repositories.
- `go.work` is never read by specone (AUDIT-GO-STDLIB-AC02); the `go-workspace` fixture proves this end to end and adds no new behavior.
- Not covered: running `go vet`, `go mod graph` in the audit (the transitive check of GO-AUDIT), Windows or macOS runs of the Go checks (the `mass` job is Linux only), and more than one live Go scenario.
- Amends approved ACs, each through `specone amend` and the owner's approval: QA-MASS-AC01 (the fixture list gains the Go shapes: a single module and a `go.work` workspace) and RELEASE-EVAL-AC01 (six scenarios, not five; the Go scenario is last), and RELEASE-EVAL-AC02, AC03 and AC05 (a skipped scenario's result is `skipped`, which is neither a pass nor a regression). RELEASE-EVAL's Constraint "The five scenarios are a fixed list" becomes six.
- No new dependency; standard library only.
- Tests: 1-2 per Then/And clause; no repeated cases; no layout checks. The live scenario's own checks are its test; no unit test starts a model.

## Glossary

- **Fixture matrix**: `evals/mass/runner.py`, which runs every CLI command on every fixture in `evals/mass/fixtures/` and compares results with each `expected.json` (QA-MASS-AC01).
- **Go workspace**: a `go.work` file that groups several Go modules in one folder tree.
- **Spec-scoped run**: a red or green test run narrowed to the spec's own test files (RUN-SCOPE); for Go, the package folders of those files.
- **Release eval**: `make release-eval`, the owner-started paid run of fixed scenarios on the built dist (RELEASE-EVAL).
- **Seed**: a small overlay in `evals/seeds/<name>/` copied on top of a fixture for one scenario.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-23: Created (owner: Go end-to-end coverage in v0.32).
- 2026-12-23: Owner: installs Go 1.22+ locally (`brew install go`); until then the local Go row is skipped, CI runs it.
- 2026-12-23: AC02: the required modules are named in `stack-deps.md`, which `stack.md` links (the code's split). AC03: the stored fixture test names no AC; the test gives the copy's test the GREET AC name, so the repository's validate stays clean. Front matter `test:` also runs `evals/mass/tests/test_go_fixture.py`.
- 2026-12-23: GO-FIXTURE-AC02, GO-FIXTURE-AC03 amended: AC text aligned with the code after the v0.32 integration (merge fixes, 2026-12-23)
- 2026-12-24: Done (full lane); change note changes/2026-12-24-go-fixture.md.
