# Design: Release only from main, after the full checks (RELEASE-GUARD)

## Host plan

None.

## Approach

- `scripts/dist.py`: add `check-main` to the `action` choices (dist.py:694) and a `--tag` option. A new `check_main_main(path, tag)` works like `notes_main` (dist.py:792). It finds the repo with `repo_root`, then resolves `refs/remotes/origin/main^{commit}` and `refs/tags/<tag>^{commit}` with `text()` (dist.py:186). The `refs/tags/` prefix means a branch of the same name or a tag starting with `-` cannot pass. It then runs `git merge-base --is-ancestor <tag> <main>` through `git()` (dist.py:148).
- Fail closed: an empty tag, a missing ref, a tag that is not a commit, a commit not on main or any `DistError` prints `dist.py check-main: tag <tag> is not on main (...)` to stderr and returns 1. A git-missing setup error keeps exit 2. Success prints one line and returns 0. An annotated tag is resolved by `^{commit}`.
- `release.yml`: a new step `Tag is on main` (`PYTHONPATH: plugin/cli/src`, `python scripts/dist.py check-main --tag "$TAG"`) goes right after setup-python, before setup-node and the version check. A new step `make mass` (`make mass PY=python`, the same command as ci.yml:96) goes right after `make check`. `fetch-depth: 0` stays.
- `CONTRIBUTING.md`: one bullet in "How changes are made" next to the `v*` tag bullet.
- Rejected: an inline shell `git merge-base` in the workflow (not unit-testable; the spec puts the logic in dist.py). Calling the GitHub API to check the branch (network and token, more surface). A separate script file (dist.py already holds the release helpers).
- Risk: the existing test at test_dist.py:669 asserts the exact step list, so it must list the two new steps.

## Files to change

| File | Change | ACs |
|---|---|---|
| scripts/dist.py | `check-main` action, `--tag`, `check_main_main` | RELEASE-GUARD-AC01 |
| .github/workflows/release.yml | `Tag is on main` step after setup-python; `make mass` step after `make check` | RELEASE-GUARD-AC02 |
| CONTRIBUTING.md | release bullet: tag the merge commit on main, the workflow refuses other tags, owner may add a `v*` tag rule and `dist` branch protection | RELEASE-GUARD-AC03 |
| plugin/cli/tests/test_dist.py | new `ReleaseGuardTest`; update the step list in the existing release workflow test | RELEASE-GUARD-AC01, RELEASE-GUARD-AC02, RELEASE-GUARD-AC03 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib (argparse, subprocess) | >=3.11 | stack.md |
| git `rev-parse --verify --quiet <ref>^{commit}` | system git | code in scripts/dist.py (lines 229, 423) |
| git `merge-base --is-ancestor` | system git | not in the code yet; long-standing git plumbing, exit 0 = ancestor; covered by the AC01 tests |
| GitHub Actions step order (release.yml) | checkout v7.0.1, setup-python v7.1.0 (pinned SHAs) | code in .github/workflows/release.yml |

## New dependencies

None.

## Tasks

### Phase 1: release script check (AC01)

- [x] 1.1 Write failing tests for RELEASE-GUARD-AC01 in `ReleaseGuardTest` (test_dist.py). Each test builds a temp repo (`git init`, `commit_all`), sets `refs/remotes/origin/main` with `git update-ref`, so there is no remote and it works on Windows and macOS. Cases: a tag on the main tip gives 0; a lightweight tag and an annotated tag on an older main commit give 0; a tag on a side commit not on main gives 1 and the output names the tag and `main`; a missing origin/main, a missing tag, an empty `--tag` and a tag pointing to a tree each give 1. Run through `run_dist_args("check-main", "--tag", t, "--repo", repo)` (covers: RELEASE-GUARD-AC01; reuse: run_dist_args (plugin/cli/tests/test_dist.py:400), DistTestCase.tmp (plugin/cli/tests/test_dist.py:128), commit_all (plugin/cli/tests/git_support.py:142))
- [ ] 1.2 Add the `check-main` action, `--tag` and `check_main_main` to scripts/dist.py (covers: RELEASE-GUARD-AC01; reuse: git/text (scripts/dist.py:148, scripts/dist.py:186), repo_root (scripts/dist.py:199), notes_main pattern (scripts/dist.py:792), argparse in main (scripts/dist.py:681))

### Phase 2: workflow (AC02)

- [x] 2.1 Write failing tests for RELEASE-GUARD-AC02. Using `yaml_shape`, assert that `Tag is on main` is the first named step and comes before `Tag matches the version`, that `make mass` comes right after `make check` and before `make dist`, `Push the dist branch` and `Create the GitHub Release`, and that the text has `scripts/dist.py check-main --tag "$TAG"` and `make mass PY=python`. Update the exact step list in test_INSTALL_ANY_TOOL_AC04_release_workflow_parses_and_names_its_steps to the new order (covers: RELEASE-GUARD-AC02; reuse: yaml_shape (plugin/cli/tests/test_dist.py:593), ReleaseWorkflowTest (plugin/cli/tests/test_dist.py:666))
- [x] 2.2 Add the two steps to .github/workflows/release.yml. The tag reaches the script through the existing `TAG` env, never `${{ }}` in `run:` (covers: RELEASE-GUARD-AC02; reuse: notes step env PYTHONPATH (.github/workflows/release.yml:47), ci.yml mass command (.github/workflows/ci.yml:96))

### Phase 3: release rules (AC03)

- [x] 3.1 Write a failing test for RELEASE-GUARD-AC03. It reads CONTRIBUTING.md "How changes are made" and asserts that it mentions tagging the merge commit on `main`, that the release workflow refuses a tag not on `main`, a `v*` tag rule and `dist` branch protection (covers: RELEASE-GUARD-AC03; reuse: REPO-relative read as in test_INSTALL_ANY_TOOL_AC04_repo_changelog_has_an_unreleased_or_version_section (plugin/cli/tests/test_dist.py:659))
- [x] 3.2 Add the release bullet to CONTRIBUTING.md next to the `v*` tag bullet (covers: RELEASE-GUARD-AC03; reuse: existing release bullets (CONTRIBUTING.md:116))
