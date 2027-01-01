# specone progress

A new session must be able to continue from this file alone. Read
`CLAUDE.md` (working rules), then `docs/PROJECT_BRIEF.md`,
`docs/ROADMAP.md`, [`docs/USE_CASES.md`](USE_CASES.md) and
[`docs/decisions/README.md`](decisions/README.md) as needed. Batch rules
(integration branch, worktrees, one push per batch, lean tests) and the
paid evals are in [CONTRIBUTING.md](../CONTRIBUTING.md#maintainer-workflow-batches).
Older detail: [v0.24 to v0.32](archive/PROGRESS-v024-v032.md) and the
[history up to 2026-12-11](archive/PROGRESS-history-2026-12.md); v0.33 and v0.34 detail:
[PROGRESS-v033-v034](archive/PROGRESS-v033-v034.md).

## Current state (2027-01-01)

- **Release:** v0.35.0 (2026-12-30, PR #168, tag on `9675ceee`; `dist` and
  `dist-v0.35.0` pushed by the release workflow; `make install-check` 8 of 8).
  One spec, FIX-BATCH-SEVEN: findings 1 to 4 of an external review of
  v0.34.0. `make release-check` 10 of 10, `make release-eval` 5 of 5 (Go
  skipped). After it: PR #170 (the bun.lock timing test of
  MORE-LOCKFILES-AC04 compares equal amounts of text). Earlier releases: the
  [CHANGELOG](../CHANGELOG.md). Exceptions to "tags are never moved": the two
  v0.28.0 re-tags ([archive](archive/PROGRESS-v024-v032.md#current-state-as-of-2026-12-22-re-tags)).
- **Lesson (v0.35):** push the tag only after the CI run on `main` passed,
  because the publish job needs its macOS tests, which run only there or on
  a manual run (`gh workflow run ci --ref <branch>`).
- **Lesson (v0.34):** push the batch branch once in the middle too; the first
  CI run at the end found many Windows-only failures.
- **Phase:** the stable 0.x line (ROADMAP "Now"). One release per batch;
  no PyPI (D0049); installs only from the self-hosted marketplace, from one
  source, `visieai/specone#dist` (INSTALL-DIST).
- **Installs:** the user plugin scope, the project installs and the terminal
  CLI run v0.35.0 (from `#dist`). Pilot update PRs to 0.35.0 are merged and
  deployed.
- **Health (2027-01-01):** `main` clean; 0 open Dependabot and 0 open CodeQL
  alerts; 0 open issues.
- **Next:** the owner picks the next batch.

## Waiting for the owner

- **Three recommendations from PR #165 (2026-12-29), all "no change":** the
  guard stays open when one of its checks crashes (SECRET-GUARD-AC03),
  because one bug could block a whole session; the security skill keeps its
  counting and ordering, because no wrong result is known; the review Action
  keeps its copy of the secret rules (REVIEW-HARDEN-AC08, D0011), because
  tests fail when the copies differ.
- **Skills-directory rescan request:** still a draft in
  [2026-12-27-skills-directory-rescan.md](proposals/2026-12-27-skills-directory-rescan.md);
  only the owner sends it.
- **Item 27 of [2026-12-01-step-1-4-review-followups](proposals/2026-12-01-step-1-4-review-followups.md):**
  still marked "needs one owner answer".
- **Local branches not in `main` (checked 2027-01-01):**
  - `feat/codex-agents` (7 commits): superseded. CODEX-AGENTS is `done` in
    `main` in a newer form (CODEX-ROLE-UPGRADE), including its own handling of
    missing role references. Safe to delete with `git branch -D`.
  - `fix/npx-skills` (worktree `~/specone-wt/npx-skills`, another session)
    and `fix/npx-skills-integration`: spec NPX-SKILLS (approved 2026-12-28,
    state `implementing`) is not in `main` and in no batch table. The owner
    decides: finish it in the next batch, or drop it.
  - Local `dist` is behind `origin/dist`; installs use the remote, so
    `git branch -f dist origin/dist` is enough.

### Standing rule: security alerts before every tag

Before every tag, check the repository's Dependabot and code-scanning
pages. Fix each alert in shipped code (`plugin/`, `review/`, `scripts/`
used by users). Dismiss alerts in test-only code (`evals/seeds/`,
`evals/mass/fixtures/`, tests) with a reason. No open alert at the tag.

## Open follow-ups (owner)

- **Paid `make security-bench SET=more`** (SECURITY-HARDEN): record the
  score. CodeQL may flag the planted bugs in
  `evals/seeds/security-bench-more/`; they are on purpose.
- **Live prompt-suggestion check (NEXT-SUGGEST-AC06):** five replies in
  Claude Code, each ending in a `Next:` command that shows as the grey
  suggestion; note the Claude Code version (the mod needs 2.1.287 or later;
  check what an older version does). Recheck the troubleshooting bullet for
  `allowManagedModsOnly` and `disableAllHooks`.
- **Docs site network check (ARCH-DOCS):** on the built site, confirm the
  browser loads no file from `unpkg.com` (mermaid is vendored).
- **Folder-trust prompt** for a committed `.claude/settings.json`
  (INSTALL-DIST): interactive; check once by hand.
- **4 vs 8 test workers (CHECK-SPEED-BACK):** run `gh workflow run ci --ref
  <branch>` once with `SPECONE_TEST_JOBS` 4 and once with 8; keep 8 only if
  neither `check (3.11)` nor `check (3.15)` is slower, else set the line in
  `ci.yml` back to 4 and amend AC03. Then compare `check (3.15)` with the
  slowest Windows shard on the next 3 queue runs (baseline 456 to 472 s;
  target 300 s or less).
- **Pilots:** merge backend #427 and website #264, then close #426 and #263.
- **Windows shard times on pull requests** (CI-WINDOWS-PR): check the next
  10 PR runs (`gh run view <id> --json jobs`).
- **Owner setting:** restrict updates of `dist` to the release workflow.
- **Comparison page facts** (DOCS-SITE-MORE) were read 2026-12-25; recheck
  when a tool changes.
- **Live rows** for Copilot (second account), Gemini CLI, OpenCode and
  Antigravity: `make tool-live` when installed.
- **INSTALL-ANY-TOOL** stays draft; its `tests:` line named the deleted
  `evals/install-any-tool/` (`build/v033-iat` updates it; needs approval).
- **Open review nits (left open by choice):** REMOVE-UNUSED F7; CI-QUEUE-LINUX's
  open minor (closed by the end review at HEAD, confirm).
- Trademark search (name research done: specone.io uses "SpecOne(TM)").
- Other AI tools (D0055): verified (Claude Code), integration files
  verified (Codex, Copilot), compatible (the rest); the
  [Live checks](install.md#live-checks) table holds the live rows.
- Frozen ideas (owner, 2026-12-20), revisited only when the owner asks:
  native plugins for other AI tools, `testrun --check/--test`,
  `out_of_diff` findings, `scope check`, finding IDs on resume and
  risk-based reviews.
- `specone map --fill` and `findings scope --full` compare with the local
  `main`: fetch and move it to `origin/main` first.

## Repo settings

Rulesets: `release-tags` (`v*` and `dist-v*` tags cannot be deleted, moved
or force-pushed), `dist-branch` (`dist` cannot be deleted or force-pushed)
and `merge-queue-main` (`main` merges through the queue); admins can
bypass. Variable `SPECONE_REVIEW_SMOKE=false`: the review Action smoke job
is off (its macOS job got no runner). REVIEW-SMOKE-MAC makes it Linux-only;
turn the variable on again (due since v0.33.0 shipped; still `false` on 2027-01-01).

## How to resume

1. `git status`, `git log --oneline -5`, `git worktree list` and `gh pr list`
   for open work.
2. `specone status` for the spec table and `specone validate
   --require-tests` for problems.
3. Start with "Waiting for the owner" above, then the batch the owner picks.
4. Update this file after every step: phase, done, next, open questions.

## Links

- [PROJECT_BRIEF](PROJECT_BRIEF.md), [ROADMAP](ROADMAP.md),
  [USE_CASES](USE_CASES.md), [decisions](decisions/README.md),
  [proposals](proposals/README.md), [research](research/),
  [CHANGELOG](../CHANGELOG.md), [CONTRIBUTING](../CONTRIBUTING.md)
- [v0.24 to v0.32 detail](archive/PROGRESS-v024-v032.md),
  [v0.33 and v0.34 detail](archive/PROGRESS-v033-v034.md),
  [full history up to 2026-12-11](archive/PROGRESS-history-2026-12.md),
  [development log before 0.1.0](history/changelog-before-0.1.0.md)
