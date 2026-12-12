# specone progress

A new session must be able to continue from this file alone. Read
`CLAUDE.md` (working rules), then `docs/PROJECT_BRIEF.md`,
`docs/ROADMAP.md`, [`docs/USE_CASES.md`](USE_CASES.md) and
`docs/decisions/` as needed. The full history of this file up to
2026-12-11 (112 KB: every phase, step, owner decision and release note) is
in [archive/PROGRESS-history-2026-12.md](archive/PROGRESS-history-2026-12.md);
read it only when you need the reason behind an old choice.

## Current state (2026-12-12)

- **Release:** v0.20.0 (2026-12-12, tagged on the merge commit of PR #86;
  GitHub release published). The one before it: v0.19.0 (2026-12-11). Releases are 0.x stable
  releases (D0053, D0054); no PyPI (D0049); installs come from the
  self-hosted GitHub marketplace only.
- **Phase:** the stable 0.x line (phases of `docs/ROADMAP.md`, see the
  archive for each phase's record). New work is fixes and owner-requested
  improvements only (the owner asked for the v0.20.0 items).
- **v0.20.0 contents:** TEST-FAST, NEXT-ONE-STEP, PATTERN-PATHS, SKILL-TRIM,
  INIT-SUGGEST, APPROVE-NO-ID, plus CI checking this repo's own specs (#84) and
  leaner context data (#85).
- **v0.19.0 contents:** fixes from the second pilots (pilot report
  `docs/research/pilot-backend-2026-12-10.md`): STALE-MAIN and
  HUMAN-NEXT-STEP (#81), MAKE-RELEASE (`make release VERSION=X.Y.Z`),
  DOCS-MATCH-CLI (CI checks CLI flags and codes against
  `docs/cli-json.md`) and FRICTION-FIXES.
- **v0.18.0 contents:** SWAP-ROLLBACK-FAIL, INIT-DEFAULT-QUIET,
  FINDING-SAME-AS, FAST-START, SPEC-PR-SYNC and APPROVE-PR (shipped as
  `specone approve <ID> --pr <n>`; `approval import` was replaced before
  release), `fix/<id-lower>` build branches (`specone branch`), on-demand
  skill parts, leaner evals.
- **In flight:** the v0.21.0 batch (see "v0.21.0 plan" below), starting with:
  - ACTION-IO fix, PR #88 (branch `feat/action-io-finish`): the review
    Action rejects a `specs-path` with a backslash or a Windows drive. All
    checks green; waits for the owner to queue it. Goes in the next
    release.
  - Go support specs (GO-STACK, GO-AUDIT): approved by the owner on
    branch `specs/go`, not merged to `main` yet; planned for v0.21.0.
- **Feature freeze (owner, 2026-12-10):** the next work is fixes and
  evidence from real use only, no new features. Accepted decisions and
  approved ACs are frozen (D0034); propose changes in `docs/proposals/`.

## v0.21.0 plan (accepted by the owner 2026-12-12)

Every open fix from the proposals and minors goes into v0.21.0, with the
Go support specs; nothing open-fix is left after it. Triage of every item
(done, open fix, open feature) was checked against the code and
CHANGELOG on 2026-12-12. Specs, built one at a time (one builder per repo):

| Spec | What | Changes an approved AC |
|---|---|---|
| ACTION-IO | PR #88: Windows `specs-path` rejected | done, waits for merge |
| A REVIEW-SPECS-PATH | AC03 wording for Windows paths; regression test that a symlink at `specs-path` cannot leave the checkout (action-io follow-ups) | yes (ACTION-IO-AC03) |
| C PROOF-SCOPE | end review covers committed work only (self-build 3); runs matched by `command_sha256` (run-hash part 1) | yes (CLI-WORKFLOW-AC08, WORKFLOW-AC03/04, VERIFY-CHECK-AC03) |
| D SKILL-WORDING | project review B2, B3, B4, B5 (fix skill names a reference the copy never ships), B9, B11; spec reviewer checks Requirements against ACs (self-build 4); implementer returns `blocked` instead of a second way (one-pattern 3); implement step runs `make test-spec` while iterating and the full check only at verify (token plan) | B3 may |
| E MINORS-CLEANUP | FAST-STATUS F1 test, GUARD-COVERAGE F2, SKILL-UPGRADE F9/F13; one git helper in the CLI (v07 1); one containment helper in the review Action and its `patterns.md` (one-pattern 1, 2); MultiEdit only if the current Claude Code docs confirm the tool is gone (v07 5) | no |
| F CI-HYGIENE | skip OS runs when only docs change (ci-merge-queue); lint `evals/`; a test that review and CLI versions and pins match; `RELEASE_SHA` in `review/examples` (project review C5, C9, C10) | no |
| GO-STACK, GO-AUDIT | Go support (approved on `specs/go`) | no (new specs) |
| H METRICS-BASELINE | one measurement per build and `specone metrics summary` (token plan 1); profile the slow CLI tests; the baseline (token plan 2) is collected from the v0.21 builds themselves | yes, if a metrics AC changes |

Dropped after checking the code (2026-12-12): B APPROVE-PR-OPEN (approving
from an already merged spec PR is the normal flow, and the AC hash check
already proves the approved text is the current text; refusing PRs that
are not open would break that flow); G DOCS-SYNC (`specone verify` is
listed in `PROJECT_BRIEF.md` and `ROADMAP.md` as a Phase 2 plan next to
other unbuilt Phase 2 commands, not as a shipped command; the shipped
proposal items were closed in PR #89).

Not in v0.21.0 (features, frozen): `out_of_diff` findings (12-09 item
2), run-hash flags (part 2), `specone pr` and `scope check` (B6, B7), D9,
the moving `v0` tag, `simpler-specone`, `native-plugins`, risk-based
reviews (D0050 gate). Rejected by the owner: v07 item 4 (`next` first match). Needs repo settings from the owner: C3 (review smoke), C6 (CI on
other branches). Eval tiers (C1, C2) are an owner decision.

## Open follow-ups

- **Waiting on the owner:**
  - Merge PR #88 (ACTION-IO) and PR #89 (docs); spec A builds on #88.
  - Approve the v0.21.0 specs above when drafted (A, C and maybe D, H
    change approved ACs).
  - 41 specs written before the state machine (v0.2) still show state
    `draft` in `specone status` although they are built and tested;
    reconciling their state files is a follow-up (owner to decide).
  - Repo settings: a tag rule for `v*` tags, branch protection for `dist`,
    the variable `SPECONE_REVIEW_SMOKE=true` so the review Action runs on a
    real pull request.
  - Trademark search (name research done: specone.io uses "SpecOne(TM)").
- **Spec front matter:** done 2026-12-12: the 16 skill specs now say
  `app: cli`. `specone validate` does not warn `app_unknown` (only
  `context` does); left as is.
- **Other AI tools (D0055):** verified (full run recorded: Claude Code),
  integration files verified (Codex, Copilot) and compatible (the rest).
  macOS and Windows run in CI. Matrix:
  `docs/research/compat-matrix-v0.17.0.md`.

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
4. Pick work only from fixes and real-use evidence (feature freeze).
   Update this file after every step: phase, done, next, open questions.

## Links

- [PROJECT_BRIEF](PROJECT_BRIEF.md), [ROADMAP](ROADMAP.md),
  [USE_CASES](USE_CASES.md), [decisions](decisions/),
  [proposals](proposals/), [research](research/),
  [CHANGELOG](../CHANGELOG.md), [CONTRIBUTING](../CONTRIBUTING.md)
- [Full history up to 2026-12-11](archive/PROGRESS-history-2026-12.md),
  [development log before 0.1.0](history/changelog-before-0.1.0.md)
