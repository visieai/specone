# Change note: CI proves an upgrade from the previous release keeps skills, specs and state (UPGRADE-TEST)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/upgrade-test/spec.md`
- Commit range: 3eca7329..HEAD
- Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## What changed

CI now builds a project with the previous release's own CLI and upgrades it with the CLI at `HEAD`: every untouched skill copy is updated (or removed when the release no longer ships it), never a conflict; old specs and `state.json` still read; an edited copy stays a conflict and stays untouched. The previous release tag is fetched alone (`scripts/fetch_release_tag.py`) and the test fails closed without it. It runs on Linux in every CI run and on macOS and Windows in the merge queue.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| UPGRADE-TEST-AC01 | new | plugin/cli/tests/test_upgrade_release.py |
| UPGRADE-TEST-AC02 | new | plugin/cli/tests/test_upgrade_release.py |
| UPGRADE-TEST-AC03 | new | plugin/cli/tests/test_upgrade_release.py |
| UPGRADE-TEST-AC04 | new | plugin/cli/tests/test_fetch_release_tag.py, plugin/cli/tests/test_upgrade_release.py |

## Decisions made during the work

- v0.32 plan item E3. AC01 amended (owner 2026-12-23) to allow `.specone/.gitignore`, `.claude/settings.json` and `.gitattributes`, which other v0.32 specs change on upgrade.
- AC04 amended by CI-FETCH-TAGS (one-tag fetch instead of `fetch-depth: 0`) and in the v0.32 final audit (macOS and Windows run the upgrade tests in the merge queue; a test checks the `if:` condition, 9c40ca44); owner re-approval 2026-12-23.
- Review F1 (minor, a retired skill broke the method compare) fixed (e9e6d3c4). No waivers, no forced moves.

## Follow-ups

- None.
