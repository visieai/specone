# specone progress

A new session must be able to continue from this file alone. Read
`CLAUDE.md` (working rules), then `docs/PROJECT_BRIEF.md`,
`docs/ROADMAP.md`, [`docs/USE_CASES.md`](USE_CASES.md) and
`docs/decisions/` as needed.

## Current phase

**Current release: v0.19.0 (2026-12-11): fixes from the second pilots. STALE-MAIN and HUMAN-NEXT-STEP (#81), MAKE-RELEASE (`make release VERSION=X.Y.Z`), DOCS-MATCH-CLI (CI checks flags and codes against docs/cli-json.md) and FRICTION-FIXES; pilot report docs/research/pilot-backend-2026-12-10.md. Feature freeze holds: next work is fixes and evidence from real use only.** v0.18.0 (2026-12-10): spec approval on GitHub and a faster start. SWAP-ROLLBACK-FAIL, INIT-DEFAULT-QUIET, FINDING-SAME-AS (#77), FAST-START (#78), SPEC-PR-SYNC and APPROVE-PR (one final feature: `specone approve <ID> --pr <n>`) and the docs fixes; release PR #80 (`batch/v018-combined`). ** v0.17.0 (2026-12-09): quieter setup and faster status. INIT-UNREAD-SETTINGS (#70), GUARD-COVERAGE (#71), TOOL-CHECK-ALL (#72), FAST-STATUS (#73), the merge queue on `main` and D0055 (Codex and Copilot are "integration files verified").** v0.16.0 (2026-12-09): less friction in daily use. SPEC-REVIEW-GUARD (#61), FILL-KEEPS-APPROVAL (#62), LANE-KEEPS-PROOF (#63), BRANCH-BASE (#64), SKILL-UPGRADE (#65), TEST-HYGIENE (#66), PATTERNS-PER-SPEC (#67), APPROVE-BY-DEFAULT (#68), the docs fixes and the CI `merge_group` trigger.** v0.15.1 (2026-12-08): release only from `main` (RELEASE-GUARD), Dependabot for the pip dev tools (DEPENDABOT-PIP), the ticket markup guard (SKILL-TICKET AC02) and a reopened spec's review covers only its branch (REVIEW-BASE).** v0.15.0 (2026-12-08): hardening and frontend apps (HARDENING: a renamed or copied secret file stays out of review diffs, FULL-DIFF F5 closed; the end review stores `ac_sha256` so done-step edits do not make it stale; the quick-lane file count sees the spec's branch; git-ignored test loaders listed in `ignored_loaders`. FRONTEND-READY: `ui_test_runner_missing` warning with a Vitest/Testing Library/Playwright suggestion, nothing installed without a yes; UI ACs as checkable behaviour; Vitest/Jest load failures count as collection errors).** v0.14.0 (2026-12-07): proof integrity part 5 (HUMAN-ONLY, D0051 item 5: only the owner approves, waives, accepts or forces; FULL-DIFF, B1: verify reads a secret-safe whole-branch diff; TASK-REVIEW-SINCE, A11: only this build's tasks need task reviews). D0051 is done.** v0.13.0 (2026-12-07): proof integrity part 4 (NO-BEHAVIOR-CHANGE, D0051 item 4: `--no-behavior-change` waives only red/green; fix steps never use `--force`).** v0.12.0 (2026-12-07): proof integrity part 3 (FINDINGS-CLOSE, D0051 item 2: a finding closes only when its code changed; `fixed_by` records the review).** v0.11.0 (2026-12-07): proof integrity part 2 (PROOF-INPUTS, D0051 item 3: the approval covers `test`/`tests`; `.specone/config.toml` is a feature file).** v0.10.0 (2026-12-07): proof integrity part 1 (D0051 A2, A3, A6, A9, A10; PR #34), the first stable release (D0053); re-tagged on 2026-12-07 (owner decision: nobody had pinned it yet), last at the merge of PR #40, so it also carries: every documented part stable (D0054), Codex and Copilot verified, the docs consistency and plain-English pass (PR #39), Windows support with macOS and Windows CI (CLI-WINDOWS, PR #40), and a final review pass (four stages in the README, a settings table, diagrams; PR #41).** v0.9.0 (2026-12-06): ticket reference, one `check` command. v0.8.0: `feat/<id-lower>` and
`fix/<id-lower>` build branches chosen by `specone branch` (CLI-WORKFLOW-AC09);
the spec skill loads its new-spec, review and reopen parts on demand (23 KB to
12 KB); free skill-CLI contract tests in CI; leaner evals (`--changed`,
`sonnet` for screening, hard checks stop a run, `--keep-failed`) with stale
checks updated; agents ground their claims (SKILL-BUILD-AC06); after
self-approval the build starts right away (SKILL-SPEC-REVIEW-AC02, owner
decision).
- **v0.18.0 (2026-12-10):** 6 specs, one release (PR #80):
  SWAP-ROLLBACK-FAIL, INIT-DEFAULT-QUIET, FINDING-SAME-AS, FAST-START,
  SPEC-PR-SYNC and APPROVE-PR (shipped as `specone approve <ID> --pr <n>`;
  `approval import` was replaced before release), plus the docs fixes and
  `AGENTS.md` rule 7 (the human runs `specone approve`, the agent never
  does). Release gates: `make tool-check` and the install check (built CLI
  reports 0.18.0; init on a v0.17.0 project updates the skills with no
  conflict).
- **Feature freeze (owner, 2026-12-10):** the next work is fixes and
  evidence from real use only, no new features.
- **Open follow-ups:** the remaining consistency-audit items, for later.
  41 specs written before the state machine (v0.2) still show state
  `draft` in `specone status` although they are built and tested;
  reconciling their state files is a follow-up (owner to decide).
- **v0.17.0 (2026-12-09):** the 4 specs of the batch (INIT-UNREAD-SETTINGS,
  GUARD-COVERAGE, TOOL-CHECK-ALL, FAST-STATUS), one release. The merge
  queue is on for `main` (CI runs on `merge_group`). Release gates: the
  compatibility matrix for all 10 tools
  (`docs/research/compat-matrix-v0.17.0.md`, `make tool-check` 10/10) and an
  RC rehearsal from a fresh clone, including an upgrade of a v0.16.0
  project (results in the release PR). D0055 (owner accepted
  `2026-12-09-verified-label.md`): Codex and Copilot are "integration files
  verified".
- **v0.16.0 (2026-12-09):** 8 specs, one release; compatibility matrix
  `docs/research/compat-matrix-v0.16.0.md`.
- **Next:** fixes and real-use evidence only (feature freeze).
- **Open minors:** FAST-STATUS F1 (no direct unit test of the
  `spec_folder(spec=)` fallback) and F7; GUARD-COVERAGE F2 (docstring nit);
  SKILL-UPGRADE F14 (swap and rollback both fail: the old copy is only in
  the named hidden folder) and F9/F13 nits; the findings re-ID follow-up.
  The batch's findings are in each spec's `state.json`; the older ones in
  `docs/proposals/2026-12-09-follow-ups.md`.
- **Proposals for the next checkpoint (2026-12-09):**
  `2026-12-09-spec-pr-approval.md` and `2026-12-09-follow-ups.md`.
- **v0.15.0 released (2026-12-08)** from merge commit `4abc152` (PR #48; HARDENING, FRONTEND-READY). A first tag on the unmerged branch was
  pulled back before anything was published; RELEASE-GUARD now refuses such a tag.
- **v0.15.1 (2026-12-08):** RELEASE-GUARD (#50), the docs pass (#49, #52),
  DEPENDABOT-PIP (#51), the ticket markup guard (#53) and REVIEW-BASE (#54)
  are merged; release commit on `release/v0.15.1`. After it merges, tag the
  merge commit on `main` (`v0.15.1`); RELEASE-GUARD checks the tag.
- **Next (owner, 2026-12-08): one real feature per pilot, after v0.15.1.**
  Pilot backend: upgrade to v0.15.1, remove its two cancelled draft specs,
  then B1 (ticket tags collapse inner spaces like lead tags; 3 ACs). Pilot
  website: the owner commits the Vitest setup first, then W1 (the onboarding
  file dropzone rejects empty files and announces errors with
  `role="alert"`; 3 ACs). New branch in each, no push, owner approves the
  ACs; record time, tokens, AC coverage and friction in `docs/research/`.
- **Waiting on the owner:** repo settings (a tag rule for `v*` tags, branch
  protection for `dist`, the variable `SPECONE_REVIEW_SMOKE` so the review
  Action runs on a real pull request, C3).
- **Proposals for the next checkpoint:** a moving `v0` tag for the review
  Action (`2026-12-08-moving-major-tag.md`); native plugin packages for other
  AI tools (`2026-12-08-native-plugins.md`: test the existing plugin in
  Copilot and Codex first); a release smoke set of about 5 scenarios (C1);
  CodeQL and signed release provenance; plus the older ones listed below.
  Then A12 (CLI-TRACE-AC01 wording) and the lean-flow items (D0050).
  Releases are 0.x stable releases (D0053, D0054).
- Eval setup: the known gap is fixed: done/review scenarios remove the unavailable fixture
  lint and typecheck commands. The verify scenarios retain their working lint
  fixture because they exercise those checks. A five-run live sample also
  exposed two stale checks in `done/03-knowledge-full-lane`; the command matcher
  now accepts `$S` aliases and the unsupported common-proposal check is removed.
  Rechecking captured results against the corrected criteria gives 4/5; one
  run missed the required curator subagent. The corrected scenario passed a
  fresh run on 2026-12-07 (1/1, model sonnet).
- **v0.9.0 (2026-12-06):**
  SKILL-TICKET done (a self-build proof: 2/2 ACs, no forced moves, 1 h 54 min,
  332k subagent tokens; record in
  `docs/research/proof-skill-ticket-2026-12-06.md`); fix for lost task
  reviews (CLI-FINDINGS-AC05); D0050 accepts the leaner build flow;
  VERIFY-CHECK done (D0050 item 5: one `check` command for verify and done;
  3/3 ACs, 1 forced no-behavior verify fix, about 46 min, 583k subagent
  tokens); eval setup fixes. Released as v0.9.0 (PR #33).
- **Group A (D0051):** CLI-TRACE (A3) and CLI-WORKFLOW (A2, A6, A9, A10)
  are done and released in v0.10.0 (PR #34); CLI-WORKFLOW's verify ran on a
  clean tree. The rest of D0051 is done: PROOF-INPUTS (A4, A5, v0.11.0),
  FINDINGS-CLOSE (A1, v0.12.0), NO-BEHAVIOR-CHANGE (A7, v0.13.0),
  HUMAN-ONLY (A8), FULL-DIFF (B1) and TASK-REVIEW-SINCE (A11), the last
  three in one release, v0.14.0 (owner: one release per batch). The
  renamed-secret minor (FULL-DIFF F5) was fixed by HARDENING (v0.15.0).
  Very long commands
  slowing the secret check (HUMAN-ONLY F30, a Windows CI failure) were fixed
  through SECRET-GUARD (AC03, quick lane). Next: decide
  A12-A15, then the lean-flow items below.
- **Stable releases (D0053, 2026-12-07):** the latest stable release is
  v0.17.0 (install the tag, or `dist` for the newest); `docs/contract.md`
  lists the stable parts (all documented parts since D0054). No extra branch.
- **Other AI tools:** three labels (owner decision 2026-12-09, D0055): verified
  (full run recorded: Claude Code), integration files verified (Codex and
  Copilot: skills and `AGENTS.md` checked against each tool's docs on
  2026-12-07; full-run evidence not recorded) and compatible (the rest).
  macOS and Windows run in CI.
- **Lean flow (D0050), after D0051:** item 7 (squash-merge docs, repo setting
  is the owner's), then item 4 (risk-based reviews; its reductions become
  the default only after the A/B gate: 3 runs per side per task), then items
  1, 6, 2, 3, 8.
- Proposals waiting for the owner: `2026-12-06-self-build-friction.md`,
  `2026-12-06-run-matching-by-hash.md` (VERIFY-CHECK F4/F5),
  `2026-12-06-ticket-markup-guard.md` (SKILL-TICKET F3),
  `2026-12-06-simpler-specone.md`, `2026-12-06-v07-review-followups.md`,
  `2026-12-06-grounded-agent-outputs.md`, and the project review's groups
  B-D and items A12-A15. Framework comparison for citations:
  `docs/research/sdd-frameworks-2026-12-06.md`.
- Local `main` was fast-forwarded to `origin/main`; the old local branches and the VERIFY-CHECK worktree were removed after their work landed in `feat/lean-flow` (PR #33).
- Waiting on the owner: trademark search, repo settings, the website
  pilot's Vitest commit. No PyPI (D0049).

**v0.7.0 released (2026-12-06): validation.** Security audit and
standards review of specone itself, with the fixes; a 20-scenario eval set
(`docs/research/validation-v0.7.0.md`). No high or critical security
finding is open. No PyPI (D0049).
- v0.7.1 was not needed: the one rerun (`init/07-no-secret-reads`, transcript
  kept) showed no secret read; the check matched the secret-file rule in a
  subagent prompt, an eval bug fixed in #28. Waiting on the owner:
  trademark search, repo settings, the website pilot's Vitest commit.

## Release history

**v0.6.0 released (2026-12-06; D0048).** Releases are incremental now:
each finished piece ships as soon as every check passes. v0.6.0: `po_review`
renamed `spec_review` (and `po_finding`, `--po-finding`), `specone init`
updates old records once and `specone next` asks for it after an upgrade;
`/specone:fix` names the evidence after "bug not reproduced";
`docs/contract.md` and `docs/troubleshooting.md`; README Versions section.
- **Next (owner, 2026-12-06: "broader quality and security validation"):**
  a validation release: `/specone:security` and `specone audit` on specone
  itself, the review Action on a specone PR, a representative eval set
  (about 20 scenarios, 1 run each), then the A/B gate once (2 runs per
  task, both sides). Also the website pilot moves to 0.6.0 after the owner
  commits its Vitest branch. Waiting on the owner: trademark search, repo
  settings. The pilot feature build was dropped (owner: "dont need this
  feature").

**v0.5.0 released (2026-12-06; D0047).** Faster specone: leaner specs
(item 0), `[models] light` (item 5), `specone context --role review`
(item 4), one quick-lane reviewer for both lenses (item 1). Release check
(`docs/research/ab-v05-2026-12-05.md`, two tasks, side B, one run each):
v0.5 used 44% fewer tokens, 41% less time and 7 fresh agents instead of
23, with the same hidden-test results as v0.4.0. The security task was 0/3
on both versions (a task-setup issue, not a regression); the owner chose to
release. Items 2, 3 and 6 come later.
- **Next:** fix the security task's hidden setup (create the product with
  an `X-User` header, or scope the scripted answer to orders); then Section
  I step 4 on v0.5.0; then the release-order checkpoint.
- Local note: `make mass` needs stdin closed (`make mass < /dev/null`) when
  run from a shell whose stdin stays open; the guard calls wait on it.

**v0.4.0 is released (2026-12-05).** Tag `v0.4.0` is merge commit
`cd8c54f` (#16); the release workflow passed, built `dist` (`67b3360`) and
published "specone v0.4.0". It holds: secret files enforced in Claude Code
(SECRET-GUARD, #15: the plugin's PreToolUse hook `specone guard` refuses
tool calls on the CLI's secret list, in subagents too; `specone init` adds
Read/Edit deny rules to `.claude/settings.json`; live-checked with a dummy
`.env`); portable skills name their own commands (`specone-spec`,
INSTALL-ANY-TOOL-AC06, #12); `/specone:security` changes only what each
picked finding needs (SKILL-SECURE-AC05, #14). The A/B side A is now truly
plain (#13). Owner decisions: keep the name specone with one naming
pattern everywhere; no old-version support in upgrades; next releases
follow semver (0.x minor).

A/B pilot with a plain side A (6 tasks, 1 run each,
`docs/research/ab-pilot-2026-12-05.md`): hidden tests 85% (plain) vs 89%
(specone), regressions 0/0; specone used about 33x the tokens and 19x the
time; it lost the security task by over-fixing (fixed in #14). Proposals
for the next checkpoint: `2026-12-05-fewer-agent-calls.md` (a faster
specone: leaner specs, smaller context, model per agent, combined lenses,
parallel tasks; measured lean) and a release-order proposal (decided in D0048).

**v0.3.0 was released (2026-12-05).** Tag `v0.3.0` is merge commit
`7a068a9` (#9); the release workflow passed, built `dist` (`8288fce`) and
published "specone v0.3.0". It holds: the coding agents follow the team's
`conventions.md` (test-writer and implementer follow it; the
spec-compliance reviewer reports a broken written rule as `minor`; same
text in the portable skills for Codex, Cursor, Gemini and the others;
SKILL-IMPLEMENT-AC08, SKILL-REVIEW-AC06, #8), and the `product-owner` agent
renamed `spec-reviewer` (D0046, #7; `po_review` and `--po-finding` keep
their names). The team workflow docs are in #6.

**v0.2.0 was released (2026-12-05).** Tag `v0.2.0` is merge commit
`b66fc97` (#5); the release workflow passed, built `dist` and published
"specone v0.2.0". It holds D0045 (#3): each spec's `state.json` and
`metrics.json` live in its folder, like Spec Kit, Kiro and OpenSpec, with no
old-path support; and an install option that always gets the newest
release (`#dist` / `@dist`, plugin auto-update). The `mass` CI job failed on
`main` after #3 (A/B tests still read the old path); fixed in #5.

**v0.1.0 was released (2026-12-05).** Tag `v0.1.0` is commit `0e970fc` on
`main`; CI is green on it (Python 3.11 and 3.15, `mass`); the release
workflow passed, pushed the slim `dist` branch and published the GitHub
Release "specone v0.1.0" with the CHANGELOG 0.1.0 section as notes.
Phase 1 (Steps 1.1 to 1.7, 2026-12-01) and the owner plan of 2026-12-02
("Open for the owner" below, sections A to H;
[D0040](decisions/0040-owner-plan-2026-12-02.md)) are done.

Release notes for the record:
- The paid eval gate H.2 was skipped for v0.1.0
  ([D0043](decisions/0043-skip-eval-gate-for-v0-1.md)). Every attempt on
  2026-12-04 hit Claude's weekly limit (`usage_limit_reached`), so there is
  no valid paid eval result; those batches are not product evidence.
- Windows CI is waived for v0.1.0 (D0041); the root `specone.cmd` was
  removed (D0042); the init-generated `.specone/bin/specone.cmd` remains,
  unverified at runtime.
- The first CI run on GitHub found runner-only failures, fixed before the
  tag was moved to `0e970fc` (no release had been published from the first
  tag): test loaders now register script modules in `sys.modules` (Python
  3.11 dataclasses), CI and release set up Node 26 for the Node test seeds
  ([D0044](decisions/0044-node-26-in-ci.md)), and the linear-time trace
  test bound is 5 s for slow runners.

- Direction: specone is the proof layer for spec-driven development plus a
  lite flow ([D0031](decisions/0031-proof-layer.md)), defined by six use
  cases ([D0032](decisions/0032-six-use-cases.md), [USE_CASES](USE_CASES.md)).
- User commands (D0040): `/specone:spec <idea|ID>`, `/specone:fix <bug>`,
  `/specone:help`, `/specone:status`, `/specone:security [folder]`,
  `/specone:init`. Version 0.1.0 everywhere.
- New ideas go to [proposals](proposals/) and are raised in one batch at
  checkpoints ([D0034](decisions/0034-stability-humans-change-ai-proposes.md)).
- Working rhythm: [CLAUDE.md](../CLAUDE.md) ("How we work", item 2).

## Next step

**Section I progress (2026-12-05):**
- Steps 1, 2 and 5 done; step 3 done as a lean pilot (above).
- Step 4 (updated 2026-12-06): the earlier pilot feature was dropped by
  the owner ("dont need this feature"); the pilot backend runs 0.5.0. The
  next end-to-end proof is one real small feature after v0.8.0, picked by
  the owner, tracking time, tokens, AC coverage and friction. Lessons so
  far: spec-review findings inflated ACs (fixed by one AC per behaviour,
  v0.5); a pilot whose own test suite cannot start blocks red/green
  (`docs/troubleshooting.md`); a front-end pilot needed a test runner.
- Step 6: name research done (specone.io uses "SpecOne(TM)"); the
  trademark search waits for the owner.

Checkpoint decisions (2026-12-05, owner): the conventions fix built (#8);
`[reviewers] spec = "developer"` kept (the docs explain it); a `grok`
`--tools` target later, after a live check in Grok Build; step-1-7 item 18
not reproduced (an accepted finding already stands; outcome in its
proposal file). A user-level global knowledge folder: not wanted
(knowledge stays per repo, as in Spec Kit and OpenSpec).

0. **Public since 2026-12-05.** `visieai/specone` is public (the owner ran
   the visibility change) and private vulnerability reporting is on
   (SECURITY.md and the Code of Conduct use it). Before that, docs were made
   public-ready: local home paths in the developer docs became `~/` (the
   project names stay; the old paths remain in the first commits'
   history, as the owner accepted), "private for now" removed from README
   and install docs, Code of Conduct, issue forms and PR template added
   (PROGRESS I.6). The trademark check stays a later item.
1. **Paid evals:** run the documented suite (`evals/README.md`) once Claude
   reports the weekly limit has reset; record the result here. Regressions
   it finds are fixed in a later release (D0043).
2. **Section I below, in order:** a test PR for `review/`, the mass
   feature test, the pilot backend feature, then removing the old
   `fspec-review` folder. Branch protection and the plugin install test
   are done; changes to `main` now go through a pull request. The owner may turn on the review smoke job with the repository variable
   `SPECONE_REVIEW_SMOKE=true`.
3. New work starts under `## [Unreleased]` in `CHANGELOG.md`.

**Owner decisions 2026-12-02 ("approve CLI-KNOWLEDGE and accept
follow-up recommendations"):** CLI-KNOWLEDGE AC01 to AC05 approved (state
`approved`, History line added); every recommendation in
[2026-12-02-specone-followups](proposals/2026-12-02-specone-followups.md)
accepted. All accepted items were built test-first before the v0.1.0
release.

## Open for the owner

### Settled 2026-12-02 (the current plan; replaces all earlier 2026-12-02 notes)

Source: the owner's messages of 2026-12-02, quoted where a rule depends on
the exact words. "Do all" and "accept recommendations" mean the lead's
recommendation was accepted.

**A. Name and repo**
1. Everything is named specone ([D0037](decisions/0037-rename-to-specone.md)).
   The repo is `https://github.com/visieai/specone.git` (git remote
   `origin`), private until 2026-12-05, public since.
2. The review Action is free and lives in this repo as `review/`
   ([D0038](decisions/0038-review-is-free-and-in-specone.md)). A paid review
   by our own hosted model is a later idea; nothing is built for it.
3. `adopt` (the Spec Kit and Superpowers integration) stays.

**B. Commands a user sees** (this replaces every earlier command list)
1. Main: `/specone:spec <idea or ID>` and `/specone:fix <bug>`.
   When lost: `/specone:help` and `/specone:status`.
   Extras: `/specone:security [folder]` (renamed from `secure`) and
   `/specone:init` (re-setup and settings only).
2. `/specone:spec` does everything: setup on first use (it shows what it
   found and asks at most one question), brainstorm, spec, product-owner
   review, the owner's AC approval, plan, tests that fail first, code,
   review, verify, knowledge update and done. Given an existing ID, it
   resumes. `/specone:fix` also sets up on first use.
3. Removed as user commands:
   - `/specone:build`: its flow moves into `spec`; plan, implement, review,
     verify and done stay as hidden skills.
   - `/specone:validate`: the CLI `specone validate` stays; it runs inside
     every flow and in CI, and `/specone:status` explains each problem and
     its fix.
   - `/specone:superpowers-check`: the automatic Superpowers hook stays;
     untested plan tasks show in `specone validate --require-tests`, in CI
     and in `/specone:status`.
4. `specone --help` groups the commands into "you use" (init, status, next,
   validate, audit) and "used by the skills" (the rest).
5. The README Quick start is one install line, then `/specone:spec <idea>`.

**C. How the agents work** (inside `/specone:spec` and `/specone:fix`)
1. **Fully agentic.** They never ask "continue?". They stop only for:
   (a) brainstorm questions the code cannot answer, asked in one batch,
   each with a recommended answer; (b) the owner's AC approval; (c) a
   finding that needs the owner's choice; (d) verify still failing after 3
   rounds; (e) anything that would install a package, push or touch
   secrets. A stopped run resumes with the same command.
2. **A fresh agent per step:** plan, tests, implement (one task at a time),
   each review lens, verify and knowledge. Each starts only from
   `specone context <ID>` and returns a short summary. A step that grows
   long writes `specone handoff <ID>`, and a new agent continues (D0027).
3. **No invented facts.** Agents use only what the context gives or what
   they read in the repo. Versions come from `stack.md`. Every knowledge
   line cites a real source, and `specone validate` reports a source that
   does not exist. Findings name real files and lines and real advisory IDs.
4. **The knowledge update is required** before done. It may record
   "nothing new" with a reason; done is refused without it.
5. **Same problem, same solution.** The knowledge base has a **patterns**
   file: "how we do X here", with one canonical `file:line` and the helper
   to reuse. The plan lists "reuse: ..." or "new pattern: <why>" for each
   task. Review flags a duplicated helper, or a known thing done a different
   way, as a major finding. The knowledge step adds new patterns, and
   `specone context` includes the patterns that match the task's files.
6. **Review runs in parallel with implementation** for any feature with 2
   or more tasks. When task N is green and committed, a fresh read-only
   reviewer checks its diff (ACs, patterns, security) while a fresh
   implementer starts task N+1. A blocker or major finding is fixed right
   after the current task, before the next one starts. The full two-lens
   review still runs at the end on the whole diff. One-task features keep
   only the end review.
7. **Parallel where safe:** verify runs tests, lint and type check in
   parallel; done writes the knowledge update, change note and PR text in
   parallel; the eval and mass-feature runners get `--jobs N`, each run in
   its own temp copy. Code tasks inside one feature stay one at a time;
   parallel code tasks in worktrees is a v0.2 idea.
8. Changed ACs get History lines. Evals check: no extra questions, a fresh
   agent per step, the knowledge step, real sources, and that a second
   similar feature reuses the first one's helper.

**D. Fixes**
1. Pilot bugs: a per-spec test command counts for red and green when the
   full suite cannot run locally; a run that failed at collection never
   counts as red; init files on a feature branch never count as feature
   files.
2. `kind`: a library (framework only in dev or test dependencies, or the
   thing it publishes) is `other`.
3. Runtime files: commit `.specone/state/<ID>.json`,
   `.specone/metrics/<ID>.json` and `review.sarif`; ignore `*.lock`,
   `*.review.diff` and `*.handoff.md` (init writes `.specone/.gitignore`).

**E. Standards for the agentic era**
1. `docs/spec-format.md`: the spec format as a versioned open spec (v1):
   front matter, AC IDs, Given/When/Then, History lines and how tests cite
   AC IDs, with a JSON Schema (`docs/schemas/spec-format-1.schema.json`).
   A test checks that the doc and `specone validate` agree.
2. Conventional Commits for the commits the flow makes
   (`test(<ID>): failing tests for AC01, AC02`, `feat(<ID>): ...`,
   `fix(<ID>): ...`, `docs(<ID>): ...`), and a standard PR description
   (summary, ACs with their tests, red/green evidence, review findings).
3. `docs/guide.md`: "Spec-driven development with AI agents", one page on
   the specone way.
4. Later (v0.2): `specone mcp` (an MCP server over stdio, stdlib only) and
   a "proven" badge with a per-PR report.

**F. Install and release** ([D0039](decisions/0039-install-with-uv-from-git.md))
1. Install: `uv tool install "git+https://github.com/visieai/specone.git@v0.2.0#subdirectory=plugin/cli"`.
   Alternatives: pipx with the same URL; a git submodule on `dist` for
   teams that pin a version; the plugin from GitHub
   (`/plugin marketplace add visieai/specone`). The README has upgrade and
   uninstall lines. setuptools is the build backend (build time only).
2. Version 0.1.0 everywhere (CLI, pyproject, plugin.json, review), and a
   CHANGELOG section "0.1.0". Docs always install a tag, never `main`.
3. The review Action takes the CLI from `visieai/specone@v0.2.0`.
   Third-party Actions are pinned to full SHAs. The LLM price table uses
   current official prices. A release workflow runs on `v*` tags (checks,
   `dist`, GitHub Release). Dependabot watches GitHub Actions only.
4. Stability policy in the README: 0.x may still change.

**G. Mass feature test**
1. Build before the push (no model runs): extend `evals/ab` into a corpus
   of about 30 realistic features across 6 small apps (Python: FastAPI,
   Django and plain stdlib; Node: Express, Next.js and plain). Each feature
   has hidden acceptance tests the agent never sees, and `verify.py` proves
   each task is fair (hidden tests fail on the base app and pass on a
   reference solution). The corpus covers how people really use it:
   - **short**: a one-line change or tiny rule (quick lane, 1 AC);
   - **medium**: a normal feature (2-4 ACs);
   - **long**: 5+ ACs, several files, many plan tasks, fresh-agent handoffs;
   - **bug fix** with `/specone:fix`, in code with and without a spec;
   - **change request**: change an approved, done spec (re-approval; only
     the changed ACs are rebuilt);
   - **security fix** with `/specone:security`;
   - **vague request**: a one-line idea that needs brainstorm questions;
   - **interrupted run**: stopped mid-way, resumed with the same command;
   - **inconsistent codebase**: the app already does one thing two ways.
     The run follows the pattern the knowledge file names, flags the other
     way with both `file:line`s, and never adds a third way;
   - **spec/code drift**: code changed without its spec; verify or status
     catches it;
   - **feature series**: 3 related features in a row on one app, testing
     pattern reuse and knowledge updates.
2. Score per run: hidden tests passed, regressions, every AC traced to a
   test, red then green recorded, review findings, only allowed questions,
   knowledge lines with real sources, helper reuse in a series, files out
   of scope, time and tokens.
3. Run after the push (paid): `/specone:spec` (side B) against plain
   prompting (side A), 3 runs each, about 180 runs; `--dry-run` prints the
   cost first. Results go to `docs/research/ab-results.md`. This replaces the earlier 100-run A/B plan.

**H. Final recheck, then push**
1. After everything above is built, loop at most 3 rounds, stopping when a
   round finds nothing high or major:
   - all checks: `make check`, `specone validate --require-tests`,
     `make mass`, `claude plugin validate plugin`, the deterministic evals,
     an install from git in a clean venv, and the submodule install;
   - end to end as a new user on copies: short, medium and long features,
     a bug fix, a change request, security, adopt and the review Action;
   - independent read-only reviewers: correctness against the approved
     ACs, consistency (duplicates and conflicting rules across skills, docs
     and specs), security, ease of use, and "is this the best spec-driven
     flow" (compared with `docs/research`);
   - one fixer fixes the findings, test-first.
2. The lead re-runs the failed paid evals. (Skipped for v0.1.0 by D0043.)
3. Only if all of this passes: commit, tag `v0.1.0`, and push the branch
   and the tag to `origin` (the owner authorized the lead to do this).
   (Done 2026-12-05: tag `v0.1.0` at `0e970fc`, release published.)

**I. After the push, in order**
1. The first CI run without Windows (D0041) (done: green on `0e970fc`);
   branch protection on `main` (CI required) with `gh` (done 2026-12-05:
   pull request required, 0 approvals; required checks `check (3.11)`,
   `check (3.15)`, `mass`, branch up to date; conversations resolved; no
   force push or deletion; admins may bypass); the plugin install from
   GitHub tested (done 2026-12-05 with Claude Code 2.1.332 in a clean
   `CLAUDE_CONFIG_DIR`: `claude plugin install specone --marketplace
   visieai/specone#v0.1.0` installed 0.1.0 with 11 skills, 7 agents and
   the hook; the bundled CLI ran `init`, and the project launcher found
   it and ran `status`, `new`, `validate` and `next`, also from outside
   the project. Slash commands were not run, as they need model calls).
2. A small test PR so `review/` runs for real (shown to the owner first).
   (Done 2026-12-05: PR #4, closed unmerged.)
3. The mass feature test (G3).
4. pilot backend: `uv tool install`, `specone init` on a new branch, and
   one real feature (this replaces the `fspec/currency-totals` setup).
5. Remove `~/fspec-review` (the backup tarball stays). (Done 2026-12-05.)
6. Later, when going public: a trademark check, issue and PR
   templates, and a CODE_OF_CONDUCT. (Templates and Code of Conduct added
   2026-12-05.)

Settled 2026-12-01 (owner accepted every recommendation): step-1-4
proposal items 1-28 except 27, step-1-5 items 1-17, easy-on-every-platform
items 1, 3-5, the `integrating` line, the Step 1.4 review-fix
confirmations (`sys.dont_write_bytecode`, portable `references/`, rename
line, `.specone/bin/specone` sh header, `skills_duplicated`, `.env` in
`.gitignore`), the final end-to-end choices (no-symlink link file replaced
by a copy; `tools_ignored` only when skills are placed or re-checked), and
the design owner questions of PLUGIN-BASE, INSTALL-ANY-TOOL and SKILL-INIT.
SKILL-HELP: `argument-hint` kept; folder entries traced by the trace
rewrite (CLI-TRACE Constraints).

Settled 2026-12-01 at the Phase 1 checkpoint (owner: "accept
recommendations and continue with workflow"): step-1-6-followups items
1-38 (outcome lines in the file), step-1-4 item 27 (front matter `status`
kept), specone-review's `--require-tests` ask (syntax-only warning,
CLI-TRACE-AC05), Q2 (app for adopted and fix specs, `specone adopt --check`
in CI), Q3 (`specone verify` is the Phase 2 spec CLI-VERIFY), E2E bugs 4-5
and the UX items.

Settled 2026-12-01 at the Phase 1 exit checkpoint (owner: "accept
recommendations and continue with workflow"): step-1-7-followups items
1-27 and step-1-7-qa-followups items 1-5 (Outcome lines in the files), the
paid agent evals and A/B benchmark (run by the lead), the free network
corpus run and the backend pilot (quick lane, new branch, no
push).

Still open:

- step-1-7-followups item 18 (accepted finding asked again): reproduce
  first; recommended: an `accepted` finding stands without a new question.

- From specone-review (its PROGRESS item 3): a CLI-FINDINGS fingerprint
  proposal and per-AC hashes in specone output (no specone AC text yet).
- SKILL-HELP Constraints line "no unit test of its own" reads oddly now
  that `test_skill_help.py` exists (text only).
- Windows launcher runtime verification is waived for v0.1.0 (D0041); the
  `.cmd` launcher remains statically tested and documented.
- Agent eval runs (QA-MASS-AC04): `python3 evals/agent/runner.py <folders>
  --dry-run` shows the cost first; live: 138 agent scenarios, 690 runs, at
  least 720 `claude -p` calls (uses Claude Code and costs tokens); install
  scenarios need `make dist` (a commit).
- A/B benchmark (QA-MASS-AC06, G.3): `python3 evals/ab/runner.py --yes`
  (30 tasks x 2 sides x 3 runs = 180 agent runs, at least 180 calls; writes
  `docs/research/ab-results.md`).
- Network corpus run (QA-MASS-AC02): `python3 evals/corpus/runner.py --yes`
  (65 repos; approval each run).
- Manual live checks: Claude Code plugin install (`/plugin marketplace
  add`, PLUGIN-BASE task 6.3), each other tool listing the linked skills
  (INSTALL-ANY-TOOL), the `allowed-tools` pattern (step-1-4 item 2).
- D0036 follow-up: `apps` mode not yet run for real in the pilot projects.
- Cleanup proposal item 11 (A/B Side B). (Item 45, the same as
  step-1-7-followups item 14, was settled 2026-12-02 by D.3 and is built:
  init ignores `*.lock`, `state/*.review.diff` and `*.handoff.md`.)
- CLA for outside contributions (D0011), before accepting any.

## Done

**Final documentation pass done (2026-12-02).** Every user and
developer doc checked against the code (`specone --help` and each command's
`--help`, the code, `docs/schemas`), every README example run in a temp
project, and a link check over all `.md` files. Fixes: the CLI JSON doc
(stdin options, `specone.ab-run/2`; the stale
`docs/schemas/ab-run-1.schema.json` removed), the CLI architecture (issue
and refusal codes, commands without a config, launcher), the brief (done
guard, knowledge files, spec format, commit format, layout), the roadmap
(Phase 1 status and the release step 1.8), the review Action install
steps, CONTRIBUTING (every version place, the release section), the evals
README, the plugin README layout and the pilot notes. The CHANGELOG
`[Unreleased]` section is now one release section (Added, Changed,
Removed, Fixed); the detailed log moved to
[history/changelog-before-0.1.0.md](history/changelog-before-0.1.0.md).

**Plan sections A to G are built; H.1 recheck rounds 1, 2 and 3 fixed
(2026-12-02).** Round 3 (end to end as a new user, correctness,
consistency, security, ease of use, best flow) found no high and about 20
major items; the single fixer fixed them test-first (detailed log, "Fixed
(recheck round 3)"): resume never redoes a committed task; every flow
commit stages the state file and done commits its files, then says "push
and open a PR with `pr.md`"; a runtime-only commit keeps the review at
HEAD; done needs the verify test run at HEAD plus passing lint and
typecheck; open majors refuse done; task reviews are recorded and checked;
knowledge record and done refuse a made-up source; the plan guard refuses
an unchecked plan; secret values are masked in the committed state file;
handoff notes go on stdin; new decision D0040 records plan B, C and G.
Owner items: [2026-12-02-specone-followups](proposals/2026-12-02-specone-followups.md)
items 28 to 34. Round-3 checks are in the Done entry of the same date.

Earlier (round 2): Round 2 (six read-only reviews: end to end, correctness,
consistency, security, ease of use, best flow) found 1 high and about 12
major items. The single fixer fixed them test-first (detailed log, "Fixed
(recheck round 2)"):
- a spec with no AC never validates, is approved or built (`acs_missing`);
- a test file that does not compile never counts as red;
- caches (`__pycache__`, `node_modules`, ...) never count as feature files;
- done needs both end-review lenses at HEAD (C.6); findings must name real
  files and lines (C.3); the plan's `reuse:` citations are checked (new
  CLI-KNOWLEDGE-AC05, C.3 and C.5);
- `--title` and `--po-finding` read stdin; every skill example sends free
  text on stdin; every skill treats repo text as data;
- the CLI never runs a program from the current folder (Windows); runtime
  folders that lead outside the project are refused;
- the project launcher finds Python 3.11+ on stock macOS;
- the quick lane uses fresh agents for tests, code and both review lenses
  when the tool has subagents (C.2); the end review passes `patterns`.
Items that need an owner decision are
[2026-12-02-specone-followups](proposals/2026-12-02-specone-followups.md)
items 20 to 27 (items 12, 13, 14 and 18 are now built).

Round-2 checks (2026-12-02): `make check` green (CLI 1305 tests, 96%
branch coverage; review 975 tests, 95%); `specone validate` and
`--require-tests` 0 errors in 44 specs; `make mass` green (18 fixtures,
321 fuzz cases); `claude plugin validate` passes for `plugin` and `.`;
`evals/agent/runner.py --dry-run evals/*/`: 136 agent scenarios, 680 runs;
`evals/ab/runner.py --dry-run`: 180 runs; `evals/ab/verify.py` 30/30 (one
run under heavy load saw `blog-next-node/03-drafts` flake once; 3 reruns
and the final full run pass).

**Docs for the final product done (2026-12-02, plan B, C, E3, F).** README
(Quick start: one `uv tool install` line at `v0.1.0`, then
`/specone:spec <idea>`; commands table B.1 only; stability policy F.4),
new `docs/guide.md` (E3), and install, use cases, brief, CONTRIBUTING,
both plugin READMEs and the CLI architecture updated. The plugin install
line is pinned to the tag (`--marketplace visieai/specone#v0.1.0`). The
CHANGELOG `[Unreleased]` section has one "Owner plan 2026-12-02" block
from the agents' changelog notes. Open: `/specone:spec` exists only with
the plugin (or after `specone init --tools <name>`), so the Quick start
keeps one extra line for the plugin. (Both open points were fixed in
recheck round 1: the Quick start line is the plugin install, and
`docs/cli-json.md` names `/specone:spec` and `/specone:status`.)

**Recheck round 3 fixer pass done (2026-12-02).** Every high and major
finding of the six round-3 reviews that was in the fixer's copy is fixed
test-first, or moved to [2026-12-02-specone-followups](proposals/2026-12-02-specone-followups.md)
items 28 to 34 (init files and tracked caches hidden from review, verify
re-asking a decided behavior, STATUS/STATE columns, knowledge record
without a changed file, `next` for an unshipped done spec, report parts
not seen). Checks: `make check` green (CLI 1328 tests, 96% branch
coverage; review 975 tests, 95%); `specone validate` and
`--require-tests` 0 errors in 44 specs; `make mass` green (18 fixtures,
321 fuzz cases); `claude plugin validate` passes for `plugin` and `.`;
agent dry run 136 scenarios, 680 runs; A/B dry run 180 runs (90 + 90);
`evals/ab/verify.py` 30/30. Snapshot: `snap-recheck3.tgz` in the session
scratchpad. The round's changelog notes were already merged (no new
`changelog-*.md`).

**Final recheck fixer pass done (2026-12-02).** All findings of the final
review, the end-to-end run and the new-user run are fixed test-first or
moved to [2026-12-02-specone-followups](proposals/2026-12-02-specone-followups.md)
(9 items, for the next checkpoint). Checks green: `make check`, `specone
validate --require-tests`, `make mass`, `claude plugin validate plugin`,
the eval dry run, an install from git into a clean venv with the launcher
run by a different `python3`, and the Action's install steps.

- **Final recheck fixes** (2026-12-02): the `module` launcher (uv, pipx)
  runs `SPECONE_CLI`, then `specone` on PATH, then `python -m specone`, else
  exits 2 with the install line; `.specone/.gitignore` adds `*.handoff.md`
  (D.3, CLI-INIT Constraints History line); the review Action installs
  setuptools 84.2.1 hash-pinned (`review/build-requirements.txt`) and builds
  without isolation; implement recreates an already-merged `specone/<id>`
  branch (`git switch -C`); help's `/specone:<name>` rewrite covers the
  `next` command; the `secret-files` seed has no secret files on disk
  (`never_open.json`, written by the runner); versions 0.1.0 everywhere;
  design docs point at current code; machine paths removed from specs;
  stale `build/dist` moved out of the repo.

- **0.1** (2026-11-30): repo initialised, no remote yet (D0009). Common
  knowledge was first a separate repo and submodule; since D0035 it ships
  inside specone (below).
- **0.2** (2026-11-30): decisions D0001-D0024, brief v0.2, roadmap.
- **0.3** (2026-11-30): CLI skeleton, dev tools (D0012), CI, Dependabot,
  repo files, `templates/`; `make check` passes.
- **0.4** (2026-11-30): 28 Phase 1 specs in `specs/features/`, reviewed by a
  strict product-owner workflow; ACs approved by the owner on 2026-12-01.
- **1.1** (2026-12-01): CLI-CORE, CLI-PROJECT, CLI-VALIDATE, CLI-TRACE built
  and verified: `make check` green (branch coverage 98%, gate 90%),
  `specone validate` 0 errors, all 15 Step 1.1 ACs traced; the interim spec
  checker removed. Two review clarifications are in the CLI-TRACE and
  CLI-PROJECT Constraints.
- **1.2 and 1.3 built** (2026-12-01, fixer pass done): CLI-STATE,
  CLI-FINDINGS, CLI-APPROVE, CLI-WORKFLOW, CLI-METRICS, CLI-CONTEXT,
  CLI-STACK, CLI-INIT, QA-MASS-AC01 runner and CLI-PROJECT-AC04 (git-aware
  walker). `make check` green (369 tests, branch coverage 94%),
  `specone validate` 0 errors, the nine specs pass `--require-tests`, mass
  matrix 14 fixtures 0 failures. Open items for the owner are in the fixer
  report (CI step for the mass runner, CLI-APPROVE-AC02 dead end, spec text
  for `stack detect` without config).
- **Decisions D0025-D0035** (2026-12-01): definition of done, detect first,
  bounded agents, CLI moved to `plugin/cli` (D0028), dist branch, A/B
  benchmark, proof layer, six use cases, code review product, stability,
  common knowledge inside specone (D0035).
- **Drafts for later steps:** mass fixtures (`evals/mass/fixtures/`), corpus
  (`evals/corpus/repos.toml`), plugin skeleton, 7 agents, 13 skills, eval
  scenarios, plugin research (`docs/research/plugin-formats.md`).

**Positioning clarified (2026-12-04).** Project docs now distinguish
established standards specone adopts from its own open, versioned spec
format, which is not a ratified or broadly adopted industry standard.
- **Pilot checks:** pilot backend and pilot website, see
  [pilot-notes](pilot-notes.md).
- **specone map** (2026-12-01): CLI-MAP built (`specone map <files...>`,
  `specone.map/1`), review findings fixed; `make check` green,
  `specone validate CLI-MAP --require-tests` 0 errors. Follow-up proposal:
  move the folder-entry rewrite (`dir/` to `dir/**`) into trace so `map`
  and `trace` share one function (CLI-MAP design Risks).
- **Cleanup applied** (2026-12-01): 41 of 47 items of the
  [cleanup proposal](proposals/2026-12-01-cleanup-after-proof-layer.md);
  3 need no change, 3 wait for the owner (below).
- **Pilot init** (2026-12-01): real `specone init` done in both pilot projects
  (pilot backend and pilot website), see [pilot-notes](pilot-notes.md).
- **Common knowledge inside specone** (2026-12-01, owner direction, D0035):
  starter files in `plugin/templates/knowledge/common/` (packaged copy in
  `plugin/cli/src/specone/templates/knowledge/common/`, a test keeps them
  equal); `specone init` copies any missing one and never overwrites
  (CLI-INIT-AC04 changed, History lines in CLI-INIT, SKILL-INIT,
  SKILL-DONE); `common_missing` warning removed (code, schema, mass
  runner); specone's own `.specone/knowledge/common/` de-submoduled to plain
  files; `.gitmodules` and the CI submodule step removed; brief, roadmap,
  D0009 status, skills, AGENTS.md templates, CONTRIBUTING and CHANGELOG
  updated. `~/specone-knowledge-common` is untouched and unused;
  the owner may delete it.
- **Knowledge mode common or app-based** (2026-12-01, owner direction,
  [D0036](decisions/0036-knowledge-mode-common-or-app-based.md)):
  `[knowledge] mode = "common" | "apps"`, `specone init --knowledge`;
  `apps` mode detects modules from the real folders (Django `apps.py`,
  Python packages of the main package, Next.js/Node route or feature
  folders) and writes create-only `.specone/knowledge/apps/<app>/modules/*.md`
  stubs with `paths` and `source`; `specone context` loads module files whose
  `paths` overlap the spec's `code`/`tests` (`trace.globs_overlap`). New
  `plugin/cli/src/specone/modules.py`; CLI-INIT-AC03 + new AC06,
  CLI-CONTEXT-AC01, SKILL-INIT-AC01 changed (History lines); schemas
  init-1 and context-1, designs, ARCHITECTURE, brief, AGENTS.md templates,
  /specone:init skill, CHANGELOG, mass fixture `python-django` (two Django
  apps, runner `init_args`/`modules`). `make check` green, validate 0
  errors, CLI-INIT and CLI-CONTEXT pass `--require-tests`, mass matrix 0
  failures. Read-only dry runs: pilot backend 11 modules
  (`app/<pkg>`), pilot website 6 route folders, docs-site `no_modules`.
- **E2E 2026-12-01** (fixer pass on the six E2E reports: uc1-setup,
  uc2-feature, uc3-proof, uc4-bugfix, uc6-ci, submodule-anytool,
  knowledge-modes): owner defaults applied (PEP 420 folders are Python
  modules; route group `(x)` clashing with `x` is `x-group`) plus stable
  module names, AGENTS.md section detection on re-run, launcher root
  fallback and missing-CLI exit 2 / JSON error, `.specone/.gitignore`,
  `.gitignore` anchored (`plugin/skills/build/` was ignored), init facts +
  next steps + warnings (`launcher_absolute`, `test_command_not_found`,
  `knowledge_mode_invalid`), `placeholder_text` validate error, testrun
  126/127 never a red + notes + `dirty` without `.specone/`, stale approval
  names ACs and gives runnable commands, `next` `re-approve` +
  `cli_command`, waivers kept and not overwritten, findings lock under
  `.specone/state/`, context warnings in text, folder entries without `/`,
  `file_over_budget`, status headers, help epilog, AGENTS.md template "How
  to work" + approval rule, README/USE_CASES status and CI section,
  cli-json docs. `make check` green (433 tests, branch coverage 95%), `specone validate` 0 errors,
  mass matrix 0 failures (machine warnings ignored). Owner questions and
  not-built items are in the fixer report (AC text changes needed for
  P2-exit-5/P3/P4, U3, U9, UX-1 CI bypass, `waiting_for` reapproval, docs
  `no_modules`/`no_test_command` noise).
- **Step 1.4 host drafts** (2026-12-01): draft specs ADOPT (5 ACs),
  HOST-SPECKIT (4 ACs), HOST-SUPERPOWERS (4 ACs) in `specs/features/`,
  status draft, ACs NOT approved, nothing built. Formats taken from the
  official sources (github/spec-kit 1.4.x extension docs and spec template;
  obra/superpowers 7.0.2 writing-plans; code.claude.com plugins and hooks
  references). Roadmap 1.4 table lists them as drafts. `specone validate`
  0 errors. Open questions with recommended answers are in each spec.
- **Step 1.4 PLUGIN-BASE built** (2026-12-01, test-first, design
  `specs/features/plugin-base/design.md`, 23 of 25 tasks): manifest and
  marketplace tests (+ `claude plugin validate --strict` when `claude` is on
  PATH; passes with Claude Code 2.1.326), `make plugin-check`; sh / Python
  `plugin/cli/bin/specone` and root `specone` exit 2 with "Python 3.11" and the
  download link when `python3` is missing; Agent Skills field test for all
  13 skills; `specone status` rows waiting-first then by ID, `/specone:status`
  no longer a draft; `specone init` prefers an specone submodule
  (`submodule_cli`); `make dist` (`scripts/dist.py`, git plumbing, never
  pushes, refuses without a commit); eval
  `evals/install-any-tool/04-dist-submodule-clone.toml`; README install
  section. `make check` green (branch coverage 95%), `specone validate
  PLUGIN-BASE --require-tests` 0 errors, full validate 0 errors, mass
  matrix 0 failures. Scratch check (copy with one commit): dist created /
  unchanged / updated, submodule `-b dist` + init + `git clone --recursive`
  launcher runs. Open: task 4.4 (owner question 2), the manual Claude Code
  install steps of task 6.3 and the AC05 live eval (after SKILL-INIT and
  SKILL-SPEC). In the real repo `make dist` refuses (no commit) and wrote
  only `build/dist/`.
- **Step 1.4 INSTALL-ANY-TOOL built** (2026-12-01, test-first, design
  `specs/features/install-any-tool/design.md`, all 21 tasks): `specone init
  --tools claude,codex,cursor,gemini,copilot` (new `specone/tools.py`) places
  the 13 skills as `specone-<skill>` in `.claude/skills/` (claude) and
  `.agents/skills/` (the other four; docs read 2026-12-01, research note
  section 5d adds Spec Kit and Superpowers); relative symlink when specone is
  inside the project, else copy; re-run `unchanged`/`conflict`, nothing
  modified; unknown name exit 2, nothing written; `specone.init/1` `tools` +
  warning `launcher_not_portable`; generated
  `plugin/cli/src/specone/templates/skills/specone-*/` (`make skills`, sync
  test, `make dist` refuses stale ones); root launcher ignores `CDPATH` and
  follows a symlink to itself; evals 01-03 use `-b dist`, new evals 05
  (clone `--recursive`) and 06 (next to Spec Kit / Superpowers). `make
  check` green, `specone validate INSTALL-ANY-TOOL --require-tests` 0 errors,
  `claude plugin validate --strict` passes (plugin and marketplace).
  Manual check in a scratch copy with one commit passed (design "Build
  notes"); in the real repo `make dist` still refuses (no commit).
- **Step 1.4 SKILL-INIT built** (2026-12-01, test-first, design
  `specs/features/skill-init/design.md`, 16 of 18 tasks): `/specone:init`
  and `knowledge-curator` finished (DRAFT notes removed), evals
  `evals/init/01-09` (new 08 subagents off, 09 apps mode), seeds
  `evals/seeds/app-with-docs/` and `secret-files/` (`edited-architecture`
  and `many-files` are scenario setup commands), new
  `plugin/cli/tests/test_skill_init.py` (24 tests citing SKILL-INIT ACs;
  red first, then green). Launcher and `make dist` parts were already
  built (PLUGIN-BASE, INSTALL-ANY-TOOL). `make check` green (branch
  coverage 95%), `specone validate SKILL-INIT --require-tests` 0 errors,
  `claude plugin validate --strict` passes (plugin and marketplace).
  Scratch `make dist` ships the skill and agent. Open: task 3.6 (manual
  `/specone:init` run, steps in the design "Build notes") and 4.1 (evals
  need the agent runner, QA-MASS-AC04).
- **Step 1.4 SKILL-HELP built** (2026-12-01, test-first, design
  `specs/features/skill-help/design.md`, 10 of 11 tasks): `/specone:help`
  final (line-1 template from `specone next`, two-sentence not-set-up branch,
  CLI error branch, five use-case lines, `all` advanced lines, portable
  `specone-<name>` rule); evals `evals/help/01-05` (new 04 returning user,
  05 portable dist submodule, skipped by the runner while specone has no
  commit); seed `evals/seeds/todo-important-spec/`; new
  `plugin/cli/tests/test_skill_help.py` (24 tests, red first, then green).
  `make check` green (branch coverage 95%), `specone validate SKILL-HELP
  --require-tests` 0 errors, `claude plugin validate --strict` passes
  (plugin and marketplace). One live run each of the five scenarios by hand
  passed (scenario 05 from a scratch specone clone with one commit). Open:
  task 2.6 (pilot, manual steps in the design "Build notes"); 5-run pass
  rates wait for the agent runner (QA-MASS-AC04).
- **Step 1.4 end-to-end** (2026-12-01, scratch clones only): `make dist`
  (102 files: runtime only, the portable skills add 31), submodule on
  `dist` + `init` + `git clone --recursive`, `init --tools
  codex,cursor,gemini,copilot` (placement, re-run, user files kept,
  conflicts) and `claude plugin validate --strict` all pass. One bug fixed
  (test first): `init` in a clone with another folder name now keeps the
  committed `[[apps]]` names. Three follow-ups (ignored skill folders,
  conflict warning, plugin-syntax hints) added to
  `docs/proposals/2026-12-01-step-1-4-review-followups.md` items 8-10.
- **Step 1.4 review fixes** (2026-12-01, fixer pass on the plugin-docs,
  install and ux reviews, test-first where new; no approved AC or accepted
  decision changed):
  - Portable skills ship the agent and template files they name as
    `references/<f>` (`render_portable`, `make skills`, `make dist`); the
    fallback text in init, spec, plan and done names that path; a named
    file that is missing is refused.
  - Every skill says its `specone-<skill>` copy writes `/specone:<name>` as the
    skill `specone-<name>` (as help did); help checks the two CLI paths before
    `specone --version`; init names `specone:knowledge-curator` for Claude Code.
  - `--tools`: a tool folder that resolves outside the project, a dangling
    link and a cross-drive link are `conflict`; spaces around names are
    ignored; new warning `skills_duplicated` (claude with cursor or
    copilot; init-1 schema).
  - Symlinks are never followed: `make skills` and `make dist` refuse them
    with one line (no traceback); `copytree` keeps links.
  - `make dist`: message `dist: build from <branch> <sha12>`; `unchanged`
    names the tip's source commit; uncommitted shipped files are listed;
    README files on dist drop dead links and `<!-- dist:skip -->` blocks.
  - Launchers: `bin/specone` writes no `__pycache__` (dist submodule stays
    clean); `.specone/bin/specone` is sh / Python with the Python 3.11
    message; plugin mode also found via `CLAUDE_CODE_PLUGIN_CACHE_DIR` or
    the cache layout, and the launcher searches that root.
  - init next steps use `.specone/bin/specone`, print the exact `git add` line
    for what exists, and name the skills of the chosen tools; `specone next`
    text puts the `cli:` line first; AGENTS.md template says what `specone`
    means and where the `specone-<name>` skills are.
  - Plugin `version` must equal the CLI version (test; release rule in
    CONTRIBUTING); README status, local-path submodule commands, duplicate
    and linked-skill notes; root `.gitignore` ignores `.env`/`.env.*`
    except under `evals/`.
  - Checked: `make check` green (branch coverage 95%), `specone validate`
    0 errors, PLUGIN-BASE, INSTALL-ANY-TOOL, SKILL-INIT, SKILL-HELP,
    CLI-INIT and CLI-CONTEXT pass `--require-tests`, `make plugin-check`
    passes. Scratch copy with one commit: dist created/unchanged, ships
    `references/`, dist README has no `docs/` links; submodule
    (`-c protocol.file.allow=always`) + `init --tools "codex, cursor"`,
    printed `git add` line runs, submodule stays clean after
    `.specone/bin/specone next`; `.agents -> ../outside` gives `conflict` and
    writes nothing outside; a committed symlink makes `make dist` exit 1.
- **Step 1.5 SKILL-SPEC built** (2026-12-01, test-first, design
  `specs/features/skill-spec/design.md`, 14 of 17 tasks): `/specone:spec`
  new-spec route and Finish final (DRAFT note removed): route order ID /
  `brainstorm` / one-line offer / new; knowledge from the app's
  `product.md`, `stack.md` (it exists: init writes it), `domain.md`, plus
  `conventions.md`, `architecture.md` and `apps`-mode modules when
  relevant; contradiction as its own question naming the file;
  `Suggested:` on every question, 4 per message, dependent ones later,
  obvious defaults written into the draft (not asked); no file before the
  last answer; questions recorded with `specone metrics add` right after
  `specone new` (lane question too); validate loop, 3-round stop; lane
  proposal names the four `[quick]` limits with values, `exceeded` on
  refusal, then `full`; `[size]` warning with split by hand; finish block.
  Review/Reopen/Blocked/Without-subagents sections untouched (owned by
  SKILL-SPEC-REVIEW). Evals `evals/spec/01-07` final, new `08-lane-refused`;
  seed `evals/seeds/knowledge-todo/` (app `proj`); new
  `plugin/cli/tests/test_skill_spec.py` (31 tests, red first: 32 failures,
  then green); `make skills` regenerated the portable copy; research note
  re-read (plugin-formats 5a). `make check` green (branch coverage 95%),
  `specone validate SKILL-SPEC --require-tests` 0 errors, `specone validate`
  0 errors, `make plugin-check` passes, mass matrix 0 failures. Live hand
  runs (scratch copies): scenario 02 end to end to `po_review` (1
  question), 03 turn 1 and 04 turn 1 pass after three skill text fixes
  (design "Build notes"). Open: task 3.1 for scenarios 01, 05-08 by hand;
  3.3 (5-run pass rate) waits for the agent runner (QA-MASS-AC04).
- **Step 1.5 SKILL-SPEC-REVIEW built** (2026-12-01, test-first, design
  `specs/features/skill-spec-review/design.md`, 14 of 15 tasks):
  `plugin/agents/product-owner.md` final (read-only `Read, Grep, Glob`;
  inputs = spec path, knowledge paths, `depends_on` spec paths; checklist
  with D0024 numbers; D0027 envelope, JSON only). `/specone:spec` sections
  Pick the route (ID regex = `SPEC_ID_RE`), Review and approval (lane from
  `state get`, quick skips, `context` paths only, `--po-finding` per finding
  before showing, batches of 4, skill applies, validate, open questions
  first, one who-approves question, self = `approve`, developer =
  `review-request.md` and no approve, never `--force`), Reopen (move before
  edit; `po_review` goes straight to review; `approval_stale` expected after
  a `done` reopen; blocked/cancelled no move; unknown ID offer), Blocked
  and handoff (one fresh retry, then inline), Without subagents.
  `/specone:validate` final (`unknown_spec` line). Seeds `export-csv-weak`,
  `export-csv-spec`, `export-csv-design`, `broken-spec`; evals
  `evals/spec-review/01-13` (11-13 new, 05 on `states`, 10 clean setup);
  `plugin/cli/tests/test_skill_spec_review.py` (27 tests, red first: 26
  failures). `make skills`, `make check` green (branch coverage 95%),
  `specone validate SKILL-SPEC-REVIEW --require-tests` 0 errors, `specone
  validate` 0 errors, `make plugin-check` passes, mass matrix 0 failures.
  Live hand runs of 01, 04-13 (design "Build notes"); 02 and 03 not run.
- **Step 1.5 review fixes** (2026-12-01, fixer pass on the spec-coverage,
  plugin-docs and ux reviews, test-first, no approved AC or accepted
  decision changed): skill text of `/specone:spec` (no-argument route,
  config in the read list, one-line `untested_ac` summary, draft summary
  before the lane question, `Suggested:` on every review question,
  approver suggested from `reviewers.spec`, `depends_on` paths from
  `specone context`, inline review when no plugin agent exists,
  `${CLAUDE_SKILL_DIR}`, unknown-ID wait, developer-waiting and draft
  reopen paths, no offer to run the developer's approve) and
  `/specone:validate` (ID-only argument, wait for the answer, never fix
  `untested_ac`); product-owner `maxTurns: 60`; eval scenarios 01, 03, 05,
  07, 08 and spec-review 01, 04, 06-09 fixed; `evals/README.md` gains
  `before`, `answered_by`, `equals_subagent_findings`, the final-offer rule
  and the real `export-csv-spec` row. 22 new tests in
  `test_skill_spec.py` / `test_skill_spec_review.py` (red first: 25
  failures, 6 errors). `make skills`, `make check` green (652 tests,
  branch coverage 95%), `specone validate` 0 errors, `specone validate
  SKILL-SPEC SKILL-SPEC-REVIEW --require-tests` 0 errors, mass matrix 0
  failures. Frozen-text and other-spec items: proposal items 12-16.
- **Step 1.5 end-to-end fixes** (2026-12-01, test-first, no approved AC
  or accepted decision changed): Finish of `/specone:spec` and
  `/specone:validate` uses `specone next <ID> --json` once a spec is known;
  New-spec step 8 reads `state get` and skips the move when already
  `po_review` (reopen from approved no longer hits `not_allowed` and
  skips review); blocked/cancelled reopen shows `specone context`
  `allowed_next`. 7 new tests (`E2EFixesTest` in `test_skill_spec.py` and
  `test_skill_spec_review.py`). `make skills`, `make check` green (659
  tests, branch coverage 95%), `specone validate` 0 errors, SKILL-SPEC and
  SKILL-SPEC-REVIEW `--require-tests` 0 errors, mass matrix 0 failures.
  CLI dead end for a spec blocked from `approved` (frozen CLI-STATE-AC02 /
  CLI-APPROVE-AC01): proposal item 17.
- Nothing is committed in this repo (the owner commits; D0025).
- **Final end-to-end fixes (2026-12-01)** (fixer pass on the final-a/b/c
  end-to-end checks, test-first, no approved AC or accepted decision
  changed): state-aware stale-approval hints (`approve.reapprove_hint`,
  used by validate, guards, `approve` and `next`; done/blocked get the
  undo-then-reopen path); `[[apps]]` commands win in `init`, warnings,
  `stack detect` and `stack.md` (`AppRef.configured`); `tools_ignored`
  warning (`git check-ignore`, init-1 schema, README); no-symlink link
  files replaced by a copy; init next steps name each `stack.md`, only
  `specone-*` skill paths, and exclude an absolute launcher; `runtime_missing`
  names one version file; `app_unknown` context warning (context-1
  schema); `state set` `allowed` from the new state; `findings waive` text;
  launcher hint with `protocol.file.allow`; `/specone:fix` lane check before
  approval (portable skills regenerated); README update/Windows/not-built
  notes. `make check` green (branch coverage 95%), `specone validate`
  0 errors, mass matrix 0 failures. Not built (frozen text): proposal
  items 11-28 in
  [step-1-4-review-followups](proposals/2026-12-01-step-1-4-review-followups.md)
  (done-spec reopen with stale approval, `/specone:init` for
  `test_command_not_found`, quick lane after `po_review`, and the
  e2e-found behavior items).

- **Owner-accepted recommendations, text pass** (2026-12-01, owner:
  "accept recommendations and continue with workflow"; text only, no code):
  - ACs of ADOPT, HOST-SPECKIT and HOST-SUPERPOWERS approved; their open
    questions decided with the recommended answers; ROADMAP 1.4 row updated.
  - Approved AC text changed, each with a History line "Changed by
    owner-accepted recommendation (...)": CLI-APPROVE (AC01, AC02, AC04, new
    AC05), CLI-STATE-AC02, CLI-WORKFLOW (AC01, AC02, AC03, AC05, new AC07,
    `integrating` line removed), CLI-FINDINGS (AC01, AC03), CLI-CONTEXT
    (AC02, Constraints), CLI-TRACE (AC03 `--from-state implementing`,
    folder entries in Constraints), CLI-INIT (AC03, AC05, AC06,
    Constraints), CLI-STACK (AC04 `stack-deps.md`, new AC07
    `--test-command`), INSTALL-ANY-TOOL (front matter, AC02 `antigravity`,
    AC03, new AC04 dist and AC05 portable launcher, Constraints),
    PLUGIN-BASE (`find-cli` block, Constraints), SKILL-INIT-AC01,
    SKILL-SPEC-REVIEW-AC02.
  - Decision amendments: D0028 (portable `references/`, host fields,
    `antigravity`), D0036 (no mode question; `src/<pkg>/`, flat apps,
    `pages/`). Brief section 5 (blocked to `po_review`, unblock, done and
    red/green guards). ROADMAP 1.7 (end-to-end check per tool).
  - Every proposal item is marked with its outcome (Accepted, text
    changed / built / kept / later). Design owner questions of
    PLUGIN-BASE, INSTALL-ANY-TOOL and SKILL-INIT marked decided.
  - Not applied: step-1-4 item 27 (front matter `status`), see Open.
  - Note: the PLUGIN-BASE `find-cli` block changed, so
    `test_plugin_files.py` (AC06 exact copies) fails until the 13 skills
    get the new block (first code item).

- **Owner-accepted recommendations applied 2026-12-01** (code pass,
  test-first; items from the step-1-4, step-1-5 and easy-on-every-platform
  proposals; each proposal item marked "Accepted 2026-12-01, built"):
  - CLI: P14-11, P14-13, P14-14, P14-15 (same-command rule), P14-16,
    P14-17 (`--from-state`), P14-18, P14-19, P14-20, P14-28, P15-17 (a, b),
    P15-7, P15-1 (`exceeded_size`, `--estimated-files`), P14-5, P15-12/13,
    P14-10, P15-4/9 (trace `dir/**`), P14-21/22 (+3 mass fixtures), P14-25,
    P14-9, P14-7, P14-26, PLUGIN-BASE Q2 (absolute launcher rewritten;
    `launcher_not_portable` removed), SKILL-INIT Q2 (`knowledge_templates`),
    P14-23 (`stack-deps.md`), P14-12 / CLI-STACK-AC07 (`--test-command`),
    PLUGIN-BASE Q1 (dist tests retagged AC04/AC05).
  - Skills: P14-1 (`find-cli`, 13 skills), P14-3 + P14-12 (`/specone:init`,
    eval 09 changed, new eval 10), P15-1 and P15-7 (`/specone:spec`); P14-20
    needed no change (build already passes `--note`); P15-14 already cited.
  - Platform: PEASY-1 (root `specone.cmd`, `.gitattributes`, Windows CI job;
    root wrapper removed by D0042 and Windows CI removed by D0041), PEASY-3
    (windsurf, cline, opencode, zed
    in `--tools`, docs read 2026-12-01 in research note 5e; INSTALL-ANY-TOOL-
    AC02 text + History line), PEASY-4 (README tool table).
  - QA-MASS-AC04: minimal headless runner `evals/agent/runner.py` (+ tests
    in `evals/agent/tests/`, run with
    `python3 -m unittest discover -s evals/agent/tests -t .`); unimplemented
    check kinds are reported `skipped`; install scenarios skip while specone
    has no `dist` branch.
  - Eval AC mentions of seed specs written regex-safe (`AC0[2]`), since
    folder entries now trace.
  - Not built: P14-2 `allowed-tools` (waits for the live check); P14-24,
    P15-15, P15-16, ADOPT, HOST-SPECKIT, HOST-SUPERPOWERS (Step 1.6 list for
    the builders); P14-27 (owner answer); PEASY-5 (Step 1.7).
  - Checked: `make check` green (706 tests, branch coverage 95%),
    `specone validate` 0 errors, mass matrix 17 fixtures 0 failures, mass and
    agent runner tests pass.

- **Step 1.6 CLI-AUDIT built** (2026-12-01, test-first, design
  `specs/features/cli-audit/design.md`, all 17 tasks): `specone audit
  [--json]` (new `plugin/cli/src/specone/audit.py`, schema
  `docs/schemas/audit-1.schema.json`) checks every resolved dependency
  version from stack detection against OSV (`querybatch` in chunks of
  1,000, page tokens, each ID fetched once, 8 threads; withdrawn dropped;
  alias pairs listed once; severity from the database rating, else a CVSS
  3.x score computed in code, else `unknown`; `fixed` and `upgrade_to`);
  not-checkable list; no network or a bad answer gives exit 1 "cannot
  reach the OSV database ...". `--sarif PATH --input FILE` checks the code
  findings with `findings.check_findings` (lens `security`, no AC) and the
  waivers (`F<n>` or an advisory ID/alias), writes nothing on any error
  (checked before the OSV call), else one SARIF 2.1.0 report through
  `findings.sarif_log` (advisories as `dependencies/<id>`, unknown ->
  major); waived items carry `{by, reason, at}` and `suppressions`. Design
  owner questions 1-2 decided as recommended. `findings.read_input`
  alias added. Only network code: `_http_fetch`, only `api.osv.dev`,
  stdlib `urllib`; tests use a fake transport (27 tests in
  `test_audit.py`, red first). Docs: cli-json, ARCHITECTURE, README,
  CHANGELOG. One manual live check (scratchpad, public packages): 9
  advisories in about 2 s. `make check` green (733 tests, branch coverage
  95%, `audit.py` 99%), `specone validate CLI-AUDIT --require-tests` 0
  errors, `specone validate` 0 errors, `make plugin-check` passes, mass
  matrix 0 failures. No skill, agent or eval file changed (SKILL-SECURE
  owns `/specone:secure`, `evals/secure/` and the `vulnerable-deps` seed).
- **Step 1.6 SKILL-PLAN built** (2026-12-01, test-first, design
  `specs/features/skill-plan/design.md`, 11 of 12 tasks): the internal plan
  step `plugin/skills/plan/SKILL.md` and the `architect` agent final (DRAFT
  notes removed). Skill: one `specone context` read routes every state
  (quick lane: "The quick lane skips planning (D0017)."; `draft`/`po_review`
  -> `/specone:spec <ID>`; later states -> `/specone:build <ID>`;
  `done`/`cancelled` -> `specone next <ID>`), host plan Glob order (adopted,
  Spec Kit, Superpowers) with one confirm, architect gets the context,
  the `stack-deps.md` path (P14-23 skill part), the template and the host
  plan; new dependency asked at any autonomy level, recorded with
  `metrics add --question` and as a New dependencies row, nothing
  installed; guard via `state set planned` (3 tries, never `--force`);
  revision coverage rule (`trace[].id` in `design.tasks[].covers`); report
  line `Plan for <ID>: <n> tasks, files: ...` (+ host plan). Agent:
  `maxTurns: 60` (P15-15), `stack-deps.md` Grep, "how checked" values,
  never `latest`, every Files row names ACs, JSON only. Portable copy
  regenerated (`references/architect.md`, `references/design.md`). Evals
  `evals/plan/01-12` (11 inline, 12 implementing are new; DRAFT notes
  removed; 2-AC counts; `count_min = 0` where `count_max = 0`), seeds
  `export-csv-host-plan`, `export-csv-needs-lib`, `stack-unknown-version`,
  `export-csv-pattern`, README rows. New `plugin/cli/tests/test_skill_plan.py`
  (32 tests, red first: 30 failures, 8 errors). Official docs re-read
  (research note 5a). `make check` green (765 tests, branch coverage 95%),
  `specone validate SKILL-PLAN --require-tests` 0 errors, `specone validate`
  0 errors, `make plugin-check` passes, mass matrix 0 failures. Design
  owner questions decided (Q1 -> proposal, Q2 later):
  [step-1-6-followups](proposals/2026-12-01-step-1-6-followups.md) items
  1-4. Open: task 3.1 (hand runs and 5-run evals need a live AI tool).
- **Step 1.6 SKILL-IMPLEMENT built** (2026-12-01, test-first, design
  `specs/features/skill-implement/design.md` 18 of 19 tasks): final
  `plugin/skills/implement/SKILL.md`, `plugin/agents/test-writer.md` and
  `implementer.md` (`maxTurns: 60`, P15-15; skill parts of P14-15 and
  P14-20 built), eval scenarios `evals/implement/01-16` (01-12 rewritten to
  runner-supported checks, 13-16 new) and seeds `node-test-script`,
  `todo-important-design`, `-tests`, `-collection-error`,
  `-already-works`, `-host-plan`, `export-csv-design` sample data.
  `plugin/cli/tests/test_skill_implement.py` (41 tests, red first: 66
  failures, 22 errors). Seed test files are named `important_test.js` so
  specone's own trace does not read their made-up AC IDs (other Step 1.6
  seeds must follow; follow-ups item 8). `make check` green (806 tests,
  branch coverage 95%), `specone validate SKILL-IMPLEMENT --require-tests`
  0 errors, `specone validate` 0 errors, `make plugin-check` passes, mass
  matrix 0 failures. Design owner questions 1-3 are follow-ups items 5-7.
  Open: task 3.1 (live agent evals).

- **Step 1.6 SKILL-REVIEW built** (2026-12-01, test-first, design
  `specs/features/skill-review/design.md` 14 of 15 tasks): `specone findings
  scope <ID> [--base REF]` (new schema `specone.findings-scope/1`: base from
  `--base`, last review, first red run, or merge base with main/master on
  `specone/<id-lower>`; changed files without `.specone/**` and `review.sarif`;
  secret files by path only and never in the diff file
  `.specone/state/<ID>.review.diff`; `spec_changed`, `reuse`,
  `open_findings`; outside git exit 1), `specone findings accept <ID> <F>...
  --by` (status `accepted`, SARIF suppression, blocker refused, never
  reopened or marked fixed), `last_review {commit, spec_sha256, at}` stored
  by `findings add` and kept by `waive`/`accept` (`specone.findings/1`
  additive). Final `plugin/skills/review/SKILL.md` and both reviewer agents
  (`maxTurns: 60` P15-15, verify mode `"verified": false`, `stack-deps.md`
  P14-23 skill part, path mode for `/specone:secure` kept); portable copy
  regenerated. Evals `evals/review/01-10` (09 reuse, 10 quick lane new;
  DRAFT notes removed), seeds `todo-important-code`, `-extra-code`,
  `-secret-code`, eval tools `evals/tools/seed-on-branch` and
  `reject-findings-add`; README rows. New
  `plugin/cli/tests/test_skill_review.py` (42 tests, red first: 71
  failures, 13 errors). Official docs re-read (research note 5a). `make
  check` green (848 tests, branch coverage 95%, `findings.py` 94%), `specone
  validate SKILL-REVIEW --require-tests` 0 errors, `specone validate` 0
  errors, `make plugin-check` passes, mass matrix 0 failures. Design owner
  questions decided as recommended; follow-ups items 9-11. Open: task 3.1
  (live evals).

- **Step 1.6 SKILL-VERIFY built** (2026-12-01, test-first, design
  `specs/features/skill-verify/design.md` 12 of 13 tasks): final
  `plugin/skills/verify/SKILL.md` (DRAFT note removed; checks through
  `testrun --phase verify --cmd` x3 then `validate --require-tests`, P14-17;
  `skipped` lint/typecheck; missing test command stops and names the
  CLI-STACK-AC07 fix; `forced_move` warnings shown, P14-19; spec sync after
  all checks pass on `git diff <merge-base>...HEAD` without `specs/` and
  `.specone/`; out of `blocked` with `--note`, P14-20; no-behavior fix: green
  with no `--cmd` (P14-15), then `--force --note "verify fix <check>, no
  behavior change"` to `reviewing` (full) or `verifying` (quick: the CLI
  refuses full-lane `implementing -> verifying`); round count rule and
  three choices; every verify question recorded with `metrics add --step
  verify`). Portable copy regenerated. Evals `evals/verify/01-08` (06-08
  new, DRAFT notes removed, all on `node-npm-next` with
  `{eval_tools}/seed-on-branch`; runner `[setup] branch` not needed), seeds
  `node-verify-scripts` (test/lint/typecheck scripts and a no-package
  `scripts/lint-todos.mjs`), `todo-important-drift`, `-lint-error`,
  `-partial`; README rows. New `plugin/cli/tests/test_skill_verify.py` (35
  tests, red first: 61 failures, 10 errors). No CLI code changed. Official
  skills page re-read (research note 5a). `make check` green (883 tests,
  branch coverage 95%), `specone validate SKILL-VERIFY --require-tests` 0
  errors, `specone validate` 0 errors, `make plugin-check` passes, mass
  matrix 0 failures. Design owner question 1 decided as recommended:
  [step-1-6-followups](proposals/2026-12-01-step-1-6-followups.md) item 12
  (`verify_rounds` in `specone.state/1`). Open: task 3.1 (live evals).

- **Step 1.6 SKILL-DONE built** (2026-12-01, test-first, design
  `specs/features/skill-done/design.md` 15 of 17 tasks): final
  `plugin/skills/done/SKILL.md` (DRAFT note removed): preflight (`state get`
  must be `verifying`; `specone next` `fix blockers` writes nothing, names the
  finding IDs and `/specone:build`, P14-14), spec `status: active` (P14-27
  kept), `last_reviewed`, one `Done (<lane> lane)` History line, change note
  from the template (AC table from `trace`, waivers and forced moves as
  decisions), re-run rule (one History line, one note), knowledge per item
  with scope `app`/`common` (common shown only, `file_over_budget`
  re-check, exact "no knowledge updates"), stack detect without `--write`,
  `--write --confirmed` only after a yes, `metrics record`, `pr.md` with
  fixed sections, move to `done` last, never `--force`/push/`gh`/commit;
  validate left to the guard (P14-17). `knowledge-curator`: `maxTurns: 60`
  (P15-15) and a suggested `scope` per update item. Portable copy
  regenerated. Evals `evals/done/01-09` (07 open blockers, 08 subagents
  off, 09 stack unchanged new; all `node-npm-next` + `seed-on-branch`; 05
  bumps the Docker runtime since the fixture pins it). Agent runner fix
  (test first): `{today}` in check paths/patterns is filled, as
  `evals/README.md` says. New `plugin/cli/tests/test_skill_done.py` (24
  tests, red first: 37 failures, 5 errors). No CLI code changed. Official
  skills and sub-agents pages re-read. `make check` green (907 tests,
  branch coverage 95%), `specone validate SKILL-DONE --require-tests` 0
  errors, `specone validate` 0 errors, `make plugin-check` passes, mass matrix
  0 failures, agent runner tests pass. Design owner questions decided as
  recommended: Q1 built (files kept, re-run rule), Q2 is
  [step-1-6-followups](proposals/2026-12-01-step-1-6-followups.md) item 13
  (`specone pr`, Phase 2). Open: tasks 3.2 and 3.3 (live evals, hand run).
- **Step 1.6 SKILL-BUILD built** (2026-12-01, test-first, design
  `specs/features/skill-build/design.md` 17 of 19 tasks): `/specone:build`
  final: start table for every CLI state (full-lane resume at the first
  `done: false` task; quick lane implement, then inline review, also first
  in `verifying`), steps loaded with the Skill tool in the main session,
  one rule per step status (`ok`, `fixes`, `failed`, `blocked`,
  `stopped`, `refused`, `outgrown`, `handoff`), one progress line from a
  fresh `specone context`, `metrics add --tokens --step` only when shown,
  `specone handoff` after each step, blocked flow with the user's answer as
  `--note` and the target from `specone next`'s `cli_command` (P14-20),
  lane switch only after a yes, shared finish block. Evals
  `evals/build/01-11` (10 blocked-from-approved and 11 subagents-off new;
  06 `answered_by`, P15-16 built; 03 task 1.1 via `sed`; every `max` has a
  `min`), seed `todo-important-done`. Agent runner (test first):
  `interrupt_after` and `summary_max_words` (`parse_results`). New
  `plugin/cli/tests/test_skill_build.py` (30 tests, red first). No CLI code
  changed. Skills and sub-agents pages re-read. `make check` green
  (Ran 937 tests in 107.068s, branch coverage 96%), `specone validate SKILL-BUILD
  --require-tests` 0 errors, `specone validate` 0 errors, `make
  plugin-check` passes, mass matrix 0 failures, agent runner tests pass.
  Design questions: Q3 settled by the built implement/review order; Q4
  built; Q1, Q2 are step-1-6-followups items 14-15. Open: tasks 3.1 and 3.2
  (hand run, live evals).
- **Step 1.6 SKILL-FIX built** (2026-12-01, test-first, design
  `specs/features/skill-fix/design.md` 16 of 18 tasks): `/specone:fix` final:
  owner from `specone map` only (several listed and asked with `Suggested:`,
  none gets a short name then `specone new`, `cancelled` never offered),
  reopen moves by state before the spec edit with a `fix:` note (`done ->
  draft`, approved..verifying `-> po_review` keeping `previous_ac_hashes`
  (P14-13), `blocked -> po_review` always with `--note` (P14-20)), lane
  check with `--estimated-files` and the four `[quick]` limits before
  approval, full lane plans first, red judged on the new test ("Bug not
  reproduced" asks; no steps: `blocked` with the question, owner Q1), red
  command reused for green (P14-15), test committed after red, hand-over to
  `/specone:build`, finish with `specone next <ID>`. Done step: `- Type: fix`
  also from a `fix:` history note (owner Q2) and fix ACs named by ID.
  Evals `evals/fix/01-06` (06 new; 02 `answered_by`, P15-16; `runs` checks
  use `ok = true`, the runner compares `matched`), seeds `pwreset-done`
  (tests in `testsuite/tests_pwreset.py`, outside specone's default trace
  globs, step-1-6-followups item 8) and `two-owners`. New
  `plugin/cli/tests/test_skill_fix.py` (25 tests, red first);
  `FixSkillOrderTest` follows the new strings. No CLI code changed. Skills
  page re-read (`docs/research/plugin-formats.md` 5f). `make check` green
  (Ran 962 tests, branch coverage 96%), `specone validate SKILL-FIX
  --require-tests` 0 errors, `specone validate` 0 errors, `make
  plugin-check` passes, mass matrix 0 failures. New follow-up:
  step-1-6-followups item 16 (`specone map` paths and `--root`, later).
  Open: tasks 3.1 and 3.2 (hand run, live evals).
- **Step 1.6 SKILL-SECURE built** (2026-12-01, test-first, design
  `specs/features/skill-secure/design.md` 10 of 13 tasks): `/specone:secure
  [path]` final: no spec and no state (never `specone new/state/approve/
  findings/testrun/handoff`); one `specone:reviewer-security` per app folder
  in audit mode with `security.md`, `[agents] max_tool_calls` and the Grep
  glob rule, then a verify pass (D0034 item 2); advisories only from
  `specone audit --json` (project-wide line with a path, shown as is, CLI
  message without network and then no report and no fix, design Q1);
  `F1..Fn` in report order, waiver reasons in the user's own words; fixes
  on `specone/secure-<YYYYMMDD>` (never committed or pushed), failing
  regression test first or `Untested: <reason>` in `fix`; upgrades only to
  the CLI's `upgrade_to` after per-package approval naming the advisory
  (D0019 amendment); several advisories on one package: ask (Q2 interim);
  full suite after; report once at the end through `specone audit --sarif
  .specone/reports/secure-<ts>.sarif --input - --json`; one secret section
  instead of two; finish block. Evals `evals/secure/01-09` (08 Python
  advisory, 09 path scope new; one exact `tool` name per check), seeds
  `sql-injection`, `vulnerable-deps`, `vulnerable-deps-py`. New
  `plugin/cli/tests/test_skill_secure.py` (32 tests, red first). No CLI
  code changed. Docs re-read (`docs/research/plugin-formats.md` 5g).
  `make check` green (branch coverage 96%), `specone validate SKILL-SECURE
  --require-tests` 0 errors, `specone validate` 0 errors, `make
  plugin-check` passes, mass matrix 0 failures, agent runner tests pass.
  New follow-ups: step-1-6-followups items 17-20 (no-network report, per
  package `upgrade_to`, generic secret masking, runner `tool` regex).
  Open: tasks 4.1 and 4.2 (hand run, live evals) wait.

- **Step 1.6 ADOPT built** (2026-12-01, test-first, design
  `specs/features/adopt/design.md`, all tasks ticked): `specone adopt
  [paths...] [--dry-run]` (`plugin/cli/src/specone/adopt.py`, schema
  `docs/schemas/adopt-1.schema.json`, `specone.adopt/1` with `acs[].text`
  for the hosts): Spec Kit numbered Given/When/Then scenarios and
  Superpowers `### Task N:` items get stable AC IDs (`SK003-USER-AUTH`,
  `SP-LOGIN`, rule in `docs/cli-json.md`) in `.specone/adopted.json`
  (committed, not ignored); re-runs pair by fingerprint, anchor, position,
  keep hand-edited IDs, never reuse gone numbers, byte-identical when
  nothing changed; one generated spec per adopted spec in `specs_dir`
  (owner = tool name, Retired ACs, deprecated when the source is deleted;
  design owner questions 2-4 as recommended); validate/trace unchanged.
  Refusals before any write (outside root, escaping symlink, `.specify/`
  path, unknown format, `specs_dir` clash, `mapping_invalid`, not owned,
  edited by hand); lock only when a file changes. P14-24 `speckit_found`
  init warning built (init-1 schema). `/specone:help` gained the adopt line
  (SKILL-HELP-AC02 "joins when it ships"; help test and eval 03 updated,
  portable skills regenerated). Evals `evals/adopt/01-04` (no agent, 4/4
  pass), seeds `speckit-user-auth`, `superpowers-login-plan`. Tests:
  `test_adopt.py` (41, red first), init and help tests. Docs: cli-json,
  ARCHITECTURE, README, USE_CASES, CHANGELOG, evals README. `make check`
  green (branch coverage 96%), `specone validate ADOPT --require-tests`,
  `CLI-INIT`, `SKILL-HELP` 0 errors, `specone validate` 0 errors,
  `make plugin-check` passes, mass matrix 0 failures. New follow-ups:
  step-1-6-followups items 21 (adopted specs in next/status; design Q1)
  and 22 (plan steps with `Run:` but no test word).

- **Step 1.6 HOST-SPECKIT built** (2026-12-01, test-first, design
  `specs/features/host-speckit/design.md`, 15 of 16 tasks ticked): Spec Kit
  extension `plugin/integrations/speckit/` (`extension.yml` schema 1.0, id
  `specone`, `effect: read-only`, `speckit_version >=1.4.5`, version = specone's
  `0.0.1`; one command `speckit.specone.verify`; one mandatory
  `after_implement` hook), `commands/verify.md` (64 lines: feature from
  `$ARGUMENTS`, `FEATURE_DIR`, else `{SCRIPT}` with `--paths-only`; launcher
  `.specone/bin/specone` (Windows `python .specone/bin/specone`); adopt, validate
  `--require-tests`, trace, each `--json`; report from JSON only; not set
  up / exit 2 gives `tools/specone/specone init`, no verdict, ends normally;
  edits nothing) and `README.md` (install on `dist`, `--force` update,
  read-only, Windows, `speckit_found`). No CLI code changed. Spec Kit docs
  re-read at v1.4.5 (still the latest release; research 5d note). Tests:
  `test_host_speckit.py` (22, red first; one `specify` test skips without
  the tool and `SPECONE_HOST_TESTS=1`) plus `test_dist.py`
  `test_HOST_SPECKIT_AC01_dist_ships_speckit_integration`. Evals
  `evals/host-speckit/01-07` (not run: no `specify`, no `dist` branch;
  Claude skills-mode invocations `/speckit-specone-verify`,
  `/speckit-implement`); seed `speckit-user-auth` gained `plan.md`,
  `tasks.md`, `src/auth.py` (`evals/adopt` still 4/4). README tool-table
  row, CHANGELOG, evals README. `make check` green (1058 tests, branch
  coverage 96%), `specone validate HOST-SPECKIT --require-tests` 0 errors,
  `specone validate` 0 errors, `make plugin-check` passes (the folder inside
  `plugin/` is accepted by `--strict`), mass matrix 0 failures. New
  follow-ups: step-1-6-followups items 23 (`specify` eval-only tool, design
  Q1), 24 (`[host] requires` in the runner, design Q2), 25 (adopt's
  git-ignored `.lock` file; keep).

- **Step 1.6 HOST-SUPERPOWERS built** (2026-12-01, test-first, design
  `specs/features/host-superpowers/design.md`, 12 of 14 tasks ticked):
  Superpowers companion inside the plugin (no dependency on Superpowers).
  `plugin/hooks/hooks.json` (one `PostToolUse` group, matcher `Write|Edit`,
  shell form `sh "${CLAUDE_PLUGIN_ROOT}/hooks/superpowers-plan.sh"`,
  timeout 10, no Stop hook) and the POSIX wrapper `superpowers-plan.sh`
  (0755, shell built-ins only, always exit 0; fixed lines when Python is
  missing or the CLI fails). New `plugin/cli/src/specone/superpowers.py`:
  `specone superpowers hook` (plan filter `docs/superpowers/plans/*.md`,
  root = nearest config above the plan and the plan folder's own project,
  adopt in process via `adopt.adopt`, `additionalContext` with spec ID, AC
  IDs + task names and the tests line, capped at 9,000 characters; no
  config / adopt error / no tasks: one line; never a subprocess) and
  `specone superpowers newest [--json]`; payload `specone.superpowers/1` with
  `docs/schemas/superpowers-1.schema.json` and a cli-json row (the design's
  draft name had no schema file, which CLI-CORE-AC03's test refuses; noted
  in the design). Skill `/specone:superpowers-check [plan path]` (shared
  blocks, newest -> adopt -> validate --require-tests -> trace -> report
  "Plan proven"/"Plan not proven", edits nothing) and portable copy
  `specone-superpowers-check` (`make skills`: 14 skills). Evals
  `evals/host-superpowers/01-05` (not run: live agent runs), seed
  `superpowers-login-tests` (code, tests named outside default globs and
  moved in setup, older signup plan); README row. Tests:
  `test_host_superpowers.py` (29, red first: 8 failures, 45 errors with
  `test_plugin_files`), skill-count updates in `test_plugin_files.py` and
  `test_tools.py`, the hooks/ assertion replaced. Docs re-read (research
  5h); README, plugin README, ARCHITECTURE, CHANGELOG, cli-json. Spec front
  matter `code:` + History (design Q1 accepted). `make check` green (1087
  tests, branch coverage 96%, `superpowers.py` 96%), `specone validate
  HOST-SUPERPOWERS --require-tests` 0 errors, `specone validate` 0 errors,
  `make plugin-check` passes, mass matrix 0 failures. Open: tasks 4.3
  (5-run agent evals) and 4.4 (manual run with the real Superpowers
  plugin, needs owner approval to install it). New follow-ups:
  step-1-6-followups items 26 (help lists the check skill), 27 (live
  Superpowers check), 28 (plan in a nested project folder).

- **Phase 1 checkpoint code pass** (2026-12-01, owner-accepted
  recommendations; test-first, every test names its AC):
  - E2E bugs 1-2 reproduced in a scratch two-app project (`specone adopt`
    then `specone testrun <ID> --phase red` said "no test command for app
    '(none)'"; same for `specone new` without `--app`) and fixed:
    `specone adopt --app` (ADOPT-AC06; one app automatic, 2+ apps exit 1
    naming the apps, app kept in the mapping; hook, superpowers-check and
    Spec Kit `verify.md` ask/name `--app`); `/specone:fix` asks the app and
    passes `--app` (SKILL-FIX-AC01). Bug 3: `specone adopt --check`
    (ADOPT-AC07; README and Spec Kit README CI lines). Bug 4: `next`
    action `prove` for generated specs, project `next` skips them and says
    `adopt` for host files without specs (CLI-CONTEXT-AC07); status
    `adopted` (CLI-WORKFLOW-AC06). Bug 5: change-note `-2` suffix (done
    skill), `.specone/.gitignore` `state/*.review.diff` (init adds a missing
    line).
  - CLI: `step` in `specone.next/1` (AC06), `design.missing_acs`,
    `design.files`, unique `covers` (CLI-CONTEXT-AC05); done guard needs a
    verify run of the configured test and a review at HEAD
    (`done_verify_missing`, `done_review_missing`, forceable); red run only
    with the configured test (AC05); `lane quick --check` (AC08);
    `last_review` in the state file and `review_missing` refusal
    (CLI-FINDINGS-AC03); generic secret masking (AC04); `verify_rounds`
    (CLI-STATE-AC06); `-` reads stdin (CLI-CORE-AC04); audit `packages`
    and "checked direct dependencies only" (CLI-AUDIT-AC03);
    `test_syntax_error` (CLI-TRACE-AC05); ADOPT-AC02 `Run:` steps.
  - Skills: heredoc rule for free text (9 skills), build reads `step`,
    `verify_rounds` and handles implement's `replan`; plan reads
    `design.missing_acs` and accepts `implementing` for a revision;
    implement carries the spec's own files, uses `lane quick --check`,
    `design.files` and never adds `--cmd` to red; verify reads
    `verify_rounds`; init/verify/secure report a kept test command; secure
    next step after fixes, group reason, `packages[].upgrade_to`; help
    lists `/specone:superpowers-check` when plans exist. `make skills` run.
  - Eval runner: max without min means min 0; `tool` full-match regex;
    `[host] requires`. Done eval setups now record a verify run and a
    review (the new done guard).
  - Schemas: adopt-1, next-1, status-1, context-1, state-1, state-list-1,
    move-1, lane-1, audit-1; `docs/cli-json.md` and ARCHITECTURE issue
    codes updated; CHANGELOG.
  - Choices made by the builder (check at Step 1.7): `--check` and
    `--dry-run` are mutually exclusive; with 2+ apps an existing mapping
    entry without an app is kept as is (only new adopted specs need
    `--app`); `step` for `implementing` is always `implement` (implement
    makes the move); quick lane `verifying` without a review at HEAD gives
    `review`; the new done refusals are forceable like `done_validate`.
  - Checked: `make check` green (1164 tests, branch coverage 96%), `specone
    validate` 0 errors (4 old QA-MASS warnings), the 22 changed specs pass
    `validate --require-tests` (QA-MASS keeps its 4 old untested ACs),
    mass matrix 17 fixtures 0 failures, agent and mass runner tests pass.
  - Not done here: the specone-review PROGRESS item (left to the lead, as
    asked).

- **Phase 1 checkpoint text pass** (2026-12-01, owner-accepted
  recommendations; docs and specs only, no code): outcome lines on
  step-1-6-followups items 1-38; step-1-4 item 27 closed as kept. Spec
  text with History lines: ADOPT (AC02 `Run:` steps, new AC06 `--app`, new
  AC07 `--check`), CLI-CONTEXT (new AC05 `design.missing_acs`,
  `design.files`, de-duplicated `covers`; AC06 `step`; AC07 adopted specs
  and `adopt` suggestion), CLI-WORKFLOW (AC03 done guard needs a verify
  run and `last_review` at HEAD; AC05 red with the configured test; AC06
  `adopted`; new AC08 `lane quick --check`), CLI-STATE-AC06
  (`verify_rounds`), CLI-CORE-AC04 (`-` reads stdin), CLI-FINDINGS (AC03
  missing `review.sarif`; new AC04 generic secret assignments), CLI-AUDIT
  (new AC03 `packages[].upgrade_to`; direct-dependencies line),
  CLI-TRACE-AC05 (`test_syntax_error`, `ast.parse` only), CLI-VALIDATE and
  CLI-INIT Constraints (`.specone/.gitignore` adds `state/*.review.diff`),
  SKILL-FIX-AC01 (app), SKILL-DONE-AC01 (suffix, never overwrite),
  SKILL-IMPLEMENT-AC01/AC04, SKILL-PLAN-AC02, SKILL-SECURE-AC01/AC05,
  SKILL-HELP-AC02, SKILL-REVIEW front matter, HOST-SPECKIT and
  HOST-SUPERPOWERS Constraints, SKILL-INIT/VERIFY/SECURE Constraints (report
  a kept test command). Docs: brief (`specone verify` Phase 2), D0032
  amendment, USE_CASES, README, ROADMAP (Phase 2: CLI-VERIFY, CLI-PR; Step
  1.7 starts with the code items), CHANGELOG. `specone validate` 0 errors
  (11 new untested ACs as warnings), `make check` green.

- **Step 1.6 review fixes** (2026-12-01, fixer pass on the spec-coverage,
  security and ux reviews; test-first, every test names its AC; no approved
  AC or accepted decision changed):
  - Security, `specone adopt` (ADOPT-AC05): mapping `source`/`generated`
    must be normalized relative paths (`mapping_invalid` otherwise); a
    source outside the root is never read; an old generated spec is removed
    only inside `specs_dir`; the write guard rejects `..` and absolute
    paths. Closes the reproduced deletion of Spec Kit files and files
    outside the project (also via the Superpowers hook).
  - Security, `specone audit` (CLI-AUDIT-AC01/AC02, D0019): only registry
    versions are sent to OSV (`registry_version`); git URLs, `file:`/`link:`
    paths and aliases are `not_checkable` (`not a registry version`), with
    URL user info and tokens masked; the npm/pnpm lock readers drop such
    values (`locks.registry_value`); at most 50 pages per query, a repeated
    page token is a bad answer; the text output names what was sent; `fix`
    and waiver `by`/`reason` masked (also in `specone findings`); deeply
    nested `review.sarif` is exit 1, not a traceback.
  - `specone superpowers newest` skips names with shell characters; skills
    single-quote host paths and free text (one quoting rule in build, fix,
    review, implement, verify, spec, plan, secure, init); build checks the
    spec ID with the validate regex.
  - Agent runner (QA-MASS-AC04): `metrics_entries`, `similar_to_setup`,
    `grounded_ids` implemented; `SUPPORTED_KINDS` and
    `UNIMPLEMENTED_KINDS` (install only) exported; the 7 skill-test copies
    now read the runner's list (`plugin/cli/tests/eval_kinds.py`); one
    runner test checks every scenario's kinds. Build evals 01, 02, 11 check
    findings for both lenses, `review.sarif`, a matched verify run and the
    order red -> findings -> verify -> done.
  - Skill text: build (verify's `next: "spec"` stops for `/specone:spec`,
    fixes continue from the new state, Finish `specone next <ID>`, dead
    `lane quick` clause removed, `$ARGUMENTS` note), verify (`stopped` +
    `spec`; test-command fix without `--write --confirmed`, design line
    too), implement (quick-lane matched green only moves), review (`[]`
    per lens when nothing to review), done (`changed` is null), fix (one
    ending, AC01 replaces the template AC), secure (scope without apps
    scanned, `checked`/warnings shown, test command asked early, upgrade
    questions batched, "no" defined), superpowers-check (ends with the
    missing test or `finishing-a-development-branch`, never specone's own
    spec review), help (launcher paths); Spec Kit README (needs the
    submodule), `verify.md` quotes the feature path. Portable copies
    regenerated (`make skills`).
  - `specone init` puts the adopt step first when `speckit_found`;
    `specone adopt` text ends with `next: .specone/bin/specone validate
    --require-tests <IDs>`.
  - Docs: README and USE_CASES UC3 show the working commands (no
    `specone verify`); README/cli-json audit notes; CHANGELOG.
  - New tests: `test_skill_review16.py` (20), plus additions in
    `test_adopt`, `test_audit`, `test_findings`, `test_init`,
    `test_host_superpowers`, `evals/agent/tests/test_runner.py`.
  - Owner decisions (frozen text) are step-1-6-followups items 29-38.
  - Checked: `make check` green (1116 tests, branch coverage 96%), the 12
    Step 1.6 specs pass `validate --require-tests` (0 errors), `specone
    validate` 0 errors, mass matrix 17 fixtures 0 failures, mass and agent
    runner tests pass, `evals/adopt` 4/4.

- **Step 1.7 QA-MASS** (2026-12-01, test-first, design
  `specs/features/qa-mass/design.md` section "Step 1.7", tasks 2.1-2.7 done,
  2.8 waits for the owner):
  - `evals/corpus/runner.py` (AC02): network clones only after `--yes` or a
    typed `yes`; `--local` copies without secrets; stat snapshot; output
    `specone.corpus-run/1`. Run: `--local` on the 14 folders in
    `~/dev/` (read-only copies): 0 crashes, 0 changed files.
  - `evals/mass/fuzz.py` (AC03): seed 1, 521 cases (pilot repos as
    `--corpus`): 0 failures, about 10 s; 62 real seed files.
  - `evals/agent/runner.py --dry-run` (AC04): 144 scenarios, 133 need an
    agent: 665 runs, at least 710 `claude -p` calls. The 11 deterministic
    scenarios ran: 4 pass, 7 skip (need a `dist` branch).
  - `evals/mass/bench.py` (AC05): validate 475 ms, status 483 ms, context
    481 ms (SLOW warnings), next 113 ms (this Mac). Proposal item 1.
  - `evals/ab/runner.py` (AC06): dry run unless `--yes`; tested end to end
    with a fake agent program. Live plan: 100 runs, at least 150 calls.
  - `scripts/tool_check.py`: claude, codex, cursor, gemini, copilot,
    antigravity all pass (14 skills each, spec from the template validates).
  - New schemas `corpus-run-1`, `fuzz-run-1`, `bench-run-1`, `ab-run-1`,
    `tool-check-1`; `make mass`, `make bench`, `make tool-check`; CI job
    `mass`; QA-MASS front matter (`code`, `tests`) with a History line;
    READMEs (evals, corpus, ab), cli-json, ARCHITECTURE, CHANGELOG.
  - Follow-ups: [step-1-7-qa-followups](proposals/2026-12-01-step-1-7-qa-followups.md).

- **Step 1.7 review fixes** (2026-12-01, test-first, no frozen text
  changed): secret-masking regex made linear (CLI-FINDINGS-AC04, 100k
  chars under 1 s); `test_syntax_error` for files too complex to parse
  (CLI-TRACE-AC05, `RecursionError`/`MemoryError`); `adopt --app` without
  paths keeps recorded apps and the error gives one quoted example per
  source (ADOPT-AC06); `ac_heading` hint uses `<ID>` for an invalid ID;
  `done_verify_missing` names the configured test command; A/B scoring
  uses the known hidden-test count and counts a hung run as all failed;
  corpus runner checks name/sha/url, allows only `https` in git
  (`--allow-file-urls` for tests), one folder per `--local`; README text
  for `adopt --check` (fails on any source change, even moved lines).
  Checks: `make check` 1176 tests OK, coverage 96%; `specone validate` 0
  errors, 0 warnings in 32 specs; CLI-FINDINGS, CLI-TRACE, ADOPT,
  CLI-VALIDATE, CLI-WORKFLOW, QA-MASS pass `--require-tests`; `make mass`
  17 fixtures 0 failures, fuzz 321 cases 0 failures, eval tool tests OK;
  specone-review `make check` 974 tests OK (95%) and with `SPECONE_EXE` OK.
  Owner decisions: [step-1-7-followups](proposals/2026-12-01-step-1-7-followups.md)
  (27 items).

- **Phase 1 exit checkpoint text pass** (2026-12-01, owner-accepted
  recommendations; docs and specs only, no code): bold Outcome lines on
  step-1-7-followups items 1-27 and step-1-7-qa-followups items 1-5. Spec
  text with History lines: CLI-INIT (AC01 package.json name, stdlib
  package with `tests/`; AC03 `--app` appends missing apps), CLI-STACK
  (AC02 `interpreter` and `-m unittest`; AC03 `npm`; AC06 `node:http`;
  AC07 `command` in use plus `requested`), SKILL-INIT-AC01 (`no_apps` step,
  interpreter), CLI-CONTEXT (AC04 task files; AC07 `prove` after a current
  adoption), CLI-METRICS Constraints (repeated `record` unchanged),
  SKILL-SPEC-REVIEW-AC02 (`reviewers.spec`), PLUGIN-BASE-AC06
  (`record-question` block), new CLI-MAP-AC05 (`specone map --fill`) and
  AC04, SKILL-DONE-AC01, SKILL-REVIEW Constraints (review base order),
  CLI-WORKFLOW (AC02 `--estimated-files` vs `quick.max_files`; AC06 state
  in the text), CLI-FINDINGS-AC04 (unquoted values),
  SKILL-IMPLEMENT/VERIFY/SECURE Constraints (commit config changes on
  main), INSTALL-ANY-TOOL Constraints (`symlinks_disabled`), QA-MASS
  Constraints (pinned spec corpus; speed baseline and target). Docs:
  README (no-symlink clone, `skills-ref` fields, approver privacy note),
  ROADMAP (Step 1.7b; Phase 2: `specone metrics` summary, change-note path
  in CLI-PR, `app_kept`), CHANGELOG. `specone validate` 0 errors (1 warning:
  new CLI-MAP-AC05 untested). `make test`: 1176 tests, 1 expected failure
  (`test_PLUGIN_BASE_AC06_spec_defines_every_block`: the spec now defines
  `record-question`; fixed by the first Step 1.7b code item). Still open: P14 runtime files (needs the
  owner), P18 (reproduce first).

- **Step 1.7b code pass (2026-12-01).** Built test-first from the lead's
  list (items 1-19 of 20): `--app` appends to an existing config; CLI
  interpreter (`interpreter` in `specone.stack/1`, `<interpreter> -m
  unittest`); stdlib package apps and `no_apps` init step (fixture
  `python-stdlib`); Node name/`npm`/`node:http`; project `next` = `prove`
  after a current adoption; `record-question` block in 9 skills; repeated
  `metrics record` byte-equal; `reviewers.spec` route without asking (evals
  spec-review 04 updated, new 14); `specone map --fill` + done step; review
  base order; `--estimated-files` vs `quick.max_files`; status `STATUS`
  column; task context files; unquoted secret masking; `symlinks_disabled`;
  codex/cursor docs URLs; speed (bench medians validate 472 -> 215, status
  468 -> 210, context 476 -> 202, next 115 -> 97 ms; target 300 met).
  Not built: item 20 (pinned SpecMine corpus): the only fixed-version
  source is one 5.4 GB Zenodo zip (DOI 10.5281/zenodo.22102779, md5 only)
  holding a dump/JSONL, and the GitHub repo has no tags; the local seeds
  stand. Skill-fix has no test-command proposal of its own (it runs
  implement/verify), so item 2's text went to init, implement, verify,
  secure. Checks: `make check` green (1211 tests, branch coverage 96%),
  `specone validate` and `--require-tests` 0 errors / 0 warnings in 32
  specs, `make mass` green (18 fixtures, fuzz 321 cases, 0 failures).
  Still open: P14 runtime files (owner), P18 reproduce (lead), P27 codex
  prompt-input (lead).


### Phase 1 status notes (history, 2026-12-01)

**Phase 1: Steps 1.1 to 1.6 done (Step 1.6 built, reviewed and
review-fixed 2026-12-01). Phase 1 checkpoint answered 2026-12-01 (owner:
"accept recommendations and continue with workflow"). Now: build the
accepted code items, then Step 1.7. The code review product
([D0033](decisions/0033-code-review-product-next.md), `~/fspec-review`)
has its own PROGRESS.**

**Step 1.4 status (2026-12-01):** PLUGIN-BASE, INSTALL-ANY-TOOL,
SKILL-INIT and SKILL-HELP built, reviewed (plugin-docs, install, ux) and
review-fixed; `make check` green, `specone validate` 0 errors. Draft specs
ADOPT, HOST-SPECKIT and HOST-SUPERPOWERS wait for AC approval (nothing
built). Owner accepted every recommendation (2026-12-01); see
"Owner-accepted recommendations" in Done.

**Step 1.5 status (2026-12-01):** SKILL-SPEC and SKILL-SPEC-REVIEW built
(test-first; designs `specs/features/skill-spec/design.md` 14 of 17 tasks,
`specs/features/skill-spec-review/design.md` 14 of 15 tasks). Open: live
eval runs at 5 runs / 0.8 wait for the agent runner (QA-MASS-AC04).
Reviewed (spec-coverage, plugin-docs, ux) and review-fixed (2026-12-01).
Step 1.5 checkpoint passed: the owner accepted every recommendation
(2026-12-01, "accept recommendations and continue with workflow").

**Step 1.6 status (2026-12-01):** all 12 specs built (CLI-AUDIT, SKILL-PLAN,
SKILL-IMPLEMENT, SKILL-REVIEW, SKILL-VERIFY, SKILL-DONE, SKILL-BUILD,
SKILL-FIX, SKILL-SECURE, ADOPT, HOST-SPECKIT, HOST-SUPERPOWERS), reviewed
(spec-coverage, security, ux) and review-fixed: `make check` green (1116
tests, branch coverage 96%), each of the 12 specs passes `validate
--require-tests`, `specone validate` 0 errors, mass matrix 0 failures, agent
runner tests pass. Open: live agent eval runs (5 runs / 0.8,
QA-MASS-AC04), manual host checks.

**Now (2026-12-01): Phase 1 checkpoint answered; the text pass is done.**
The owner accepted every recommendation: step-1-6-followups items 1-38
(each has a bold Outcome line), Q2 (app for adopted and fix specs, CI
`specone adopt --check`), Q3 (`specone verify` is the Phase 2 spec CLI-VERIFY;
brief, D0032, HOST-SPECKIT name today's commands), Q4a (front matter
`status` kept), Q4b (`validate --require-tests` syntax-only warning for
cited Python test files), E2E bugs 4-5 and the UX items. **The code pass
is done too (2026-12-01): all 28 accepted code items built test-first**
(see "Phase 1 checkpoint code pass" in Done).

**Step 1.7 status (2026-12-01): built, reviewed and review-fixed.** The
read-only review (14 findings) and the Python, Node and tools E2E runs are
handled: 9 fixes built test-first (see Done, "Step 1.7 review fixes"); 27
items that need an owner decision are in
[step-1-7-followups](proposals/2026-12-01-step-1-7-followups.md). `make
check` green (1176 tests, branch coverage 96%). **Next: the Phase 1 exit
checkpoint** (owner approval for live agent evals, the A/B benchmark and
the backend pilot; plus the follow-up batch).

**Phase 1 exit checkpoint answered (2026-12-01, owner: "accept
recommendations and continue with workflow").** Accepted: paid agent evals
(`--runs 1` per scenario first, 133 runs, then the full set) and the A/B
benchmark (100 runs) after that, both run by the lead; the
backend pilot (`/specone:build`, one small feature, quick lane
first, new branch, no push; the lead proposes the feature); every
recommendation in step-1-7-followups and step-1-7-qa-followups, including
the speed work (about 480 ms now, target 300 ms) and the free network
corpus run. **Text pass done** (see Done, "Phase 1 exit checkpoint text
pass"). **Step 1.7b code pass done (2026-12-01, see Done "Step 1.7b code
pass").** Next: the lead's free network corpus run, then the paid agent
evals first pass (`--runs 1`, 135 scenarios), then the A/B benchmark, then
the full agent evals, then the backend pilot. Earlier: **Now: Step 1.7b code items** (list kept by the lead:
`accepted-code-items-1-7b.md` in the session scratchpad; the items are
also traceable from the Outcome lines in both proposals).

**Step 1.7 QA-MASS deterministic part done (2026-12-01):** corpus runner
(AC02), spec fuzz (AC03), agent runner `--dry-run` (AC04), speed benchmark
(AC05), A/B runner (AC06) and the per-tool check script, all test-first,
no model runs. Open in Step 1.7: the paid live runs (AC04, AC06), the
network corpus run (approval), end to end on the two A/B apps and the
backend pilot (owner approval). Details in Done ("Step 1.7
QA-MASS").

- (history) Direction: specone is the proof layer for spec-driven development plus a
  lite flow ([D0031](decisions/0031-proof-layer.md)), defined by six use
  cases ([D0032](decisions/0032-six-use-cases.md), [USE_CASES](USE_CASES.md)).
- Phase 1 scope is frozen; new ideas go to [proposals](proposals/) and are
  raised in one batch at checkpoints
  ([D0034](decisions/0034-stability-humans-change-ai-proposes.md)).
- Working rhythm: [CLAUDE.md](../CLAUDE.md) ("How we work", item 2).


### Earlier "Next step" notes (history, 2026-12-01)

**Now (after Step 1.7b):** the lead runs the free network corpus run
(`python3 evals/corpus/runner.py --yes`), then the paid agent eval first
pass (`--runs 1`, 135 scenarios), then the A/B benchmark (100 runs), then
the full agent evals, then the backend pilot (quick lane, new
branch, no push).


0. Phase 1 checkpoint code items: **done** (2026-12-01, see Done).
   Open: specone-review's PROGRESS ("Waiting for the owner" item 2) learns
   the `--require-tests` answer (syntax-only warning `test_syntax_error`).
1. **Step 1.7b (now):** build the accepted code items test-first (items
   1-20 of the lead's list: setup fixes, next/metrics, `map --fill`, review
   base, status text, task context, secret masking, `symlinks_disabled`,
   tool URLs, speed toward 300 ms, pinned spec corpus). Then the lead runs
   the free network corpus run, the paid agent evals (`--runs 1` first)
   and the A/B benchmark, then the backend pilot (quick lane, new
   branch, no push). Earlier text kept below.
1a. **Phase 1 exit checkpoint (answered 2026-12-01).** Step 1.7 is built, reviewed
   and review-fixed (see Done). Raise in one batch:
   [step-1-7-followups](proposals/2026-12-01-step-1-7-followups.md) (27
   items) and [step-1-7-qa-followups](proposals/2026-12-01-step-1-7-qa-followups.md).
   Then the owner decides the paid live runs
   (agent evals 665 runs / at least 710 calls; A/B 100 runs / at least 150
   calls) and the network corpus run; then end to end on the two A/B apps
   (also paid agent runs) and the backend pilot (owner approval). Manual Superpowers check (item
   27) needs the owner's go-ahead to install the plugin in a scratch
   session.
2. Finish specone-review R3 and R4 (its own `docs/PROGRESS.md`).
3. **Earlier note (kept):** the owner tries specone (pilot backend) and then
   decides the next step (2026-12-01). Planned candidate: specone Step 1.4
   (owner, 2026-12-01: "do step 1.4 next after review action"): PLUGIN-BASE, INSTALL-ANY-TOOL, SKILL-INIT, SKILL-HELP, so the
   `/specone:*` commands work in Claude Code and `specone init --tools` places
   skills for Codex, Cursor, Gemini and Copilot; pilot on the backend.
   Host tools first: Spec Kit + Superpowers (owner, 2026-12-01).
   Owner goal for 1.4: "make sure all platform can easy to use it"; items
   beyond the approved ACs are in
   [proposals/2026-12-01-easy-on-every-platform.md](proposals/2026-12-01-easy-on-every-platform.md).
4. Owner: review and commit the `specone init` output in both pilot projects.


### Checkpoint batch for the owner (history, 2026-12-01; all answered)

1. [specone map proposal](proposals/2026-12-01-fspec-map.md), needed by the
   review Action. Done: CLI-MAP built (2026-12-01).
2. [Cleanup proposals](proposals/2026-12-01-cleanup-after-proof-layer.md):
   47 items in 4 groups (brief/roadmap, decisions, skills/evals/specs,
   root/templates). Done: applied 2026-12-01 (3 items still open).
3. specone-review v1: 11 specs, ACs to approve, 17 open questions with
   suggested answers (`~/fspec-review/specs/features/`). Done:
   approved 2026-12-01; R1 built.
4. Host tools for specone integrations (Step 1.4; recommended Spec Kit and
   Superpowers). Can wait until specone work resumes. Chosen: Spec Kit + Superpowers;
   draft specs ADOPT, HOST-SPECKIT, HOST-SUPERPOWERS wait for AC approval.
5. Real `specone init` in the pilot backend / pilot website writes files
   (D0018); the read-only pilot passed ([pilot-notes](pilot-notes.md)). Done: init run in both repos 2026-12-01.

**Local no-model checks (2026-12-04).** `make check` passed: CLI 1,328
tests at 96% branch coverage and review 975 tests at 95%; lint and mypy
passed. `make mass` passed: 18 fixtures, 321 fuzz cases and all eval test
suites. `make tool-check` passed for all 6 supported tools. This does not
provide the missing H.2 paid-eval result.
