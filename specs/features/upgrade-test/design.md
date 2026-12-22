# Design: CI proves an upgrade from the previous release keeps skills, specs and state (UPGRADE-TEST)

## Host plan

None.

## Approach

One new test module, `plugin/cli/tests/test_upgrade_release.py`, runs in the
CLI suite, so both the Linux `check` job and the `os-tests` job (macOS,
Windows) run it. It finds the previous release (the newest `v*` tag merged
into `HEAD`, not on `HEAD`, without a `-` suffix), extracts that tag's CLI
with `git archive <tag> specone plugin/cli/src` into a temp folder, and runs
it as `python -m specone` (`PYTHONPATH` = the archive's `plugin/cli/src`) in
a temp git project: `init --tools claude,codex`, `new DEMO`, then fills the
template lines of DEMO's spec (so `validate` can report 0 errors) and moves
DEMO to `spec_review`. After a commit it runs `HEAD`'s CLI the same way and
checks AC01 to AC03. Each test has its own temp archive, project and `HOME`
(`USERPROFILE` on Windows). Fail-closed rules (AC04) live in two small
helpers: `previous_release()` (no tag: fail in CI, skip outside it; no git:
same) and `old_step()` (a failed setup step fails with tag, step and stderr).
`ci.yml` gets `fetch-depth: 0` on the `check` and `os-tests` checkouts.

Rejected: reusing `scripts/dist.py` `release_tags` (it raises its own git
errors, not the fail-closed messages AC04 names); a separate CI job (the
owner chose the CLI suite, under 30 s per OS).

Risk: when the previous release and `HEAD` ship identical skills every item
is `unchanged`; the test then says so in its message (spec constraint).

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/tests/test_upgrade_release.py` | new: upgrade tests and their fail-closed helpers | UPGRADE-TEST-AC01, UPGRADE-TEST-AC02, UPGRADE-TEST-AC03, UPGRADE-TEST-AC04 |
| `.github/workflows/ci.yml` | `fetch-depth: 0` on the `check` and `os-tests` checkouts | UPGRADE-TEST-AC04 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `git archive`, `git tag --merged --sort=v:refname` | git 2.x | already used by `scripts/dist.py` `release_tags` |
| `actions/checkout` `fetch-depth: 0` | v7.0.1 | already used by the `changes` job in `ci.yml` |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for UPGRADE-TEST-AC01, UPGRADE-TEST-AC02, UPGRADE-TEST-AC03 and UPGRADE-TEST-AC04 (covers: UPGRADE-TEST-AC01, UPGRADE-TEST-AC02, UPGRADE-TEST-AC03, UPGRADE-TEST-AC04)
- [x] 1.2 Set `fetch-depth: 0` on the `check` and `os-tests` checkouts (covers: UPGRADE-TEST-AC04; reuse: the `changes` job checkout (.github/workflows/ci.yml:57))
- [ ] 2.1 Amended AC01 (owner decision 2026-12-23): the `git status --porcelain` check also allows `.specone/.gitignore`, which INIT-CONFLICT-HELP-AC02 changes (adds `backup/`) (covers: UPGRADE-TEST-AC01; reuse: the allowed-paths pattern (plugin/cli/tests/test_upgrade_release.py:293)). A test-only change.
