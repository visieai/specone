# Patterns: project rules, review (cli)

## When an unreported finding closes

- Use: `plugin/cli/src/specone/findings.py:615`
- Paths: `plugin/cli/src/specone/findings.py`
- Rule: Finding closure (FINDINGS-CLOSE): an unreported finding closes only when its `baseline` changed (file content hash, or for an AC-only finding a hash of HEAD and the uncommitted feature files, leaving out the spec's own `review.sarif`); a path outside the project or an unreadable git state keeps it open (`baseline unknown`); each closure records `fixed_by`. <!-- source: specs/features/findings-close/design.md, updated: 2026-12-07 -->

## How to leave implementing without a behavior change

- Use: `plugin/cli/src/specone/state.py:665`
- Paths: `plugin/cli/src/specone/state.py`, `plugin/cli/src/specone/workflow.py`
- Rule: No-behavior fixes (NO-BEHAVIOR-CHANGE): leave `implementing` with `state set <ID> <next> --no-behavior-change --note`, never `--force`; it waives only `red_green_missing` and needs a committed, passing green run of the configured test (`green_missing`); `workflow.implementing_start` finds where the current implementing round began. <!-- source: specs/features/no-behavior-change/design.md, updated: 2026-12-07 -->

## Where verify gets its spec sync diff

- Use: `plugin/cli/src/specone/findings.py:1820`
- Paths: `plugin/cli/src/specone/findings.py`
- Rule: Verify's spec sync diff comes from `specone findings scope <ID> --full` (FULL-DIFF): merge base on the spec's branch (last review ignored), else the first matched red run; secret files, the spec's own folder and `.specone/` (but `config.toml`, masked) left out. Agents never build review diffs with `git diff`.

## How the task-review guard counts task commits

- Use: `plugin/cli/src/specone/workflow.py:338`
- Paths: `plugin/cli/src/specone/workflow.py`, `plugin/cli/src/specone/findings.py`
- Rule: The task-review guard (TASK-REVIEW-SINCE) counts only code tasks with a task commit whose own committer date (`%ct`) is at or after the build start (last entry into `implementing`, not from `blocked`); an unreadable or future start counts every task commit (fails closed). Ticked tasks without a task commit never count.

## How review diffs and the end review treat renames and secrets

- Use: `plugin/cli/src/specone/findings.py:731`
- Paths: `plugin/cli/src/specone/findings.py`
- Rule: Review hardening (HARDENING): renames and copies touching a secret file (by git copy detection or by stored blob IDs, never reading the secret) keep both paths out of review diffs; the end review stores `ac_sha256` (every line of the Acceptance criteria section plus the test fields), so the done step's own spec edits keep it current; runs list git-ignored test-loader files.

## How findings scope picks its base

- Use: `plugin/cli/src/specone/findings.py:1474`
- Paths: `plugin/cli/src/specone/findings.py`
- Rule: Review base (REVIEW-BASE): `findings scope` starts at `--base`, else the last review, but at the spec branch's merge base with `main` when the last review is strictly older than it (a reopened spec); else the merge base, else the first matched red run. Helpers `_branch_merge_base` and `_strictly_older` fail safe to the last review on any git error. <!-- source: plugin/cli/src/specone/findings.py:1474, updated: 2026-12-08 -->

## How map --fill treats an approved spec

- Use: `plugin/cli/src/specone/map.py:308`
- Paths: `plugin/cli/src/specone/map.py`
- Rule: Fill and approval (FILL-KEEPS-APPROVAL): `map --fill` never writes `tests` of an approved spec (the approval covers the test fields); such test files go to `fill.tests_left_out`, which the done step shows. <!-- source: plugin/cli/src/specone/map.py:308, updated: 2026-12-08 -->
