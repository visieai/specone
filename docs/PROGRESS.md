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

## Current state (2027-01-02)

- **Release:** v0.36.0 (2027-01-02, PR #174, tag on `8eb329bf9`), details
  below under "Released".
- **Now:** the release of v0.37.0, branch `release/v0.37.0`. The fixes are on
  `main` (PR #186, merged 2027-01-02): UPGRADE-CMD-AC06 (`specone upgrade` for
  pip installs) and GUARD-PROSE-AC08 (a star before a name in Python code or
  arithmetic is not a secret file). The pip command passed in real PowerShell
  and `cmd` on Windows CI.
- **Dependabot:** pull requests #175 to #185 are taken in on the release branch
  (owner, 2027-01-02). DOCS-SITE-AC05 now asks for one exact `mkdocs-material`
  version and names none, so an update needs no new approval.
- **Paid runs of v0.37.0 (owner, 2027-01-02):** the first release eval failed
  `01-po-review` twice: the check compared one spec's findings with those of two
  specs, and the second try stopped with a server error. The check now counts
  per spec. The second release eval has no failure (Go skipped); the benchmark
  found 12 of 12 with 0 decoys flagged, the clean app 0 false alarms.
- **Release check:** the last clean run of `make release-check` passed 10 of 10
  (2027-01-02).
- **Next:** the release pull request, its merge, then the tag after the CI run on
  `main` passed, then the update of the pilot repos (all approved by the owner).
- **Overall review (Fable, two reviewers, 2027-01-02):** each finding was
  checked again in the code or the official pages before a fix. Fixed: new
  model prices in the review Action, the long-number "internal error", three
  reads of each spec in `specone next`, slow imports at start, two text
  corrections. Dropped: the "Opus 5.5" cost label (not wrong) and a harmless
  typo in the spec-reviewer agent: a changed agent text also changes
  `.codex/agents/` on upgrade, which UPGRADE-TEST-AC01 does not list. The next
  real change of an agent needs that AC amended first.
- **Rescan request:** the owner sent it to Skills Directory on 2027-01-02, by
  the form. The [text](proposals/2026-12-27-skills-directory-rescan.md) keeps
  its "DRAFT, not sent" mark, because SECURITY-CLAIMS-AC06 pins it.
- **Previous release:** v0.35.0 (2026-12-30, PR #168, tag on `9675ceee`; `dist` and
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
  CLI run v0.36.0 (from `#dist`). Pilot update PRs to 0.36.0 are merged and
  deployed.
- **Health (2027-01-02):** `main` clean; 0 open Dependabot and 0 open CodeQL
  alerts; 0 open issues.
- **Batch v0.36** ([plan](proposals/2027-01-01-v036-plan.md), accepted
  2027-01-01), pull request #172. Five specs are `done`:
  the three of the plan (CLAIM-DONE, TIMEOUT-SWEEP, SECURITY-SKILL-SPLIT) and
  two the owner added on 2027-01-02, LEAN-OUTPUT (shorter JSON answers,
  `status --open`) and DEPRECATED-UPGRADE (the security skill shows npm's
  message before an upgrade to a deprecated version). They were built on the
  local branch `feat/deprecated-upgrade`, on top of the batch branch. All 11 old review
  findings are closed: 9 fixed, CLI-WORKFLOW F4 and F5 (macOS part) waived
  by the owner.
- **Checks:** `make check` and `make mass` passed on all five specs
  (2027-01-02). CI of #172 passed on all five.
- **Final review (Fable, 2027-01-02):** ready, no blocker or major. Its
  findings are fixed: `status --open` lists a finished spec that is still being
  built, docs, and old test logs left out of `state get`.
- **Dist (2027-01-02):** 162 files, 1,930 KB (limit 185 files, 2,400 KB); two
  files more than v0.35.0, both needed; nothing unneeded ships.
- **Paid fix evals:** run 1 (2027-01-01) 0 of 2, because both tests were out
  of date: `secure/06` expected a direct code fix (SECURE-VIA-SPEC stops for
  the owner's approval), and `secure/07` (also 10 and 11) used made-up
  lockfile checksums, which npm refuses. Repaired; the waiver check moved
  from 06 to 07. Run 2 (2027-01-02): 2 of 2, one run each.
- **Evals changed after run 2:** `secure/07`, `10` and `11` follow the
  deprecated-version question. Run 3 of 07 (2027-01-02) failed: the question
  had no letter but asked for `A: yes`. Fixed in the skill (also for the major
  question) and the eval. Run 4 passed (1 of 1).
- **Merged:** #172, 2027-01-02 (`dadf1abeb`), CI 13 of 13. Release branch
  `release/v0.36.0` (same worktree): the changelog compare links
  (MAKE-RELEASE), stricter answer rules in the secure evals, v0.36.0 files.
  `secure/10` passed; `secure/11` failed on its sample (the SQL injection
  stops for the owner's approval), fixed. Its second run did everything
  right; one check failed because its rule did not allow "in app `proj`" in
  the major question. Rule fixed, and the question now carries its `A.`. Run 3
  passed.
- **Paid release runs (2027-01-02, `e463be204`):** release eval 5 of 6
  passed, Go skipped (no Go on the Mac, as in v0.35.0); security benchmark
  12 of 12 found, 0 of 9 decoys flagged; clean app 0 false alarms.
- **Released:** v0.36.0, 2027-01-02. #174 merged (`8eb329bf9`), `main`'s CI
  and the release workflow passed, `dist-v0.36.0` published.
  `make install-check` on it: 8 of 8 paths passed (not covered: Windows, uv,
  pipx). It ran after the release, not before `make release`. #173
  (Dependabot, a test sample) closed unmerged. Merged local branches and the
  worktree removed.
- **Next:** the owner sends the rescan request
  (`docs/proposals/2026-12-27-skills-directory-rescan.md`). No batch is
  planned.

## Decisions made 2027-01-01

- **PR #165 points, all "no change" (accepted):** the guard stays open when
  one of its checks crashes (SECRET-GUARD-AC03), because one bug could block
  a whole session; the security skill keeps its counting and ordering,
  because no wrong result is known; the review Action keeps its copy of the
  secret rules (REVIEW-HARDEN-AC08, D0011), because tests fail when the
  copies differ.
- **NPX-SKILLS dropped** (replaces the same-day choice to finish it): it
  would add a second install route next to `visieai/specone#dist`
  (INSTALL-DIST). It was never in `main`. Its branches `fix/npx-skills`
  (worktree `~/specone-wt/npx-skills`, another session) and
  `fix/npx-skills-integration` still exist locally.
- **`feat/codex-agents` deleted:** its work is in `main` in a newer form
  (CODEX-AGENTS `done`, CODEX-ROLE-UPGRADE).
- **`SPECONE_REVIEW_SMOKE` set to `true`:** the review Action smoke job runs
  again (Linux only, REVIEW-SMOKE-MAC).

## Waiting for the owner

- **Skills-directory rescan request (optional):** a draft in
  [2026-12-27-skills-directory-rescan.md](proposals/2026-12-27-skills-directory-rescan.md);
  only the owner sends it, after v0.36.0 is tagged. Its
  claims still hold on 2027-01-01. It only changes the public listing
  (a "critical" false positive), not specone itself.
- Local `dist` is behind `origin/dist`; installs use the remote, so
  `git branch -f dist origin/dist` is enough.

### Standing rule: security alerts before every tag

Before every tag, check the repository's Dependabot and code-scanning
pages. Fix each alert in shipped code (`plugin/`, `review/`, `scripts/`
used by users). Dismiss alerts in test-only code (`evals/seeds/`,
`evals/mass/fixtures/`, tests) with a reason. No open alert at the tag.

## Open follow-ups (owner)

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
- **Owner setting:** restrict updates of `dist` to the release workflow.
- **Comparison page facts** (DOCS-SITE-MORE) were read 2026-12-25; recheck
  when a tool changes.
- **Live rows** for Copilot (second account), Gemini CLI, OpenCode and
  Antigravity: `make tool-live` when installed.
- **Open review nit (left open by choice):** REMOVE-UNUSED F7.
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
bypass. Variable `SPECONE_REVIEW_SMOKE=true`: the review Action smoke job
was off while its macOS job got no runner; REVIEW-SMOKE-MAC made it
Linux-only, and the variable is `true` again since 2027-01-01.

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
