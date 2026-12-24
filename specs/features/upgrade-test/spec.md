---
id: UPGRADE-TEST
title: CI proves an upgrade from the previous release keeps skills, specs and state
status: active
owner: akmamun
app: cli
code: []
tests: []
depends_on: [SKILL-UPGRADE, INSTALL-ANY-TOOL, CLI-INIT, CLI-STATE]
last_reviewed: 2026-12-24
---

# CI proves an upgrade from the previous release keeps skills, specs and state

## Purpose

Pilot projects hit `conflict` when they upgraded: `specone init` from the new release did not recognize their untouched skill copies of the old one. No test set up a project with an earlier release and then upgraded it. Now a test builds a project with the previous release's own CLI and upgrades it with the CLI at `HEAD`, on Linux, macOS and Windows.

## Users and scenarios

- A team set specone up with the last release and runs `specone init` from the new one: every untouched skill copy is updated, and their specs and `state.json` files still read.

## Requirements

- When the upgrade test runs, the system shall set up a project with the previous release tag's CLI and then run `specone init`, `next` and `validate` from `HEAD` in it.
- When an untouched skill copy of the previous release is found, the system shall `update` it, never report `conflict`.
- When the previous release tag cannot be found, the system shall fail the test in CI, never pass it silently.

## Acceptance criteria

### UPGRADE-TEST-AC01: The previous release's project upgrades with update, never conflict

- **Given** the previous release tag, and its own CLI extracted with `git archive <tag> specone plugin/cli/src` into a temp folder outside the project
- **And** a temp git project where that old CLI ran `init --tools claude,codex` and `new DEMO --title "Demo"`, and moved DEMO to a non-default state with `state set`, which adds a history entry
- **And** the result was committed, so the tree is clean
- **When** `specone init --tools claude,codex --json` from `HEAD` runs in it
- **Then** it exits 0, no skill item's method is `conflict`, and there is no `skills_conflict` warning
- **And** every copy that differs from `HEAD`'s skill is `update`d, and a skill new in `HEAD` is `copy`d
- **And** every `specone-*` folder of a skill `HEAD` still ships equals `HEAD`'s skill
- **And** every key that was in `.specone/config.toml` keeps its value; new lines that `HEAD`'s init adds are allowed
- **And** `specs/features/demo/` (spec.md and state.json) is byte-identical to before
- **And** `git status --porcelain` lists changes only under the tools' skill folders, in `.specone/config.toml`, in `.specone/.gitignore` (INIT-CONFLICT-HELP-AC02 adds `backup/`) in `.claude/settings.json` (SECRET-LIST-AC08 appends the new deny rules) and in `.gitattributes` (STATE-MERGE-AC04 adds the `state.json` merge line)
- **And** a second `init` run right after reports only `unchanged` items (re-run is safe)

### UPGRADE-TEST-AC02: Old specs and state.json still read

- **Given** the upgraded project of AC01
- **When** `specone next --json`, `specone state get DEMO --json` and `specone validate DEMO --json` from `HEAD` run
- **Then** all three exit 0, and `validate` reports 0 errors
- **And** `next` and `state get` show DEMO's state and history entry exactly as the old CLI wrote them
- **And** no command rewrites `state.json`

### UPGRADE-TEST-AC03: An edited copy stays a conflict and stays untouched

- **Given** the project of AC01 where one file of one skill copy was edited after the old `init` (written with CRLF line ends on every OS, as a Windows editor might)
- **When** `specone init --tools claude,codex --json` from `HEAD` runs
- **Then** only that folder is `conflict` and named in `skills_conflict` (SKILL-UPGRADE-AC02)
- **And** no file in it changes, and every other copy is still `update`d

### UPGRADE-TEST-AC04: It runs on every OS and fails closed without the tag

- **Given** `.github/workflows/ci.yml`
- **When** the `check` job (Linux) runs the CLI test suite on a code pull request and in the merge queue, and the `os-tests` job (macOS, Windows) runs it in the merge queue (on a pull request its steps are skipped, CI-SPEED)
- **Then** the upgrade tests run in both (they live in `plugin/cli/tests/`), and both jobs fetch the previous release tag with `python scripts/fetch_release_tag.py` (CI-FETCH-TAGS-AC01) whenever they run the suite
- **And** when no previous release tag is found, the tests fail with `no previous v* release tag (run python scripts/fetch_release_tag.py)`
- **And** when `git` is missing, they fail with `git not found`
- **And** when `CI` is unset (a local clone without tags), they are skipped with the same message
- **And** when any setup step with the previous release fails (`git archive`, old `init`, old `new`, old `state set`), the test fails and names the tag, the step and its stderr; it never skips

## Constraints and non-goals

- Only the previous release is tested, not every older one; older copies are covered by `skill-releases.json` and the SKILL-UPGRADE tests.
- The `check` and `os-tests` checkouts fetch one commit, and `scripts/fetch_release_tag.py` fetches only the previous release tag at depth 1; the tests pick it by version among the local tags, without history (CI-FETCH-TAGS).
- The one-tag fetch keeps CI-FAST-AC01 and CI-HYGIENE-AC02 as written (same steps, matrix and conditions); the Linux `check` job always runs the tests (CI-SPEED); `os-tests` runs them in the merge queue.
- The tests run on every code pull request as part of the CLI suite (owner decision 2026-12-22), with a budget under 30 s per OS, so no workflow filter is needed.
- Config keys keep their values, but `config.toml` need not be byte-identical (owner decision 2026-12-22): a new release may legitimately add config lines on init.
- Only a committed, clean project is tested (owner decision 2026-12-22), matching how teams work. A dirty tree is not tested separately: init does not read git status for skills.
- The previous CLI runs with `SPECONE_NO_UPDATE_CHECK=1` and no network; no install, no submodule clone.
- The `git archive` output sits in a temp folder outside the temp project, so the old init copies skills (method `copy`), never links them.
- Skill links (`git submodule` installs, INSTALL-ANY-TOOL-AC05) are not tested here: a link follows the submodule and is never `update`d.
- The old CLI runs with the same Python as the test. A previous release that does not run on a supported Python is a failure, not a skip.
- A skill folder of the previous release that `HEAD` no longer ships is removed by init when untouched (method `remove`, SKILL-CLEANUP) and left as it is when edited; the test lists it in its message.
- When the previous release and `HEAD` ship identical skills, AC01 is met with `unchanged` items and the test says so in its message.
- The old CLI's templates come from `git archive`, which applies the tag's `.gitattributes` (`eol=lf`), so the copies have LF bytes on Windows too.
- An untouched copy that a user's git checked out with CRLF (core.autocrlf without that attribute) matches no release and stays a `conflict`, by SKILL-UPGRADE's exact-byte rule; this is not tested here.
- Each test uses its own temp folders for the archive and the project, and sets `HOME` (and `USERPROFILE` on Windows) to a temp folder. Tests share only read-only `git archive` reads of the repository, so they are safe to run in parallel.
- No new dependency.

## Glossary

- **Previous release**: the newest `vX.Y.Z` tag whose version is not above `HEAD`'s `__version__`, other than a tag on `HEAD` itself (CI-FETCH-TAGS). The project creates no pre-release tags; if one appears, the test skips tags with a `-` suffix.
- **HEAD**: the commit under test.
- **Skill copy**: a `specone-*` skill folder that `init` copied into a tool's skill folder (SKILL-UPGRADE).
- **Untouched copy**: a skill copy whose bytes equal a released version of that skill (SKILL-UPGRADE).
- **Fail closed**: a missing input fails the test rather than skipping it.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

- [x] Run the upgrade tests on every code pull request, or only when `init`, the skills or the release change?: every code pull request, with a budget under 30 s per OS.
- [x] Should `config.toml` stay byte-identical?: no, existing keys keep their values; new lines added by init are allowed.
- [x] Start from a committed clean project, a dirty one, or both?: a committed clean project only.

## History

- 2026-12-22: Created (v0.32 plan item E3).
- 2026-12-22: Revised after spec review: `fetch-depth: 0`, non-default state, setup failures, Windows line ends, isolation, owner answers.
- 2026-12-22: Changed by SKILL-CLEANUP (owner decision 2026-12-22): the Constraint "init never deletes" now reads that an untouched skill a release no longer ships is removed (method `remove`). AC text unchanged. No AC changed.
- 2026-12-23: Amended (owner decision 2026-12-23): AC01 also allows `.specone/.gitignore`, which INIT-CONFLICT-HELP-AC02 changes on every init.
- 2026-12-23: UPGRADE-TEST-AC01 amended: owner decision 2026-12-23: timing and upgrade checks must not fail on a busy machine or on the new .specone/.gitignore line
- 2026-12-23: CI-FETCH-TAGS (draft) replaces `fetch-depth: 0` with a one-tag fetch and picks the previous release by version, not by `--merged HEAD`; AC04, its `fetch-depth` Constraint and the Glossary change only through `specone amend` and the owner's approval once CI-FETCH-TAGS is approved.
- 2026-12-23: UPGRADE-TEST-AC04 amended: CI-FETCH-TAGS: AC04 now names the one-tag fetch (scripts/fetch_release_tag.py) instead of fetch-depth: 0, and the new no-tag message
- 2026-12-23: Amended (owner decision 2026-12-23): AC01 also allows `.claude/settings.json`, where SECRET-LIST-AC08 appends the new deny rules on upgrade.
- 2026-12-23: UPGRADE-TEST-AC01 amended: AC01: the porcelain list also allows .claude/settings.json, where SECRET-LIST-AC08 appends the new deny rules (owner decision 2026-12-23)
- 2026-12-23: AC01: `.gitattributes` may change too, since STATE-MERGE-AC04 adds the `state.json` merge line on init.
- 2026-12-23: UPGRADE-TEST-AC01 amended: AC text aligned with the code after the v0.32 integration (merge fixes, 2026-12-23)
- 2026-12-23: Constraint on the one-tag fetch updated (v0.32 final audit): there is no docs-only path since CI-SPEED. AC text unchanged.
- 2026-12-23: UPGRADE-TEST-AC04 amended: v0.32 final audit: CI-SPEED skips the os-tests steps on a pull request, so macOS and Windows run the upgrade tests in the merge queue; a test checks the `if:` condition.
- 2026-12-23: UPGRADE-TEST-AC04 amended: v0.32 final audit (2026-12-23): AC text follows the audit fixes and owner decisions; owner re-approval
- 2026-12-24: Done (full lane); change note changes/2026-12-24-upgrade-test.md.
