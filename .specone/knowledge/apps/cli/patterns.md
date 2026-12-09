# Patterns (cli)

## How we read an app's check command

- Use: `plugin/cli/src/specone/context.py:348` (the canonical example)
- Helper: `app_check` in `plugin/cli/src/specone/workflow.py`
- Paths: `plugin/cli/src/specone/**/*.py`

<!-- source: plugin/cli/src/specone/workflow.py:420, updated: 2026-12-06 -->

## How we check that a path is inside a folder

- Use: `plugin/cli/src/specone/trace.py:582` (the canonical example)
- Helper: `_not_tests_prefixes` in `plugin/cli/src/specone/trace.py` (resolves the folders, then returns root-relative path segments)
- Paths: `plugin/cli/src/specone/**/*.py`

<!-- source: plugin/cli/src/specone/trace.py:538, updated: 2026-12-06 -->

## How we check for uncommitted feature files

- Use: `plugin/cli/src/specone/workflow.py:1588` (testrun records `dirty`; also `plugin/cli/src/specone/findings.py:822` for review lenses)
- Helper: `dirty_feature_files` in `plugin/cli/src/specone/workflow.py` (wraps `uncommitted_files` in `plugin/cli/src/specone/context.py`; returns `[DIRTY_UNKNOWN]` or `[DIRTY_OTHER_TREE]` instead of an empty list when the state cannot be read, so it is never read as clean; None only outside git)
- Paths: `plugin/cli/src/specone/**/*.py`

<!-- source: plugin/cli/src/specone/workflow.py:1282, updated: 2026-12-06 -->

## How we hash a skill folder to compare it with a release

- Use: `plugin/cli/src/specone/tools.py:613` (planning calls `_release_hashes(target, strict=True)` and checks the result against the shipped release maps)
- Helper: `_release_hashes` in `plugin/cli/src/specone/tools.py` (SHA-256 per file, relative POSIX paths; never follows links; None for a link, a non-regular file, an unreadable folder or, when strict, a cache file; `skip_unlistable=True` only for the unchanged check). Load the maps with `load_releases`, which returns `{}` on any bad input.
- Paths: `plugin/cli/src/specone/tools.py`

<!-- source: plugin/cli/src/specone/tools.py:485, updated: 2026-12-09 -->

## How we replace an installed folder safely

- Use: `plugin/cli/src/specone/tools.py:778` (`_update` for each item whose method is update)
- Helper: `_update` in `plugin/cli/src/specone/tools.py` (writes the new copy into a hidden `tempfile.mkdtemp` folder next to the target; re-checks the target against its hashes from planning and refuses if it changed; then `os.replace` swaps; on failure puts the old copy back and removes the hidden folder, or names that folder in the error)
- Paths: `plugin/cli/src/specone/**/*.py`

<!-- source: plugin/cli/src/specone/tools.py:703, updated: 2026-12-09 -->
- Cross-platform rules (Windows and macOS run in CI): write text files with `newline="\n"`; never wait on pipes with `selectors` (Windows supports sockets only), read each pipe in its own thread; never use `os.execv` to hand over to another program on Windows (it exits 0 at once), run it as a child and pass its exit code on; kill a test command's whole process tree on Windows (`taskkill /T`). <!-- source: specs/features/cli-windows/design.md, updated: 2026-12-07 -->
- Proof inputs (PROOF-INPUTS): the approval also covers a spec's `test`/`tests` front matter (`test_hash`, `test_field_hashes`); `.specone/config.toml` counts as a feature file through `tools.not_proof_file` (dirty check, runs at HEAD, review scope) but not for the quick-lane count or `map --fill`. Check every state-file commit with `secrets.COMMIT_RE` before git sees it. <!-- source: specs/features/proof-inputs/design.md, updated: 2026-12-07 -->
- Finding closure (FINDINGS-CLOSE): an unreported finding closes only when its `baseline` changed (file content hash, or for an AC-only finding a hash of HEAD and the uncommitted feature files, leaving out the spec's own `review.sarif`); a path outside the project or an unreadable git state keeps it open (`baseline unknown`); each closure records `fixed_by`. <!-- source: specs/features/findings-close/design.md, updated: 2026-12-07 -->
- No-behavior fixes (NO-BEHAVIOR-CHANGE): leave `implementing` with `state set <ID> <next> --no-behavior-change --note`, never `--force`; it waives only `red_green_missing` and needs a committed, passing green run of the configured test (`green_missing`); `workflow.implementing_start` finds where the current implementing round began. <!-- source: specs/features/no-behavior-change/design.md, updated: 2026-12-07 -->
- Human-only commands (HUMAN-ONLY): `specone guard` refuses agent Bash runs of `approve`, `findings waive|accept` and `--force`, and agent writes to a spec's `state.json`/`review.sarif`; parsing is quote- and heredoc-aware, one pass, capped at 64 KB. Skills show the owner `! <cli> ...` and re-check with `state get` / `findings list`. The CLI rejects shortened options (`allow_abbrev=False`) so flags are seen by full name.
- Verify's spec sync diff comes from `specone findings scope <ID> --full` (FULL-DIFF): merge base on the spec's branch (last review ignored), else the first matched red run; secret files, the spec's own folder and `.specone/` (but `config.toml`, masked) left out. Agents never build review diffs with `git diff`.
- The task-review guard (TASK-REVIEW-SINCE) counts only code tasks with a task commit whose own committer date (`%ct`) is at or after the build start (last entry into `implementing`, not from `blocked`); an unreadable or future start counts every task commit (fails closed). Ticked tasks without a task commit never count.
- The secret check in `specone guard` (SECRET-GUARD-AC03) splits a Bash command over 64,000 characters without shlex: quotes removed, each distinct word checked once with backslashes dropped and as `/`; shlex is quadratic on one very long word.
- Review hardening (HARDENING): renames and copies touching a secret file (by git copy detection or by stored blob IDs, never reading the secret) keep both paths out of review diffs; the end review stores `ac_sha256` (every line of the Acceptance criteria section plus the test fields), so the done step's own spec edits keep it current; runs list git-ignored test-loader files.
- Frontend apps (FRONTEND-READY): `stack detect` warns `ui_test_runner_missing` for a `frontend-web` app with no runner; init and spec ask once and install nothing without a yes; Vitest/Jest load errors are collection errors.
- Releases (RELEASE-GUARD): the release workflow's first check is `python scripts/dist.py check-main --tag "$TAG"`; it passes only when `refs/remotes/origin/main` contains `refs/tags/<tag>^{commit}` and fails closed otherwise; `make mass` runs after `make check`, before `dist` and the Release. Tag the merge commit on `main`. <!-- source: scripts/dist.py:825, updated: 2026-12-08 -->
- Review base (REVIEW-BASE): `findings scope` starts at `--base`, else the last review, but at the spec branch's merge base with `main` when the last review is strictly older than it (a reopened spec); else the merge base, else the first matched red run. Helpers `_branch_merge_base` and `_strictly_older` fail safe to the last review on any git error. <!-- source: plugin/cli/src/specone/findings.py:1474, updated: 2026-12-08 -->
- Fill and approval (FILL-KEEPS-APPROVAL): `map --fill` never writes `tests` of an approved spec (the approval covers the test fields); such test files go to `fill.tests_left_out`, which the done step shows. <!-- source: plugin/cli/src/specone/map.py:308, updated: 2026-12-08 -->
- Branch start (BRANCH-BASE): every "since the branch began" measure (quick-lane count, review scope, `--full`, task commits, `map --fill`) asks `branch.branch_start(project, spec_id, tip)`: a valid recorded `branch_base` (written only by `specone branch` create/reset), else the merge base with main/master. Git text output goes through `secrets.git_text`. <!-- source: plugin/cli/src/specone/branch.py:58, updated: 2026-12-09 -->
- Lane switch and proof (LANE-KEEPS-PROOF): `implementing_start` keeps the round that began before a lane switch, recognised only as a move from implementing or verifying to approved with `LANE_SWITCH_NOTE` (only `specone lane` makes it; `state set` refuses moves to approved with `use_approve`). <!-- source: plugin/cli/src/specone/workflow.py:830, updated: 2026-12-09 -->
- Spec review guard (SPEC-REVIEW-GUARD): a move into `spec_review` runs `validate` for the spec and refuses (not forceable) on text errors; `_STATE_ERRORS` (`approval_stale`, `untested_ac`) come from the spec's state and never refuse, so reopening works from any state. <!-- source: plugin/cli/src/specone/workflow.py:830, updated: 2026-12-08 -->
- Shown approve command (APPROVE-BY-DEFAULT): `specone approve` takes the approver from git `user.name` when `--by` is missing or blank. Never hand-write the `specone approve <ID>` text in a message: use `approve_hint` in `plugin/cli/src/specone/state.py` (the command plus the `--by "<name>"` note; `purpose` goes between them), or `reapprove_hint` in `approve.py` for re-approval. <!-- source: plugin/cli/src/specone/state.py:195, updated: 2026-12-09 -->
- Test hygiene (TEST-HYGIENE): both suites run through `scripts/strict_tests.py` with `-X dev -W error::ResourceWarning` (gc after each test), so close every file, pipe and `HTTPError`/response you open, fakes included; build made-up AC IDs from parts (`"DEMO" + "-AC" + "01"`, as `SAMPLE_AC` in `plugin/cli/tests/test_audit.py:45`) so `validate` reports no `unknown_ac`. <!-- source: scripts/strict_tests.py:46, updated: 2026-12-09 -->
- Skill releases (SKILL-UPGRADE): `plugin/cli/src/specone/templates/skill-releases.json` is generated, never hand-edited. `make skill-releases` (`scripts/dist.py releases`) builds it from the skills at every earlier `v*` tag; run it before the release commit and commit the file with it. `make dist` first runs `releases --check` and refuses a stale or missing list. <!-- source: Makefile:48, updated: 2026-12-09 -->
