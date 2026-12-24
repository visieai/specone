---
id: DIST-SMOKE
title: The release tries the built package before it publishes it
status: active
owner: akmamun
app: cli
code: []
tests: []
depends_on: [RELEASE-GUARD, SLIM-TAG, INSTALL-ANY-TOOL]
last_reviewed: 2026-12-24
---

# The release tries the built package before it publishes it

## Purpose

`.github/workflows/release.yml` runs `make dist` and then pushes the `dist` branch and creates the GitHub Release. Nobody runs the built package first. `make check` and `make mass` test the source tree, not the `dist` commit. So a file left out of the slim tree (for example a template under `plugin/cli/src/specone/templates/`) ships broken. A smoke step now runs the built CLI, taken from the local `dist` branch tip, in an empty project before anything is pushed.

## Users and scenarios

- The maintainer pushes a `v*` tag: the publish job runs `make dist`, runs the smoke step on the `dist` branch tip, and only then pushes `dist` and creates the release.
- The built tree misses a file: the smoke step fails, nothing is pushed and no release is created; the log names the failed command.
- Before tagging, the maintainer may run `make dist` and then `python scripts/dist_smoke.py --version X.Y.Z` by hand to try the same smoke.

## Requirements

- When `make dist` has built the `dist` branch, the system shall run the CLI of the `dist` branch tip in a new empty project before the dist push.
- When any smoke command fails, the system shall stop the publish job before `scripts/slim_tag.sh` and `gh release create` run.
- When the maintainer runs the smoke script by hand, the system shall run the same smoke locally, without changing `make dist`.

## Acceptance criteria

### DIST-SMOKE-AC01: The smoke script runs the built CLI in an empty project

- **Given** a repository whose local `dist` branch was built by `make dist`, and a version `X.Y.Z`
- **When** `python scripts/dist_smoke.py --version X.Y.Z` runs (`--repo <path>` names another repository; the default is the current folder)
- **Then** it makes its own `tempfile.mkdtemp` folder outside the repository and extracts the `dist` tip there with `git archive dist`, so the tested files and modes are the published ones
- **And** it makes a project folder beside that copy, runs `git init`, writes `main.py` and commits it with `-c user.name=specone-smoke -c user.email=smoke@invalid`, so no global git config is needed
- **And** it sets `HOME`, `XDG_CACHE_HOME` and `CLAUDE_CONFIG_DIR` to folders inside its temp folder, sets `GIT_CONFIG_GLOBAL=/dev/null` and `SPECONE_NO_UPDATE_CHECK=1`, and removes `PYTHONPATH`
- **And** from the project folder it runs the copy's launcher `specone`, and checks, in order:
- **And** (a) `--version` prints exactly `specone X.Y.Z`, and the copy's `plugin/cli/src/specone/__init__.py` holds `X.Y.Z`
- **And** (b) `init --tools claude,codex --json` exits 0 with `"ok": true` and no `skills_conflict` warning
- **And** (c) `next` exits 0, and (d) `validate --json` exits 0 with no errors
- **And** (e) the copy's `.claude-plugin/marketplace.json` and `plugin/.claude-plugin/plugin.json` parse as JSON, and `plugin.json`'s version is `X.Y.Z`
- **And** each command has a fixed 60-second limit
- **And** it removes its temp folder when it ends, passed or failed

### DIST-SMOKE-AC02: Any failure exits non-zero and names the step

- **Given** a broken `dist` tip: a missing file the CLI needs (for example a template), a missing or non-executable launcher, a wrong version, or a command that exits non-zero, prints invalid JSON or runs past its time limit
- **When** the smoke script runs
- **Then** it exits 1 with one line that names the failed command or file and its exit code or reason, followed by the last 200 lines of that command's stdout and stderr
- **And** a command past its limit is killed and reported as `timed out after <N>s`
- **And** it stops at the first failure
- **And** a missing `dist` ref, a folder that is not a git repository, `git` not found, a missing `--version`, or a version that is not `X.Y.Z` exits 2 with one line naming the problem, as `scripts/dist.py` does
- **And** a test builds each broken `dist` commit in a temp repository and checks this

### DIST-SMOKE-AC03: The release workflow stops before publishing

- **Given** `.github/workflows/release.yml`
- **When** its `publish` job is read
- **Then** a step named `Smoke-test the built package` runs `python scripts/dist_smoke.py --version "${TAG#v}"` after `make dist` and before `Push the dist branch` and `Create the GitHub Release`
- **And** that step has no `if:` and no `continue-on-error`, so a smoke failure pushes no `dist` branch, no `dist-$TAG` tag and creates no release
- **And** a re-run of the job on the same tag (for example after a runner fault) builds and smoke-tests again; a code fix needs a new commit on main and a new version tag, as RELEASE-GUARD says

## Constraints and non-goals

- The smoke tests the local `dist` branch tip, not `build/dist/` (owner decision 2026-12-22): the `dist` commit is what `scripts/slim_tag.sh` pushes, so file modes and an `unchanged` re-run of `make dist` are covered too.
- No Makefile target (owner decision 2026-12-22): CI's release job runs the script, and a maintainer may run it by hand. `make dist` is unchanged, so a local build never takes longer. The script has only `--repo` and `--version`; it always tests the `dist` branch.
- No command in the list reaches the network: the update check is off and `init`, `next` and `validate` work offline. This is a design rule, not a tested claim.
- The smoke step runs on the publish job's Ubuntu runner only; the `dist` tree is the same on every OS, and macOS and Windows behavior is covered by `os-tests` on the source tree.
- On Windows (`os.name == "nt"`) the script runs the launcher with `sys.executable` (the Python that runs the smoke, as `python3` may be missing there), so its tests pass in `os-tests`; the non-executable-launcher case is skipped there, with a reason, because Windows has no executable bit.
- Each run uses its own `tempfile.mkdtemp` folder, so runs at the same time do not clash; release.yml's `concurrency: release` group serializes publishes.
- A job or process killed from outside (job timeout, SIGKILL) may leave its temp folder: the CI runner is discarded, and a local leftover sits in the system temp folder, never in the repository.
- The smoke reads no git state of the source checkout besides the `dist` ref, so a dirty working tree does not change its result.
- No `claude plugin install`: the `claude` CLI is not on the runners (`make plugin-check` is not in CI either). The plugin side is checked through its manifest files and through `init --tools claude`.
- Only the launcher path is tried, as a submodule user runs it (`tools/specone/specone`); pip installs are out of scope.
- The step list asserted by the INSTALL-ANY-TOOL-AC04 workflow test gains the new step; RELEASE-GUARD-AC02's order (`make dist`, dist push, release) is kept.
- No new dependency; the script is standard library only, and the release workflow's permissions do not change.

## Glossary

- **Smoke test**: a short run of the built package's main commands that shows it starts and works, not a full test suite.
- **`dist` branch**: the slim, release-only branch that projects pull in as a submodule; `make dist` builds it locally from HEAD.
- **`build/dist/`**: the folder `make dist` writes with the files the `dist` branch holds; the smoke does not use it.
- **Launcher**: the root `specone` script that starts the bundled CLI.
- **Slim tree**: the files of the `dist` branch: no tests, docs or dev files.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

- [x] Should maintainers run the smoke locally too?: yes, by running `scripts/dist_smoke.py` by hand; no Makefile target (owner decision 2026-12-22).
- [x] Should the smoke test the `dist` branch commit or `build/dist/`?: the `dist` branch commit (`git archive`), because that is what ships.

## History

- 2026-12-22: Created (v0.32 plan item E2).
- 2026-12-22: Revised after spec review: smoke the `dist` tip, `make dist-smoke`, isolated HOME, time limit, exit codes, Windows, owner answers.
- 2026-12-22: Amended (owner decision 2026-12-22): no `make dist-smoke` target; CI runs `scripts/dist_smoke.py`, a maintainer may run it by hand; `--timeout` and `--ref` dropped (fixed 60 s limit, always the `dist` branch).
- 2026-12-22: DIST-SMOKE-AC01, DIST-SMOKE-AC03 amended: Owner decision 2026-12-22: no make dist-smoke target; --timeout and --ref dropped
- 2026-12-23: Constraint note: on Windows the launcher runs with `sys.executable`, as `python3` may be missing there (review nit F3). AC text unchanged.
- 2026-12-23: FINISH-TOUCHES-AC05: the two Windows launcher bullets merged into one that names `sys.executable` (review F3 fixed). AC text unchanged.
- 2026-12-24: Done (full lane); change note changes/2026-12-24-dist-smoke.md.
