---
id: RELEASE-CHECK
title: One local release check runs the CI checks that can run before the release push
status: active
owner: akmamun
app: cli
code: []
tests: []
depends_on: [QA-MASS, TEST-FAST, MAKE-RELEASE, RELEASE-GUARD]
last_reviewed: 2026-12-24
---

# One local release check runs the CI checks that can run before the release push

## Purpose

The release pull request of v0.31.0 failed its first CI run on stale eval data that only `make mass` checks. The maintainer had run only `make check` locally. `make release-check` runs, in one command, `make check`, `make mass` and `make tool-check`. It also runs the two stale-file checks: `dist.py releases --check`, which `make dist` refuses on, and `dist.py skills --check` for the portable skills. So the release pull request's first CI run does not fail on a check that could have run locally.

## Users and scenarios

- The maintainer prepared a release with `make release VERSION=X.Y.Z` and runs `make release-check` once before pushing the release pull request.
- A part fails: the maintainer sees which part failed and its log, fixes it, commits the fix and runs the command again.

## Requirements

- When `make release-check` runs, the system shall run `make check`, `make mass`, `make tool-check` and the portable-skill and skill-release stale checks, and fail when any of them fails.
- When one part fails, the system shall still run the other parts and report every part's result.
- When the release rules describe the release steps, the system shall tell the maintainer to run `make release-check` before the release push and record its result.

## Acceptance criteria

### RELEASE-CHECK-AC01: One target runs every release check

- **Given** a checkout with the dev tools set up
- **When** `make release-check BIN=<b> PY=<p>` runs
- **Then** it runs, in this order: `make check BIN=<b> PY=<p>`, `make mass PY=<p>`, `make tool-check PY=<p>`
- **And** then `PYTHONPATH=plugin/cli/src <p> scripts/dist.py skills --check --repo .` and the same with `releases --check`
- **And** then `<p> scripts/release_check.py --changelog`, which fails when a spec whose `spec.md` was added since the previous release tag (the `scripts/fetch_release_tag.py` rule) and whose state is past `implementing` (`reviewing`, `verifying` or `done`) is not named by its ID in `CHANGELOG.md`'s `[Unreleased]` section or the section of the current `__version__`; its log names the missing IDs
- **And** it exits 0 only when every part exits 0
- **And** a test proves the order and the arguments with `make -n release-check` or stubbed parts, without running the full suite

### RELEASE-CHECK-AC02: A failed part never hides another result

- **Given** a run where one part fails (for example `make mass` exits 1) or a part cannot start (a missing tool)
- **When** `make release-check` runs
- **Then** every other part still runs, and the exit code is non-zero
- **And** each part's output goes to its own file in a new `mktemp -d` folder; a passing part prints nothing beyond its summary line
- **And** the output ends with the failed parts' logs in full, then a summary of one line per part (`ok` or `FAILED`) in the order check, mass, tool-check, skills-stale, releases-stale, changelog, release-eval
- **And** when AC03 applies, the dirty-tree line comes last, after that summary
- **And** the log folder is deleted before exit, pass or fail, so a re-run starts from scratch
- **And** a run stopped by Ctrl-C stops the running part, deletes its log folder, prints no `ok`/`FAILED` summary and exits non-zero (130)

### RELEASE-CHECK-AC03: A dirty tree is named

- **Given** uncommitted or untracked files in the working tree
- **When** `make release-check` runs
- **Then** it runs `git status --porcelain` once, before the first part, and names those paths in a warning, because the result does not prove the commit that will be pushed
- **And** files written by the parts themselves are not reported
- **And** it still runs every part, and the warning is the last line, after AC02's summary; a dirty tree only warns and never changes the exit code
- **And** with a clean tree no warning is printed
- **And** when `git` is missing or the folder is not a git work tree, it prints `dirty-tree check skipped: <reason>` in the same place and still runs every part

### RELEASE-CHECK-AC04: The release rules name the check

- **Given** the release bullets of `CONTRIBUTING.md` ("Commits, versions and pull requests")
- **When** a maintainer reads how to cut a release
- **Then** they say to run `make release-check` after `make release VERSION=X.Y.Z` and before pushing the release pull request
- **And** they say to commit every fix, then re-run `make release-check` on a clean tree before pushing
- **And** they say to record the result of that last clean run (pass, or what failed and was fixed) in `docs/PROGRESS.md`

## Constraints and non-goals

- No change to `make check`, `make mass` or the CI and release workflows; the release workflow keeps its own `check` and `mass` jobs (RELEASE-GUARD-AC02).
- `make tool-check` is included (owner decision 2026-12-22): CI's `mass` job runs it, so the release pull request's CI runs it too.
- `make release` (`scripts/release.py`) does not print `Next: make release-check` (owner decision 2026-12-22): the CONTRIBUTING.md rule is enough, and MAKE-RELEASE output stays unchanged.
- A dirty tree only warns, never fails (owner decision 2026-12-22): AC04's final clean re-run before the push is what makes the recorded result match the pushed commit.
- Not covered: the Python 3.15 typecheck and coverage job, the macOS and Windows test jobs (`os-tests`), and the release workflow's preflight `dist.py check-main` and tag-version checks. The preflight checks need the tag and run after merge. A green run means only that the Linux jobs on the local Python should pass.
- `make bench` is left out: its slow medians only warn (QA-MASS-AC05). The `review-smoke` job is left out: it is off by default and runs the Action on a runner.
- The parts run one after another, not in parallel: `make check` already uses every core, and `make mass` and `make tool-check` both make temp projects and eval output. This stays true after PARALLEL-CHECK.
- Two `make release-check` runs in one folder at the same time are not supported: both would run `make check` and the eval runs on the same tree.
- No per-part timeout: a hanging part blocks the run, as it would when run alone. The maintainer stops it with Ctrl-C (AC02).
- Windows: `make` is not on the Windows runners, so `make release-check` is a maintainer command on Linux or macOS only. Under make on Windows (Git Bash or MSYS) the target is not tested or supported.
- On a CRLF checkout the stale checks may report drift; this is out of scope, because the release is cut from a Linux or macOS checkout.
- Recording the result in `docs/PROGRESS.md` is a process rule; only the docs text (AC04) is tested.
- No new dependency; the summary is plain POSIX `sh` in the `Makefile` or a stdlib script under `scripts/`.

## Glossary

- **Part**: one of the seven commands `make release-check` runs.
- **Dirty tree**: a working tree with uncommitted or untracked files, as `git status --porcelain` lists them.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

- [x] Include `make tool-check` (CI's `mass` job runs it, the release workflow does not)?: yes, the release PR's CI runs it.
- [x] Should `make release` (`scripts/release.py`) end with `Next: make release-check`?: no, the CONTRIBUTING.md rule is enough.
- [x] Should a dirty tree only warn or fail the run?: warn only; AC04 requires a final clean re-run before pushing.

## History

- 2026-12-22: Created (v0.32 plan item E1).
- 2026-12-22: Revised after spec review: output order, Ctrl-C, log folder, dirty-tree timing, CI jobs not covered, owner answers.
- 2026-12-23: Amended by RELEASE-EVAL-AC05: RELEASE-CHECK-AC01, RELEASE-CHECK-AC02: a sixth part `release-eval` reads the release's eval table and runs last, after `releases-stale`. AC text unchanged.
- 2026-12-23: RELEASE-CHECK-AC01, RELEASE-CHECK-AC02 amended: AC01, AC02: audit 2026-12-23 (owner decision): a changelog part fails when a spec added since the previous tag and past implementing is not named in CHANGELOG [Unreleased] (or the current version's section); the summary lists it before release-eval.
- 2026-12-24: Done (full lane); change note changes/2026-12-24-release-check.md.
