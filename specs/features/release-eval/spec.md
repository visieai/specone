---
id: RELEASE-EVAL
title: One paid eval run per release on the built dist, compared with the previous release
status: active
owner: akmamun
app: cli
code: [scripts/release_eval.py, scripts/release_check.py, evals/agent/runner.py, Makefile, CONTRIBUTING.md]
tests: [plugin/cli/tests/, evals/agent/tests/]
test: make -C ../.. test-spec SPEC=RELEASE-EVAL
depends_on: [QA-MASS, RELEASE-CHECK, MAKE-RELEASE, INSTALL-ANY-TOOL]
last_reviewed: 2026-12-24
---

# One paid eval run per release on the built dist, compared with the previous release

## Purpose

A skill can break while every unit test passes, because only a live agent run shows how the skills behave. Today the agent evals run only by hand, on the source `plugin/` folder, and their results are not kept. The maintainer runs `make release-eval` once per release. It runs five core scenarios once each with the main model on the built dist (the files users install). It writes a result table into that release's notes and compares it with the previous release's table. A scenario that passed before and fails now blocks the release until it is fixed or the owner accepts it. So a skill regression is found before users see it. Measured by: the eval table in each release's notes (plan item H1).

## Users and scenarios

- The maintainer ran `make release VERSION=X.Y.Z` and committed the release commit. They run `make release-eval`, commit the updated `CHANGELOG.md`, then run `make release-check`.
- A scenario that passed in the previous release fails now. `make release-eval` marks it as a regression and exits 1. `make release-check` fails until the maintainer fixes it and runs the eval again, or the owner accepts it.
- The first release with this feature has no earlier table: nothing is compared and nothing blocks.

## Requirements

- When the maintainer runs `make release-eval`, the system shall build the dist and run the six release scenarios once each with the main model on it.
- When the run finishes, the system shall write the result table, with the previous release's results beside it, into the current version's `CHANGELOG.md` section.
- When a scenario passed in the previous table and fails now, the system shall mark it as a regression and exit 1.
- If the run cannot start or is stopped, the system shall leave `CHANGELOG.md` unchanged.
- When `make release-check` runs, the system shall fail while the current version has no fresh eval table or has a regression the owner has not accepted.

## Acceptance criteria

### RELEASE-EVAL-AC01: One target runs the release scenarios on the built dist

- **Given** a committed release commit whose `CHANGELOG.md` has a `## [X.Y.Z]` section for the version in `specone.__version__`
- **When** `make release-eval PY=<p>` runs
- **Then** it builds the dist with `scripts/dist.py build --repo .`, then runs `evals/agent/runner.py --runs 1 --model-main --json --plugin-dir build/dist/plugin` on these six scenarios, in this order: `evals/init/01-confirm-stack.toml`, `evals/spec/05-valid-draft.toml`, `evals/spec-review/01-po-review.toml`, `evals/fix/01-new-owning-spec.toml`, `evals/secure/01-no-spec-needed.toml`, `evals/build/13-go-quick-lane.toml`
- **And** the runner's new `--plugin-dir <folder>` option replaces the source `plugin/` folder in every agent call and in `--dry-run` output; without it the runner behaves as before
- **And** the runner's JSON gives each scenario `agent_calls`: the number of agent calls (turns) it made over all its runs

### RELEASE-EVAL-AC02: The result table goes into the release notes

- **Given** a finished run of AC01 (the runner exited 0 or 1)
- **When** `make release-eval` writes the result
- **Then** the `## [X.Y.Z]` section of `CHANGELOG.md` ends with a `### Evals` subsection: one line `Built dist from <12-character commit>, 1 run per scenario, model <model>.`, then a table with the columns `Scenario`, `Result`, `Agent calls`, `Previous result` and `Previous calls`, one row per scenario in AC01's order
- **And** `Scenario` is `<folder>/<file stem>` (for example `init/01-confirm-stack`), and `Result` is `pass`, `FAIL` or `skipped` (a scenario the runner skipped, with 0 runs; neither a pass nor a regression); a check the runner reports as skipped counts neither way, as in the runner
- **And** a second run for the same version replaces that `### Evals` subsection, and every other line of `CHANGELOG.md` stays unchanged

### RELEASE-EVAL-AC03: A scenario that passed before and fails now is a regression

- **Given** an earlier `## [x.y.z]` section with a `### Evals` table (the previous table is the nearest one below the current section)
- **When** `make release-eval` writes the table
- **Then** `Previous result` and `Previous calls` come from that row of the previous table, and are `-` when there is no previous table or the scenario has no row in it
- **And** a scenario with previous result `pass` and result `FAIL` gets the result `FAIL (regression)`, and the command exits 1 after writing the table; with no regression it exits 0
- **And** a previous result that is `FAIL`, `FAIL (regression)`, `FAIL (accepted: <reason>)` or `skipped` is not a pass, so failing again is a plain `FAIL`; a `FAIL` with previous result `-` is also a plain `FAIL` and does not change the exit code; a `skipped` result is never a regression and does not change the exit code
- **And** a previous table that cannot be read (no table rows, or no `Scenario` and `Result` columns) counts as no previous table, and the command prints a warning naming its version

### RELEASE-EVAL-AC04: A run that cannot finish writes nothing

- **Given** a `CHANGELOG.md` with no section for the current version, a failed dist build, a runner exit 2 (for example `claude` is not installed), or a run stopped with Ctrl-C
- **When** `make release-eval` runs
- **Then** `CHANGELOG.md` is unchanged
- **And** the exit code is 2 and the message names the cause (for a missing section: run `make release VERSION=X.Y.Z` first); after Ctrl-C the exit code is 130

### RELEASE-EVAL-AC05: The release check reads the table

- **Given** a release commit
- **When** `make release-check` runs
- **Then** after the other parts of RELEASE-CHECK-AC01 it runs a last part, `release-eval`, which starts no agent and reads only `CHANGELOG.md` and git
- **And** the part fails when the current version's section has no `### Evals` subsection, when a row's result is `FAIL (regression)`, or when files under `plugin/` other than those under `plugin/cli/tests/` changed between the commit named in the subsection and `HEAD` (the table is stale); its log names which case and the command to run
- **And** when that commit is not in the history of `HEAD`, or `git` cannot run, the table counts as stale and the log says why
- **And** it passes when every regression row was changed by the owner to `FAIL (accepted: <reason>)` with a non-empty reason; a plain `FAIL` that is not a regression, or a `skipped` row, does not fail it
- **And** its summary line comes last, after `releases-stale`, and it follows RELEASE-CHECK-AC02 for logs, order and exit code

### RELEASE-EVAL-AC06: The release rules name the eval run

- **Given** the release bullets of `CONTRIBUTING.md` ("Commits, versions and pull requests")
- **When** a maintainer reads how to cut a release
- **Then** they say to run `make release-eval` after the release commit and before `make release-check`, that it costs money and only the owner starts it, and to commit the updated `CHANGELOG.md`
- **And** they say that only the owner accepts a regression, by changing its result to `FAIL (accepted: <reason>)`; an agent never writes that change and `scripts/release_eval.py` has no option that writes it

## Constraints and non-goals

- Common practice followed: a fixed smoke set of evals with a stored baseline and a fail-on-regression gate, as promptfoo's eval comparisons and pytest-benchmark's `--benchmark-compare-fail` do; the release notes follow Keep a Changelog, and the release workflow already publishes the version section as the GitHub Release notes (`dist.py notes`).
- Owner-triggered because a live run costs money: no CI job, other make target, release workflow step or skill runs `make release-eval`. `make release-check` only reads its table.
- One run per scenario (`--runs 1`), not the runner's default 5: a single flaky failure shows as a regression, and the owner fixes it, re-runs or accepts it.
- `--model-main`: the release run uses the maintainer's main model, as the runner's docs say for the final release check.
- The six scenarios are a fixed list in `scripts/release_eval.py`, one per core skill (init, spec, spec-review, fix, security) and one live Go build last (GO-FIXTURE-AC05). Changing the list is a spec change. A scenario added later has `-` as its previous result.
- No new file or folder for results: the table in `CHANGELOG.md` is the only record, so the comparison reads the previous section.
- A re-run replaces the whole table, so an owner's acceptance is dropped and must be written again if the regression remains.
- A table is stale when anything under `plugin/` other than `plugin/cli/tests/` changed after the commit it names (the dist is built from `plugin/`, and the CLI tests are not shipped); a change to docs, `evals/`, `plugin/cli/tests/` or `CHANGELOG.md` alone needs no new run.
- Owner acceptance is a text change in `CHANGELOG.md`, so it is a process rule (AC06), as recording the release-check result in `docs/PROGRESS.md` is (RELEASE-CHECK-AC04); no hook blocks an agent from the edit.
- The dist build writes the local `dist` branch as `make dist` does (INSTALL-ANY-TOOL); nothing is pushed.
- Not covered: a per-scenario timeout (the runner's own limits apply), parallel scenarios (`--jobs` stays 1), and comparing agent calls; a rise in calls is shown, never blocks.
- The dist is built from `HEAD`, so uncommitted changes are not evaluated; RELEASE-CHECK-AC03's dirty-tree warning names them, and the stale check compares commits only.
- Two `make release-eval` runs in one folder at the same time are not supported: both build `build/dist/` and write `CHANGELOG.md`.
- `make release-check` keeps every other rule of RELEASE-CHECK; this spec only adds the sixth part.
- No new dependency; standard library only.
- Tests: 1-2 per Then/And clause; no repeated cases; no layout checks. Tests use a stub agent and a stub runner; no test starts a model.

## Glossary

- **Built dist**: the install tree `scripts/dist.py build` writes to `build/dist/` from `HEAD`; its `plugin/` folder is what users install.
- **Release scenarios**: the six eval scenarios of AC01.
- **Regression**: a scenario whose previous result was `pass` and whose result is now `FAIL`.
- **Previous table**: the `### Evals` table of the nearest older version section that has one.
- **Agent call**: one headless `claude -p` call in an eval run (one turn).

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

- [x] Decided (recommended, owner to confirm): the five scenarios are init/01-confirm-stack, spec/05-valid-draft, spec-review/01-po-review, fix/01-new-owning-spec, secure/01-no-spec-needed.
- [x] Decided (recommended, owner to confirm): the result is kept only in the CHANGELOG version section (no separate results file).
- [x] Decided (recommended, owner to confirm): the owner accepts a regression by editing its row to `FAIL (accepted: <reason>)`; no accept option in the script.
- [x] Decided (recommended, owner to confirm): `make release-check` fails on a missing table, an unaccepted regression or a stale table (`plugin/` changed after the eval commit).

## History

- 2026-12-23: Created.
- 2026-12-23: Written from plan item H1 (docs/proposals/2026-12-22-harness-measure.md), moved into v0.32 by the owner.
- 2026-12-23: Revised after spec review: a first-time FAIL, a missing eval commit or git, dirty tree and parallel runs.
- 2026-12-23: RELEASE-EVAL-AC05 amended: AC05: RELEASE-CHECK-AC01 gained a changelog part (audit 2026-12-23), so release-eval is the last part, not the sixth.
- 2026-12-23: To be amended by GO-FIXTURE (v0.32): RELEASE-EVAL-AC01 (a sixth scenario, `evals/build/13-go-quick-lane.toml`, last) and AC02, AC03, AC05 (a scenario the runner skips reads `skipped`, neither a pass nor a regression); the Constraint "five scenarios" becomes six. AC text unchanged until `specone amend` and the owner's approval.
- 2026-12-23: Amended by GO-FIXTURE: AC01 runs six scenarios (`evals/build/13-go-quick-lane.toml` last); AC02, AC03 and AC05 add the result `skipped` (0 runs), neither a pass nor a regression; the Constraint and Glossary say six.
- 2026-12-23: RELEASE-EVAL-AC01, RELEASE-EVAL-AC02, RELEASE-EVAL-AC03, RELEASE-EVAL-AC05 amended: GO-FIXTURE (v0.32): RELEASE-EVAL-AC01 runs six scenarios with evals/build/13-go-quick-lane.toml last; AC02, AC03 and AC05 add the result skipped (0 runs), neither a pass nor a regression.
- 2026-12-24: Done (full lane); change note changes/2026-12-24-release-eval.md.
- 2026-12-24: RELEASE-EVAL-AC05 amended: fix: test-only CI fixes made the eval table stale; files under plugin/cli/tests/ are not shipped, so they no longer make it stale (owner decision 2026-12-24)
- 2026-12-24: Done (full lane); change note changes/2026-12-24-release-eval-2.md.
