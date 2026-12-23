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
  TRACE-TIMING, SECRET-GUARD relative checks and TEST-WORKERS. The
  failing test IDs were not written down at the time; from now on each
  re-run gets its own line with the test ID.
- Batch rules (E4, E5): after the first full verify round the batch is
  frozen (only fixes for its findings).

### Spec states

Snapshot of `v032` at `c999e105` (2026-12-23, after the `track/install-short`
merge). The source of truth is `specone state list --json` on `v032`.

- `verifying` (92): every v0.32 spec, all rebuilt and end-reviewed
  (`chore(<ID>): end review after rebuild`).
- `done` (79), `draft` (34, legacy specs), `cancelled` (2: DONE-LESSON,
  REDACT-PATHS). None in `spec_review`, `approved`, `implementing` or
  `reviewing`; `specone validate` reports no `approval_stale`.
- Final audit (Fable): 43 findings, all fixed on the `track/fa-*`
  branches. The owner re-approved the amended specs (`393758fe`):
  AUDIT-INPUTS, INPUT-ROBUST, SECRET-LIST-MORE and STATE-SIZE (front
  matter `test` now `make -C ../.. test-spec SPEC=<ID>`), HUMAN-ONLY
  (AC01: the guard also refuses `specone state merge`), VERIFY-ONCE
  (AC04) and README-SECURITY (AC01, AC02); all 7 rebuilt and
  end-reviewed. CLEAN-RUN AC01 was amended (a link to a dependency folder,
  such as a linked `.venv`, is linked too) after AC-HASH-FULL's failed
  clean verify run; rebuilt and end-reviewed.
- Re-audit of the fixes: findings being fixed on the `track/ra-*`
  branches.
- Install: `docs/install.md` shortened; reference parts moved
  (`3bde4aec`). The `dist` layout was compared with the standard plugin
  layout: no change. FINISH-TOUCHES later removed the `plugin/templates`
  files no command reads: only `design.md` and `change-note.md` stay; the
  decision template is `docs/decisions/TEMPLATE.md`.

### Branches

Every `track/*` branch with work is merged into `v032`. The 11 one-commit
branches `track/achash`, `track/audit`, `track/audit2`, `track/core`,
`track/guard`, `track/initmap`, `track/release`, `track/runscope`,
`track/security`, `track/tooling` and `track/tooling2` ("commit review
findings (were gitignored)", `review.sarif` only) are **superseded**: they
hold older review rounds than the rebuilds on `v032`, and every file
conflicts (add/add). Do not merge them; delete each branch and its
worktree (`~/specone-wt/v032-<track>`). The `track/fa-*` branches hold the
final audit fixes and are merged into `v032`.

### Release steps

1. Done: all builds merged into `v032`; the superseded branches above
   are not merged.
2. Done: the owner re-approved the amended specs (Spec states).
3. Done: rebuild and end review of every re-approved spec.
4. Done: final batch audit (Fable) and its fixes. In progress: the
   re-audit fixes (`track/ra-*`), merge them into `v032`.
5. Done steps (closing several specs: commit all done files once, then
   re-review and verify one by one, then move each to done).
6. `make release VERSION=0.32.0`, commit; owner runs `make release-eval`
   (and, once per release, `make security-bench` and `make tool-live`);
   then `make release-check` on a clean tree; record the result here.
   `python3 scripts/release_check.py --changelog` already exits 0.
7. Owner: in the branch protection of `main`, replace the required check
   `os-tests (windows-latest)` with `os-tests (windows-latest, 1)` and
   `os-tests (windows-latest, 2)` (CI-SPEED; CONTRIBUTING.md), then push
   and open one PR, enqueue it; after the merge, tag the merge commit
   (`git tag v0.32.0 <merge-sha> && git push origin v0.32.0`).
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
   work (the superseded branches under "Branches" show 1: delete them).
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
