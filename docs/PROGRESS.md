# specone progress

A new session must be able to continue from this file alone. Read
`CLAUDE.md` (working rules), then `docs/PROJECT_BRIEF.md`,
`docs/ROADMAP.md`, [`docs/USE_CASES.md`](USE_CASES.md) and
[`docs/decisions/README.md`](decisions/README.md) as needed. Batch rules
(integration branch, worktrees, one push per batch, lean tests) and the
paid evals are in [CONTRIBUTING.md](../CONTRIBUTING.md#maintainer-workflow-batches).
Older detail: [v0.24 to v0.32](archive/PROGRESS-v024-v032.md) and the
[history up to 2026-12-11](archive/PROGRESS-history-2026-12.md).

## Current state (2026-12-23)

- **Release:** v0.31.0 (2026-12-22, #149, tag on `b8ca660a`; `dist` and
  `dist-v0.31.0` pushed by the release workflow). Earlier releases: the
  [CHANGELOG](../CHANGELOG.md). Exceptions to "tags are never moved": the
  two v0.28.0 re-tags ([archive](archive/PROGRESS-v024-v032.md#current-state-as-of-2026-12-22-re-tags)).
- **Phase:** the stable 0.x line (ROADMAP "Now"). One release per batch;
  no PyPI (D0049); installs only from the self-hosted marketplace.
- **Installs:** user and project plugin scopes and the `specone` on PATH
  run v0.31.0. A re-tag keeps the version: uninstall and install again.
- **Batch:** v0.32.0, in progress on the integration branch `v032`
  (worktree `.claude/worktrees/v032`).

## v0.32.0 batch (in progress)

- Plan: [2026-12-22-v032-plan.md](proposals/2026-12-22-v032-plan.md)
  (owner accepted A1, A2, B1-B4, C1-C4, E1-E6, F1-F3), plus the four
  security specs (2026-12-22), every open proposal (moved in 2026-12-23)
  and the late owner specs ([proposals/README.md](proposals/README.md)).
- Owner decisions after the build (A to K): in the plan's "Owner decisions
  after the build". Owner decisions 2026-12-23: lean tests (1-2 per
  Then/And clause); red/green run only the spec's own tests (RUN-SCOPE);
  all fixes go into v0.32; AC hash v2 for new approvals (AC-HASH-FULL);
  UPGRADE-TEST-AC01 allows `.claude/settings.json`; done steps in 4
  parallel agents.
- Re-runs (SLOW-TESTS): green runs were re-run on 2026-12-23 because
  timing tests failed under a load average of 130-420; fixed by
  TRACE-TIMING, SECRET-GUARD relative checks and TEST-WORKERS.
- Batch rules (E4, E5): after the first full verify round the batch is
  frozen (only fixes for its findings).

### Spec states

Snapshot of `v032` at `a32d93d4` (2026-12-23). The source of truth is
`specone state list --json` on `v032`; it changes as the rebuilds land.

- `verifying` (55): AMENDED-BY, AUDIT-GO-STDLIB, AUDIT-INPUTS, AUDIT-MAJOR, AUDIT-PRIVATE, AUDIT-SAFE-INSTALL, AUDIT-TRANSITIVE, BACKUP-LIGHT, CI-SPEED, CLEAN-RUN, CLEAR-QUESTIONS, CLI-APPROVE, CLI-KNOWLEDGE, CLI-TRACE, DIST-SMOKE, DONE-SHARED-FILES, DRIFT-CHECK, FIX-DEPS-INIT, FLOW-SHIP, GO-AUDIT, GO-VERSION-OVERRIDE, GREEN-ONCE, GUARD-GAPS-TWO, INIT-CONFLICT-HELP, INPUT-ROBUST, JSON-CONTRACT, LEGACY-BASELINE, LEGACY-SPECS, MAP-FILL-BRANCH, METRICS-BASELINE, METRICS-SINCE, MORE-LOCKFILES, OWNER-NEXT, PARALLEL-CHECK, PR-TEXT-FROM-METRICS, PRIVATE-REGISTRY, README-SECURITY (now `spec_review` on `track/docs`, see below), REVIEW-HARDEN, REVIEW-LOOP, REVIEW-SCOPE, REVIEW-SKIP, RUN-SCOPE, SCHEDULED-AUDIT, SECRET-GUARD, SECRET-LIST-MORE, SECURITY-BENCH, SECURITY-CLARITY, SECURITY-NEXT, SEVERITY-ONE, SKILL-CLEANUP, SLOW-TESTS, TEST-WORKERS, TOOL-LIVE-AGY, TRACE-TIMING, WAIVER-HUMAN.
- `reviewing` (7): AMEND-PROOF, AUDIT-NO-FIX, CI-DOCS-FAST, CI-FETCH-TAGS, CLI-HARDENING, CLI-INIT, VERIFY-ONCE.
- `approved`, to rebuild after the owner's re-approval (17): AC-HASH-FULL, EARLY-SYNC, FIX-FIRST, GO-FIXTURE, HUMAN-ONLY, NO-BEHAVIOR-CHANGE, OWNER-COMMANDS, RELEASE-CHECK, RELEASE-EVAL, REVIEW-REUSE, SECRET-LIST, SPEC-AMEND, STATE-MERGE, STATE-SIZE, TOOL-LIVE, UPGRADE-TEST, WAIVER-STORE.
- `implementing` (1): CLI-WORKFLOW. `draft` (1): CLI-PROJECT (legacy).
- Waiting for the owner's re-approval: README-SECURITY (AC01: the Security check section moves after Commands; AC02: waiver wording).

### Branches

Every `track/*` branch is merged into `v032` except these, each one commit
("commit review findings (were gitignored)", `review.sarif` files only):
`track/achash`, `track/audit`, `track/audit2`, `track/core`, `track/guard`,
`track/initmap`, `track/release`, `track/runscope`, `track/security`,
`track/tooling`, `track/tooling2`. Merge them into `v032` (any order; they
touch different spec folders), then `track/docs` (this docs pass). Each
track has a worktree in `~/specone-wt/v032-<track>`; remove it once its
branch is merged. Once all are merged this list is empty.

### Release steps

1. Merge the branches above into `v032`.
2. Owner re-approves the amended specs (`specone state list`: every
   `spec_review` spec that was approved before).
3. Rebuild the re-approved specs; verify round (VERIFY-ONCE: one check run
   per commit).
4. Final batch review (Fable, with a standards lens); fix blockers and
   real majors.
5. Done steps (closing several specs: commit all done files once, then
   re-review and verify one by one, then move each to done).
6. `make release VERSION=0.32.0`, commit; owner runs `make release-eval`
   (and, once per release, `make security-bench` and `make tool-live`);
   then `make release-check` on a clean tree; record the result here.
7. Owner: push and open one PR, enqueue it; after the merge, tag the merge
   commit (`git tag v0.32.0 <merge-sha> && git push origin v0.32.0`).
8. Refresh the installs and the pilot projects' skill copies.

## Open follow-ups (owner)

- Trademark search (name research done: specone.io uses "SpecOne(TM)").
- Other AI tools (D0055): verified (Claude Code), integration files
  verified (Codex, Copilot), compatible (the rest). The old matrix,
  `docs/research/compat-matrix-v0.17.0.md`, was last checked at v0.17.0;
  TOOL-LIVE's [Live checks](install.md#live-checks) table replaces it once
  the owner runs `make tool-live`.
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
runs on every pull request.

## How to resume

0. `git worktree list` and `git branch --list 'track/*'`, then
   `git rev-list --count v032..<branch>` for each branch to see unmerged
   work.
1. `git status`, `git log --oneline -5`, and `gh pr list` for open PRs.
2. `specone status` for the spec table and `specone validate
   --require-tests` for problems.
3. Continue with the first open item of "Release steps" above.
4. Update this file after every step: phase, done, next, open questions.

## Links

- [PROJECT_BRIEF](PROJECT_BRIEF.md), [ROADMAP](ROADMAP.md),
  [USE_CASES](USE_CASES.md), [decisions](decisions/README.md),
  [proposals](proposals/README.md), [research](research/),
  [CHANGELOG](../CHANGELOG.md), [CONTRIBUTING](../CONTRIBUTING.md)
- [v0.24 to v0.32 detail](archive/PROGRESS-v024-v032.md),
  [full history up to 2026-12-11](archive/PROGRESS-history-2026-12.md),
  [development log before 0.1.0](history/changelog-before-0.1.0.md)
