# specone progress

A new session must be able to continue from this file alone. Read
`CLAUDE.md` (working rules), then `docs/PROJECT_BRIEF.md`,
`docs/ROADMAP.md`, [`docs/USE_CASES.md`](USE_CASES.md) and
`docs/decisions/` as needed. The full history of this file up to
2026-12-11 (112 KB: every phase, step, owner decision and release note) is
in [archive/PROGRESS-history-2026-12.md](archive/PROGRESS-history-2026-12.md),
with the v0.21.0 to v0.24.0 plans moved there on 2026-12-20; read it
only when you need the reason behind an old choice.

## Current state (2026-12-22)

- **Release:** v0.31.0 (2026-12-22; #149, tag on the merge commit `b8ca660a`; sixteen specs, see the v0.31.0 section; the release workflow pushed `dist` and the `dist-v0.31.0` tag). Before it: v0.30.0 (2026-12-21; #146, tag on `2a124cdc`). Before it: v0.29.0 (2026-12-20; FIX-BATCH-THREE, #139: the 29 real
  open findings of older specs fixed; tag on the merge of the
  `release/v0.29.0` PR). Before it: v0.28.0 (2026-12-20; tag on `d9bb40b4`,
  the merge of #136, after the two re-tags below), v0.27.0 (2026-12-19, #116, tag on
  `a6b04d27`), v0.26.2 (2026-12-18, #113, tag `aa2a98f4`), v0.26.1
  (2026-12-17, #112, tag `58b327a9`), v0.26.0 (2026-12-17, #111, tag
  `0e564415`), v0.25.0 (2026-12-15, #109, tag `318e1cc6`), v0.24.0, v0.23.0
  and v0.22.0 (2026-12-14).
  Releases are 0.x stable releases (D0053, D0054); no PyPI (D0049); installs
  come from the self-hosted GitHub marketplace only. `main` uses a merge
  queue: enqueue a PR, a direct merge is refused.
- **Owner decisions 2026-12-18/19:** one release per batch; no v0.26.3 and
  no v0.27.1 (both batches shipped in the next minor). Published tags are
  never deleted (pinned installs and `skill-releases.json` need them).
- **Owner decision 2026-12-20 (one-time exception):** v0.28.0 was deleted
  and re-tagged to include the AUDIT-TRANSITIVE F21 fix (#132, AC07: the
  `go mod graph` output read with a 16 MiB / line limit). The rule above
  still holds for every other release.
- **Owner decision 2026-12-20 (second exception):** v0.28.0 was deleted and
  re-tagged again to include the AUDIT-TRANSITIVE F28/F31/F32/F33 fixes
  (#134, AC08: one 30-second limit for the Go graph run, a killed `go` is
  reaped, lone-`\r` lines counted) and F34/F36/F37 (#136: the wait after a
  kill also ends inside that limit). No open findings. The never-delete
  rule still holds.
- **Phase:** the stable 0.x line.
- **v0.28.0 contents:** CLI-TRACE-AC06 (#118: cancelled specs get no
  `untested_ac`; open minor F7 is settled by the spec change, the owner may
  `findings accept` it), INIT-TEST-COMMAND (#119: `init` skips leading
  `NAME=value` words before its PATH check), CI-CACHE (#120: `cache-warm.yml`
  fills the pip cache on `main`; confirmed: PR #121's `check` jobs logged
  "Cache hit" and restored it; open minor F3 is fixed in the code but was
  outside the re-review scope), AUDIT-MAJOR (#121: `upgrade_major` in
  `specone audit`, a separate major-upgrade question in `/specone:security`,
  new `docs/security.md` with a hardened CI recipe; #126 skips the SARIF
  upload on Dependabot pull requests), DESC-TRIM (#122: agent and
  internal-step descriptions 3,967 -> 1,923 characters), AUDIT-TRANSITIVE
  (#127, #131: transitive packages from npm v2/v3, pnpm v6+, yarn, uv,
  Poetry and PDM lockfiles with `transitive`/`via`, `Pipfile.lock` flat,
  Go parents from an offline `go mod graph` with a `go_graph_unavailable`
  warning, its output read with a 16 MiB / line limit (#132, F21), one 30-second limit for the whole run (#134, #136);
  parent upgrade or override per package manager in `/specone:security`), #130 (docs/security.md names every lockfile),
  TEST-MEANING (#129: test-writer checks facts, not layout; implementer
  blocks instead of reshaping), TEST-CLEANUP (#128: git background work
  off in tests, temp folder removal retries once on `ENOTEMPTY`),
  Dependabot #124 (`actions/setup-node` 7.2.0) and #125 (`coverage`
  7.18.0), and the `architecture.md` knowledge trim (3,006 -> under 1,500
  tokens).
- **v0.27.0 contents:** CI-FAST (macOS/Windows CI runs both suites in
  parallel: Windows ~5-12 min, was 14-16; macOS ~5-6 min, was 7-11; pip
  cache; no duplicate run on push to main), CLI-KNOWLEDGE fixes (dot-folder
  and wider citation paths checked, `../` reported) and terminal masking of
  `knowledge record` summaries. #114 closed the four v0.26.0 spec records.
- **v0.26.2 contents:** NEXT-HINT (Codex continues approved builds
  without resume prompts), Codex guide order, parallel release checks.
- **v0.26.1 contents:** CODEX-COMMAND-DISCOVERY (Codex chat commands with
  one `$` prefix; `$specone-help all` for the full CLI inventory).
- **v0.26.0 contents:** CLI-SHELL-COMPLETION (`completion_guidance`),
  SPEC-CLAIM (shared build activity across worktrees, `handoff --takeover`,
  `[agents] stall_hours`), CODEX-SIMPLE, CLI-PROMPT-SUGGESTIONS
  (`prompt_guidance`), CLI-KNOWLEDGE (`./` citations checked) and the
  LEGACY-SPECS AC04 fix (specs that lost `state.json` are kept).
- **v0.25.0 contents:** REQ-WORDING (#104), INIT-NUDGE (#105), STACK-DRIFT
  (#106), STEP-KNOWLEDGE (#107), CODEX-SPEC-WORKFLOW (docs only), and a docs-standards pass (see the
  CHANGELOG).
- **v0.24.0 contents:** LEGACY-SPECS (#102).
- **Installs:** the user and project-scope plugin installs and the
  `specone` on PATH run v0.31.0 (2026-12-22). A re-tag keeps the version,
  so `plugin update` says "already latest": uninstall and install again.
- **Feature freeze:** lifted by the owner on 2026-12-14 for the approved
  feature specs; after v0.25.0, new features only when the owner asks.

## v0.25.0 decisions (2026-12-14/15)

- Owner: the six approved feature specs were checked against v0.24.0 first;
  four were amended and re-approved, DONE-LESSON was cancelled (the done
  step's knowledge curator already writes lessons), SPEC-CLAIM is deferred
  (its record would live outside the project root; needs a redesign).
- Owner: model per step: implementation agents on Opus, planning on Fable,
  reviews on Fable.
- Owner: build speed: only blockers and real majors start another review
  round; targeted tests between fix steps, the full suite only for recorded
  runs.
- Owner: this repo sets `ignore_apps = ["."]` (the root only holds dev
  tooling).
- Owner: docs pass: pilot notes trimmed to lessons, more config keys in the
  stable contract, the code-of-conduct private route kept on purpose.
- Open, non-blocking findings stay recorded in each spec's review.sarif.

## v0.30.0 batch (released 2026-12-21, PR #146 merged, tag `v0.30.0`)

- Ten specs, all `done` locally (PRIVATE-REGISTRY added 2026-12-21 at the owner's request: `specone audit` never sends packages from a private registry or `GOPRIVATE` modules to OSV, `[audit] public_registries` names proxy hosts; 24 review findings, all fixed; SLIM-TAG added 2026-12-21 at the owner's request: pinned installs from the slim `dist-vX.Y.Z` tag; FIX-BATCH-FIVE added 2026-12-21 at the owner's request: the guard reads brace lists, `$'...'` escapes and Windows launcher names, plus the end review's docs and skill gaps; owner waived its F11 and F13, fixed but recorded after the fix) (decisions D0056, D0057): FIX-BATCH-FOUR
  (incl. the Windows CRLF summary-line fix), FIX-DEPS-INIT, GUARD-GAPS,
  HUMAN-COMMANDS, CONTEXT-TRIM, REVIEW-HARDEN, DOCS-GAPS. The last four were
  built in parallel git worktrees (`~/specone-wt/<id>`, owner
  approved 2026-12-21) and merged into `feat/v030` on top of
  `feat/guard-gaps` -> `feat/fix-deps-init` -> `feat/fix-batch-four`.
- `make check` passes on the merged branch (CLI 2,779 tests 96%, review
  Action 1,062 tests 95%, guard.py 96%, validate 0 errors).
- Owner rules for this batch: push once at the end as one PR (CI is slow);
  release v0.30.0 and refresh the installs (user + 3 project scopes, uv tool)
  without asking again when the final review is clean and CI passes; real
  majors from the final review get fixed first, minors go to a proposal.
- Every review finding of the batch is fixed, waived or accepted by the
  owner (0 open, 2026-12-21). Follow-ups: all done (item 7 became
  PRIVATE-REGISTRY: private-registry packages stay out of OSV).
- Released: PR #146 merged through the merge queue (its macOS job was
  cancelled twice at the queue's 15-minute limit while waiting for a
  runner; the PR was re-enqueued), tag `v0.30.0` on `2a124cdc`, `dist` and
  `dist-v0.30.0` pushed by the workflow. Installs refreshed to 0.30.0 (user
  and 3 project plugin scopes; the CLI through pip in its uv tool
  environment, since `uv` is no longer installed). Worktrees removed. The `release-tags` ruleset covers
  `dist-v*` (SLIM-TAG F6, done 2026-12-21). Checkpoint proposal:
  docs/proposals/2026-12-21-v030-followups.md (all items done).

## v0.32.0 batch (in progress, 2026-12-22)

- Plan: docs/proposals/2026-12-22-v032-plan.md (owner accepted A1, A2, B1-B4, C1-C4, E1-E6, F1-F3; SPEC-CLAIM deferred). Owner added four security specs on 2026-12-22 after a code check found real gaps: AUDIT-PRIVATE, AUDIT-NO-FIX, AUDIT-GO-STDLIB, AUDIT-SAFE-INSTALL.
- 23 specs, all spec-reviewed and approved by the owner: the 17 planned (commit `5e8e3236`), the 4 security specs, OWNER-NEXT (owner report: after approve, the `Next:` line named another waiting spec in the other-tools form; built and reviewed on `v032`) and SKILL-CLEANUP (owner request: `specone init` removes untouched skills a release no longer ships). Worktree `.claude/worktrees/v032`.
- Checks before the verify round: a standards check against similar tools (owner rule: every change follows common practice), a cross-spec and cross-track consistency check, and a docs and proposals check. Their fixes land before the verify round.
- Proposal for after v0.32: docs/proposals/2026-12-22-harness-measure.md (an eval run per release; `metrics summary --since <tag>`).
- Build: four parallel worktree tracks from `v032` (`~/specone-wt/v032-<track>`, branches `track/core`, `track/security`, `track/release`, `track/initmap`; SKILL-CLEANUP is built in the initmap track after MAP-FILL-BRANCH), grouped to keep files apart; the tracks still shared a few files (the review, verify and done skills and `docs/cli-json.md`) and merged into `v032` cleanly. Each spec: plan, red, green, two-lens review, fixes, to `verifying`.
- Batch rules (E4, E5): a mid-batch review once half the specs are built; after the first full verify round the batch is frozen (only fixes for its findings, no new scope).
- Owner answers 2026-12-22: VERIFY-ONCE refuses done after a later failure of the reused command; EARLY-SYNC counts only the spec's own files; INIT-CONFLICT-HELP's next init places the skill and names the backup; CLEAR-QUESTIONS accepts `yes`, `y`, `ok` (and `recommended`, see below).
- E1 RELEASE-CHECK runs `make check`, `make mass`, `make tool-check` and the two stale checks; E3 UPGRADE-TEST runs on every code pull request.
- Owner decisions 2026-12-22 after the build (simplifications, details in the plan's "Owner decisions after the build"): A DONE-SHARED-FILES one rule, no `docs/PROGRESS.md`, verify run only, the review follows REVIEW-REUSE-AC03; B EARLY-SYNC `last_sync` keeps the commit, reuse by REVIEW-REUSE's rule, no `diff_sha256` or `--synced` (internal `findings synced <ID>` records a clean sync); C PR-TEXT-FROM-METRICS AC03 guard dropped; D PARALLEL-CHECK `mktemp -d` and shell `trap` in the Makefile; E DIST-SMOKE no `make dist-smoke`, no `--timeout`/`--ref`; F SLOW-TESTS list only when `CI` is set; G AUDIT-PRIVATE AC02 one rule and one warning order with AUDIT-SAFE-INSTALL; H README-SECURITY matches AUDIT-NO-FIX and AUDIT-PRIVATE; I AUDIT-NO-FIX choices `replace`/`mitigate`/`waive`; J INIT-CONFLICT-HELP adds `backup/` to `.specone/.gitignore`; K CLEAR-QUESTIONS also accepts `recommended`.
- Specs amended for these (state `spec_review`, waiting for the owner's re-approval): DONE-SHARED-FILES, EARLY-SYNC, PARALLEL-CHECK, DIST-SMOKE, SLOW-TESTS, AUDIT-NO-FIX, INIT-CONFLICT-HELP, CLEAR-QUESTIONS, and the older AUDIT-GO-STDLIB, AUDIT-MAJOR, FLOW-SHIP, SCHEDULED-AUDIT, SECURITY-NEXT (AC wording that the new specs changed). PR-TEXT-FROM-METRICS, AUDIT-PRIVATE and README-SECURITY (not built yet) were sent back to spec review for these changes. SKILL-INIT (legacy) got the same wording fix and a History line; `amend` refuses legacy specs. Code and skill text for A, B, D, E, F, I, J and K still have to follow the amended ACs.

### v0.32 status (2026-12-23)

Specs added 2026-12-23 (owner, late): SECRET-LIST, SECRET-LIST-MORE, SEVERITY-ONE, BACKUP-LIGHT, CI-FETCH-TAGS, TEST-WORKERS, LEGACY-BASELINE, AMENDED-BY, GUARD-GAPS-TWO, STATE-SIZE, JSON-CONTRACT, AUDIT-INPUTS, INPUT-ROBUST, RUN-SCOPE, AC-HASH-FULL (plus SECRET-GUARD, REVIEW-HARDEN, FLOW-SHIP, TRACE-TIMING).

Branches: SECRET-LIST, SECRET-GUARD, REVIEW-HARDEN, FLOW-SHIP and SECRET-LIST-MORE build on `track/core`; AC-HASH-FULL on `track/achash`. Both still have to merge into `v032`.

State of the late specs (from `specone state list --json`):

- SECRET-LIST, SECRET-GUARD, REVIEW-HARDEN, FLOW-SHIP, SECRET-LIST-MORE: `approved`; build on `track/core` (plan, red, green).
- AC-HASH-FULL: `approved`; build on `track/achash`.
- TEST-WORKERS: `implementing`; finish green, then review.
- GUARD-GAPS-TWO: `reviewing`; fix review findings, then verify.
- SEVERITY-ONE, BACKUP-LIGHT, CI-FETCH-TAGS, LEGACY-BASELINE, AMENDED-BY, STATE-SIZE, JSON-CONTRACT, AUDIT-INPUTS, INPUT-ROBUST, RUN-SCOPE: `verifying`; wait for the verify round.
- TRACE-TIMING: `verifying`; wait for the verify round.
- The other v0.32 specs are `verifying` (built) or `spec_review` (amended, waiting for the owner's re-approval).

Owner decisions 2026-12-23:

- Lean tests: 1-2 tests per Then/And clause. Trim the v0.32 tests before verify.
- Red/green run only the spec's own tests (RUN-SCOPE; app setting `test_spec`).
- All fixes go into v0.32 (scope "Fixes + P1, P2").
- 24 recommended answers accepted for the late specs.
- AC hash v2 for new approvals; old approvals keep the old check (AC-HASH-FULL).
- SECRET-LIST route skill text moved to on-demand parts to meet SKILL-TRIM-AC01.
- UPGRADE-TEST-AC01 allows `.claude/settings.json`.
- Done steps run in 4 parallel agents.
- Re-runs: green runs were re-run because timing tests failed under load average 130-420. Fixed by TRACE-TIMING, SECRET-GUARD relative checks and TEST-WORKERS.

Next steps:

1. Merge `track/core` and `track/achash` into `v032`.
2. Owner re-approves the amended specs (every spec in `spec_review` that was approved before; list them with `specone state list`).
3. Trim the v0.32 tests.
4. Verify round.
5. Final batch review (Fable, with a standards lens).
6. Done steps.
7. release-check.
8. Push and PR (owner approval needed).
9. Tag v0.32.0.

## v0.31.0 (released 2026-12-22, #149)

- SIMPLE-NEXT done (PR #148, with the `chore(release): v0.31.0` bump; the tag waits): `specone next` prints one command line; skills ask for one command per reply. Owner choices: keep the launcher, `/specone:spec <ID>` for AI steps, batched questions stay. Built by a workflow in two parallel worktree tracks; the separate verify spec sync was skipped (each track's reviewer checked its AC).
- Owner 2026-12-22: three more items go into v0.31.0 before the tag: security fixes through the spec flow (docs/proposals/2026-12-22-security-fix-via-spec.md), faster Windows CI (test step 558 s with 4 workers against about 200 s on macOS; measuring per-module times), and the skill size trim (route skills 183 bytes under the SKILL-TRIM budget).
- After the tag: refresh installs (user and 3 project scopes, CLI) and the skill copies in the two pilot projects (one PR each).
- Built on the `v031` integration branch, all specs to done in one release PR: SPEC-AMEND (internal `specone amend`), CLI-APPROVE-AC06 (several IDs in one approve), SKILL-FIX and SKILL-SPEC-REVIEW (skills edit the AC, then amend), SECURE-VIA-SPEC, SECURITY-NEXT (fix command per open item; `audit` `next`), COMMAND-CONSISTENCY, UPDATE-NOTICE (daily release check in `specone next` only), SCHEDULED-AUDIT (`init --audit-schedule`), FLOW-TRIM, FLOW-SHIP (`specone pr`, optional PR check), CLI-INIT (root app named after the folder), REVIEW-HARDEN-AC08 (no secret goes to the model provider), OWNER-COMMANDS (`/specone:approve`, `waive`, `accept`), CI-DEDUP and CI-WINDOWS-FAST.
- Owner 2026-12-22: dropped RED-AT-COMMIT, AFFECTED-TESTS and UPDATE-PR; `specone amend` stays internal; `/specone:security` runs the dependency check and the code review with no question; the user surface stays /specone:spec, fix, security, status (plus init and help) and the owner's approve/waive/accept.
- Verify spec sync found 15 mismatches: 10 ACs amended to the verified behavior (owner re-approved 9 specs), 4 code fixes with red/green. The final batch review (Fable) found 4 more, all fixed: `specone pr` refused fix branches (`branch.is_fix` now reads the round a `done` move ended), the older-launcher fallback with `--json`, owner steps no longer run the update check, and docs/cli-json.md names `specone pr`.
- Windows CI test step after CI-WINDOWS-FAST: 421 s and 428 s on the PR runs, 541 s on the merge-queue run, against the 558 s baseline (about 24% faster on PR runs).
- Late additions before the tag: `/specone:approve` takes several IDs (CLI-APPROVE F1; OWNER-COMMANDS-AC01 amended and re-approved); the A/B eval setup specs use the root app's folder name (the `mass` check failed on the first PR run).
- After the release: installs updated; the pilot projects got update PRs. Skill copies made by a pre-release build match no release and show as `conflict`: regenerate them, never hand-merge.
- The v0.32 proposal "one verify at a commit counts for every spec at that commit" became VERIFY-ONCE (v0.32).

## After v0.30.0 (2026-12-22, PR #147, in v0.31.0)

- CI-QUEUE-MACOS (owner: "fix the merge queue time limit"): in `merge_group` runs the `os-tests (macos-latest)` job runs on `ubuntu-latest`, so the required check (classic branch protection on `main` requires it) reports without waiting for a macOS runner; pull requests still test on macOS and Windows. The first design (exclude the job) was dropped in review (F2: the required check would never report); AC01 re-approved.
- HUMAN-NEXT-STEP-AC04 (owner: "make sure future it not need full command"): every skill's "Find the CLI" sentence says the full plugin path is only for the agent's own commands; the user is shown the `cli_command` from `specone next`. Ships with the next batch (owner 2026-12-22: no v0.30.1).
- Pilot projects updated to v0.30.0 skill copies (two PRs, both merged); a third pilot uses the plugin only. Their copies need one more refresh after the next release.
- Note: `specone map --fill` and `findings scope --full` compare with the local `main`; fetch and move it to `origin/main` first, or they take an old base.

## Next (owner decides at a checkpoint)

- Open proposals (after v0.32): docs/proposals/2026-12-22-harness-measure.md (H1, H2) and docs/proposals/2026-12-22-standards-followups.md (S1-S4; S5-S7 went into v0.32). The proposals audit on 2026-12-20 closed the 11
  older proposals (shipped, superseded or rejected; each file says which).
  Rejected by the owner that day: the moving `v0` tag, CI on PRs into
  non-main branches, paid eval tiers, the spec template's "Where in the
  code" table and a hotfix catch-up path. The owner ran the FIX-BATCH-THREE
  close-out script; no review finding is open.
- Real use in the pilot projects stays the main source of fixes (OWNER-NEXT came from it).

## Frozen ideas (owner, 2026-12-20)

Features under the freeze, kept only as ideas; revisit only when the owner
asks: native plugins for other AI tools (2026-12-08-native-plugins),
`testrun --check/--test` (run-matching-by-hash item 2), `out_of_diff`
findings (2026-12-09-follow-ups item 2), `scope check`,
finding IDs on resume and risk-based reviews (project-review B6, B7, B8, D9).

## Open follow-ups (owner)

- Trademark search (name research done: specone.io uses "SpecOne(TM)").
- Other AI tools (D0055): verified (full run recorded: Claude Code),
  integration files verified (Codex, Copilot) and compatible (the rest).
  Matrix: `docs/research/compat-matrix-v0.17.0.md`.

## Repo settings (done 2026-12-20)

- Ruleset `release-tags`: `v*` tags cannot be deleted, moved or
  force-pushed; repository admins can bypass (for an owner-approved
  exception such as the v0.28.0 re-tags).
- Ruleset `dist-branch`: `dist` cannot be deleted or force-pushed; the
  release workflow's fast-forward push still works; admins can bypass.
- Ruleset `merge-queue-main` (earlier): `main` merges through the queue.
- Variable `SPECONE_REVIEW_SMOKE=true` (set 2026-12-09): the review
  Action smoke job runs on every pull request.

## How we work (reminders that save time)

- One release per batch, never per spec. Never push, merge or install
  packages without approval. The merge queue is on for `main`; enqueue a
  PR when its checks are green.
- Tests first, each naming its AC ID. `make check` is what CI runs.
- Pattern entries (`.specone/knowledge/apps/cli/patterns*.md`) name the
  files they are about in `Paths`; keep them narrow so `specone context`
  stays small.
- New work starts under `## [Unreleased]` in `CHANGELOG.md`.

## How to resume

1. `git status` and `git log --oneline -5`; check open PRs with `gh pr list`.
2. `specone status` for the spec table and `specone validate
   --require-tests` for problems.
3. Check the in-flight PRs above (merged, or still waiting). After a
   release PR merges, tag its merge commit on `main` (`vX.Y.Z`) and let
   the release workflow publish.
4. Pick work from the current batch's specs, fixes and real-use evidence;
   new features only when the owner asks.
   Update this file after every step: phase, done, next, open questions.

## Links

- [PROJECT_BRIEF](PROJECT_BRIEF.md), [ROADMAP](ROADMAP.md),
  [USE_CASES](USE_CASES.md), [decisions](decisions/),
  [proposals](proposals/), [research](research/),
  [CHANGELOG](../CHANGELOG.md), [CONTRIBUTING](../CONTRIBUTING.md)
- [Full history up to 2026-12-11](archive/PROGRESS-history-2026-12.md),
  [development log before 0.1.0](history/changelog-before-0.1.0.md)
