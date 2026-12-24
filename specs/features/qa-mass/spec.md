---
id: QA-MASS
title: Mass testing: fixture matrix, public repos, repeated evals
status: draft
owner: akmamun
app: cli
code: [evals/mass/runner.py, evals/mass/fuzz.py, evals/mass/bench.py, evals/mass/fixtures/, evals/corpus/, evals/agent/runner.py, evals/ab/runner.py]
tests: [evals/mass/tests/, evals/agent/tests/, evals/corpus/tests/, evals/ab/tests/]
depends_on: [CLI-VALIDATE, CLI-STACK, CLI-INIT]
last_reviewed: 2026-11-30
---

# Mass testing: fixture matrix, public repos, repeated evals

## Purpose

Unit tests check one case at a time. specone must also work on the many shapes real projects have, and its AI steps must work most of the time, not just once (D0022). This spec adds tests at scale. Every CLI command runs on a set of made-up projects in CI. A read-only run over public repositories looks for crashes. The spec parser is fed many real and broken spec files. Each plugin eval runs several times and must pass often enough. These checks are part of the Phase 1 exit.

## Users and scenarios

- CI runs the fixture matrix on every pull request.
- A maintainer runs the corpus script before a release, after approving the network clones.
- A skill author runs its eval 5 times and sees the pass rate.

## Requirements

- When the fixture matrix runs, the system shall run every CLI command on every fixture shape listed in D0022.
- When the corpus runs, the system shall only read the cloned repositories and record crashes and timings.
- When the spec parser reads any file, the system shall never crash.
- When a plugin eval runs, the system shall run it N times and report a pass rate.

## Acceptance criteria

### QA-MASS-AC01: Fixture matrix

- **Given** fixture projects for each shape in D0022, listed by their real names in `evals/mass/fixtures/README.md` (one fixture may cover several shapes): Python with requirements only (pinned and unpinned), pyproject (PEP 621), Poetry, uv, Pipfile, a Dockerfile-only runtime (the pilot backend shape), FastAPI, Django and Flask; Node with npm, pnpm and yarn; Go with one module (`go-module`) and a `go.work` workspace (`go-workspace`); a monorepo; and broken and empty manifests
- **When** the fixture matrix runs in CI
- **Then** every CLI command that exists in this version runs on every fixture; no run crashes (a Python traceback, or `--json` output that does not match its schema); and the run fails, naming the command and fixture, when a crash happens

### QA-MASS-AC02: Read-only corpus run

- **Given** `evals/corpus/` listing public repositories (target: 50 or more, mixed Python and Node)
- **When** the corpus script runs, after the maintainer approves the network clones
- **Then** each repository is shallow-cloned into a temporary folder; `specone stack detect`, `specone init --dry-run` and `specone validate` run on each; a report records each crash and each command's time per repository; no file in the cloned repositories changes; and the run passes only with zero crashes

### QA-MASS-AC03: Spec parser never crashes

- **Given** spec files taken from public repositories (for example the SpecMine corpus from arXiv 2608.25202) and broken spec files (empty, cut-off front matter, invalid UTF-8, very large)
- **When** `specone validate --json` runs on each
- **Then** it never crashes: each file gives a `specone.validate/1` result with exit code 0 or 1, and problems are reported as issues

### QA-MASS-AC04: Repeated agent evals

- **Given** a plugin eval scenario in `evals/`
- **When** the eval runner runs it
- **Then** the scenario runs N times (default 5), the runner reports the pass rate, and the skill is accepted only at a pass rate of 80% or more; below that, the runner exits 1 and names the scenario

### QA-MASS-AC05: Speed benchmark

- **Given** a generated project with 200 specs of 7 ACs each and 2,000 test files
- **When** the benchmark runs `specone validate`, `specone status`, `specone context <id>` and `specone next` 5 times each on the CI `ubuntu-latest` runner
- **Then** it reports the median time of each command and marks each median of 300 ms or more as too slow (D0023); a slow result is a warning and does not fail CI

### QA-MASS-AC06: A/B benchmark against plain prompting

- **Given** the benchmark apps and tasks in `evals/ab/`, each task with hidden acceptance tests
- **When** the A/B runner runs every task 3 times with a plain prompt (A) and with `/specone:spec` (B)
- **Then** `docs/research/ab-results.md` reports per side the hidden-test pass rate, regressions, out-of-scope file changes, rework loops, questions, tokens and time; and the A/B gate requires B's hidden-test pass rate to be higher than A's with no more regressions or out-of-scope changes than A (D0030)

## Constraints and non-goals

- Phase 1 exit (D0022): the fixture matrix passes, the corpus run has zero crashes, and the agent evals meet the 80% bar.
- Network clones need approval each time they run. The corpus never runs in CI.
- External spec corpus (AC03): a pinned download step (URL and SHA-256) for a public spec corpus such as SpecMine runs only behind the same approval as the corpus clones; without it, the fuzz uses this repo's specs and the `evals/seeds/` files.
- Speed (AC05): the measured baseline on the 200-spec project is about 480 ms for `validate`, `status` and `context` (`next` 113 ms); the target is under 300 ms.
- Fixtures are made up for the tests. No code is copied from the pilot project or from corpus repositories.
- Secret files are never opened; the CLI's denylist applies (CLI-PROJECT-AC03).
- The fixture matrix grows as each CLI command ships; the speed target itself is stated in the CLI-CORE Constraints.

## Glossary

- **Fixture:** a small made-up project used by tests.
- **Corpus:** a list of real public repositories used for read-only test runs.
- **Shallow clone:** a git clone of only the latest commit, which is fast and small.
- **Pass rate:** the share of runs of one eval scenario that pass.
- **Crash:** the command stops with a Python traceback, or its JSON output breaks its schema.

## Open questions

## History

- 2026-11-30: Created in the final consistency pass for D0022 mass testing (a Phase 1 exit criterion that had no spec); holds the CLI-CORE speed benchmark as a non-blocking check.
- 2026-12-01: ACs approved by the product owner (akmamun) to start Phase 1.
- 2026-12-01: Added the A/B benchmark (D0030), at the product owner's request.
- 2026-12-01: Changed by the approved cleanup proposal (item 27).
- 2026-12-01: Changed by the approved cleanup proposal (item 39).
- 2026-12-01: Step 1.7 build: front matter `code` and `tests` list the new runners (`fuzz.py`, `bench.py`, `evals/corpus/runner.py`, `evals/ab/runner.py`) and their test folders; no AC text changed.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-7-qa-followups.md items 1 and 5): Constraints: pinned external spec corpus behind approval; speed baseline and target.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-02: Changed by the product owner (owner plan 2026-12-02 (PROGRESS section G)): AC06 runs each task 3 times, side B is `/specone:spec` only (B.3 removed `/specone:build`), and the result is not a Phase 1 exit condition.
- 2026-12-23: Amended by RELEASE-EVAL-AC01: no AC changed: the eval runner gains `--plugin-dir` and a per-scenario `agent_calls` in its JSON.
- 2026-12-23: To be amended by GO-FIXTURE (v0.32): QA-MASS-AC01 (the fixture list gains the Go shapes: one module `go-module` and a `go.work` workspace `go-workspace`). AC text unchanged until `specone amend` and the owner's approval.
- 2026-12-23: Amended by GO-FIXTURE: QA-MASS-AC01 lists the Go shapes (`go-module`, `go-workspace`).
