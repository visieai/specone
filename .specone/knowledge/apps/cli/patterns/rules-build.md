# Patterns: project rules, build (cli)

## How we write code that runs on Windows and macOS

- Use: `plugin/cli/src/specone/workflow.py:1546`
- Paths: `plugin/cli/src/specone/workflow.py`, `plugin/cli/src/specone/init.py`, `plugin/cli/src/specone/state.py`, `scripts/strict_tests.py`
- Rule: Cross-platform rules (Windows and macOS run in CI): write text files with `newline="\n"`; never wait on pipes with `selectors` (Windows supports sockets only), read each pipe in its own thread; never use `os.execv` to hand over to another program on Windows (it exits 0 at once), run it as a child and pass its exit code on; kill a test command's whole process tree on Windows (`taskkill /T`). <!-- source: specs/features/cli-windows/design.md, updated: 2026-12-07 -->

## How the approval covers a spec's test fields

- Use: `plugin/cli/src/specone/tools.py:279`
- Paths: `plugin/cli/src/specone/tools.py`, `plugin/cli/src/specone/approve.py`, `plugin/cli/src/specone/secrets.py`
- Rule: Proof inputs (PROOF-INPUTS): the approval also covers a spec's `test`/`tests` front matter (`test_hash`, `test_field_hashes`); `.specone/config.toml` counts as a feature file through `tools.not_proof_file` (dirty check, runs at HEAD, review scope) but not for the quick-lane count or `map --fill`. Check every state-file commit with `secrets.COMMIT_RE` before git sees it. <!-- source: specs/features/proof-inputs/design.md, updated: 2026-12-07 -->

## How a frontend app without a test runner is handled

- Use: `plugin/cli/src/specone/templates/skills/specone-init/SKILL.md:106`
- Paths: `plugin/cli/src/specone/stack/detect.py`, `plugin/cli/src/specone/templates/skills/specone-init/SKILL.md`
- Rule: Frontend apps (FRONTEND-READY): `stack detect` warns `ui_test_runner_missing` for a `frontend-web` app with no runner; init and spec ask once and install nothing without a yes; Vitest/Jest load errors are collection errors.

## How a release is guarded (RELEASE-GUARD)

- Use: `scripts/dist.py:825`
- Paths: `scripts/dist.py`, `.github/workflows/release.yml`
- Rule: Releases (RELEASE-GUARD): the release workflow's first check is `python scripts/dist.py check-main --tag "$TAG"`; it passes only when `refs/remotes/origin/main` contains `refs/tags/<tag>^{commit}` and fails closed otherwise; `make mass` runs after `make check`, before `dist` and the Release. Tag the merge commit on `main`. <!-- source: scripts/dist.py:825, updated: 2026-12-08 -->

## How every since-the-branch-began measure finds its start

- Use: `plugin/cli/src/specone/branch.py:58`
- Paths: `plugin/cli/src/specone/branch.py`, `plugin/cli/src/specone/findings.py`
- Rule: Branch start (BRANCH-BASE): every "since the branch began" measure (quick-lane count, review scope, `--full`, task commits, `map --fill`) asks `branch.branch_start(project, spec_id, tip)`: a valid recorded `branch_base` (written only by `specone branch` create/reset), else the merge base with main/master. Git text output goes through `secrets.git_text`. <!-- source: plugin/cli/src/specone/branch.py:58, updated: 2026-12-09 -->

## How a lane switch keeps the proof round

- Use: `plugin/cli/src/specone/workflow.py:865`
- Paths: `plugin/cli/src/specone/workflow.py`
- Rule: Lane switch and proof (LANE-KEEPS-PROOF): `implementing_start` keeps the round that began before a lane switch, recognised only as a move from implementing or verifying to approved with `LANE_SWITCH_NOTE` (only `specone lane` makes it; `state set` refuses moves to approved with `use_approve`). <!-- source: plugin/cli/src/specone/workflow.py:830, updated: 2026-12-09 -->

## How tests stay free of leaks and unknown ACs

- Use: `scripts/strict_tests.py:46`
- Paths: `scripts/strict_tests.py`, `plugin/cli/tests/test_audit.py`
- Rule: Test hygiene (TEST-HYGIENE): both suites run through `scripts/strict_tests.py` with `-X dev -W error::ResourceWarning` (gc after each test), so close every file, pipe and `HTTPError`/response you open, fakes included; build made-up AC IDs from parts (`"DEMO" + "-AC" + "01"`, as `SAMPLE_AC` in `plugin/cli/tests/test_audit.py:45`) so `validate` reports no `unknown_ac`. <!-- source: scripts/strict_tests.py:46, updated: 2026-12-09 -->

## How the skill release list is built

- Use: `Makefile:48`
- Paths: `Makefile`, `scripts/dist.py`, `plugin/cli/src/specone/templates/skill-releases.json`
- Rule: Skill releases (SKILL-UPGRADE): `plugin/cli/src/specone/templates/skill-releases.json` is generated, never hand-edited. `make skill-releases` (`scripts/dist.py releases`) builds it from the skills at every earlier `v*` tag; run it before the release commit and commit the file with it. `make dist` first runs `releases --check` and refuses a stale or missing list. <!-- source: Makefile:48, updated: 2026-12-09 -->
