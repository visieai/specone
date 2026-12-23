---
id: SKILL-VERIFY
title: Verify step: tests, lint, types, traceability, spec sync
status: draft
owner: akmamun
app: cli
code: [plugin/skills/verify/]
tests: [evals/verify/]
depends_on: [SKILL-REVIEW, CLI-WORKFLOW]
last_reviewed: 2026-11-30
---

# Verify step: tests, lint, types, traceability, spec sync

## Purpose

Verify is the last check before a spec is done. It proves the change works: the tests, the linter and the type checker all pass. It also proves the spec still describes the code. When the code and the spec disagree, the user decides which one to change. Verify runs inside the build flow of `/specone:spec`; users do not call it directly.

## Users and scenarios

- The build flow of `/specone:spec` reaches the verify step after review.
- A check fails, the code is fixed, and verify runs again.

## Requirements

- When verifying, the system shall run every configured check in the app folder through the CLI, so each run is recorded once, and require all of them to pass.
- When a lint or typecheck command is not configured and the app sets no `check`, the system shall record it as skipped and tell the user.
- When the code and the spec disagree, the system shall let the user choose to change the code or the spec, and never leave them out of sync.
- When verify fails 3 rounds in a row, the system shall stop and ask the user how to continue.

## Acceptance criteria

### SKILL-VERIFY-AC01: All checks pass

- **Given** a spec in `verifying` whose app has test, lint and typecheck commands in config and sets no `check` (an app with `check` follows VERIFY-CHECK-AC02)
- **When** verify runs
- **Then** each command runs once, through `specone testrun <id> --phase verify --cmd <command>`, the three started in parallel (the test command is the spec's own `test` when its front matter sets one; it runs with `--skip-proven`, so a clean passing run of it at HEAD counts as a pass), and `specone validate <id> --require-tests` runs; verify passes only when every check passes, and the spec then stays in `verifying`, ready for the done step
- **And** a missing lint or typecheck command is reported as `skipped` and the user is told; a missing test command, or a command that cannot be started, fails verify with the reason

### SKILL-VERIFY-AC02: Spec sync

- **Given** a diff with behavior that no AC describes, or an AC whose Then clause the code does not implement
- **When** verify runs
- **Then** a fresh read-only spec-compliance agent in sync mode compares the ACs with the whole branch diff (base: the merge base with `main`, found without a question); each mismatch is listed with the AC ID, or the file and line; and the owner chooses: change the code (the spec goes to `implementing`) or change the spec (the spec goes to `spec_review` and approval is cleared)

### SKILL-VERIFY-AC03: Failure loop

- **Given** a failing check
- **When** verify fails
- **Then** specone prints each failed check's command, exit code and output tail, and the spec moves from `verifying` to `implementing` through the CLI
- **And** a fix that changes behavior first gets a test that fails without it, and its red and green runs are recorded; a fix that changes no behavior (for example a lint or type fix) is committed and runs the green test run, then leaves `implementing` with `--no-behavior-change --note "verify fix <check>, no behavior change"` (CLI-APPROVE-AC04), which is logged; the step never uses `--force`
- **And** after 3 failed verify rounds in a row since the last user decision, specone stops and offers three choices: keep fixing, change the AC (back to `spec_review`), or cancel

## Constraints and non-goals

- Code that no AC needs is first reported during review (SKILL-REVIEW-AC03). Verify checks the final diff again.
- The rule for fixes that change no behavior is the same as for review fixes (SKILL-REVIEW-AC04). It is needed because a lint or type fix cannot produce a failing test, and the red-before-green guard (CLI-WORKFLOW-AC05) would otherwise refuse the move back.
- The done step relies on the CLI done guard (CLI-WORKFLOW-AC03), which runs `specone validate <id> --require-tests` again.
- Manifest and lockfile comparison against approved dependencies is Phase 2.
- When the skill changes `.specone/config.toml` (for example the test command), it tells the user to commit that change on the main branch too (or in a separate small pull request), so other branches get it.
- When `specone stack detect --test-command` keeps an existing test command (no `--replace`, CLI-STACK-AC07), the skill tells the user the command was kept and which one is in use.

## Glossary

- **Check:** one configured command (test, lint or typecheck, or the app's `check`, VERIFY-CHECK) or `specone validate`.
- **Spec sync:** the code does what the ACs say, and nothing the ACs do not say.
- **Output tail:** the last lines of a command's output, as recorded by `specone testrun`.

## Open questions

## History

- 2026-11-30: Created in Step 0.4.
- 2026-11-30: Revised after product-owner review (findings [32], [33], [50], [54]).
- 2026-11-30: Fixed cross-spec issues and trimmed (checks run once through `specone testrun`; lint/type fixes use the no-behavior-change override; merged traceability and pass into AC01; 5 to 3 ACs).
- 2026-11-30: Final consistency pass (review references now cite SKILL-REVIEW-AC03 and SKILL-REVIEW-AC04).
- 2026-12-01: ACs approved by the product owner (akmamun) to start Phase 1.
- 2026-12-01: Changed by owner-accepted recommendation (Phase 1 checkpoint UX item): Constraints: report a test command kept without `--replace`.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-7-followups.md item 13): Constraints: a config change is also committed on the main branch.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-02: Changed by the product owner (owner plan 2026-12-02 (PROGRESS sections C1, C2, C7 and D1)): AC01 runs the checks in parallel and uses the spec's own test command; AC02 the spec sync runs in a fresh agent and the base is found without a question.
- 2026-12-02: Prose only, no AC text changed (owner plan 2026-12-02 (PROGRESS section B.3)): names the build flow of `/specone:spec` and `/specone:security` instead of the removed `/specone:build` and the old `/specone:secure`.
- 2026-12-06: Renamed the state `po_review` to `spec_review` and the metrics kind `po_finding` to `spec_finding` (owner decision D0048), name only.
- 2026-12-06: Changed for D0050 item 5 (owner approval with VERIFY-CHECK): AC01 applies to apps without a `check` command; an app with `check` follows VERIFY-CHECK-AC02.
- 2026-12-07: Amended by NO-BEHAVIOR-CHANGE (D0051 item 4): AC03's no-behavior fix leaves `implementing` with `--no-behavior-change --note`, not `--force`.
- 2026-12-07: Changed by FULL-DIFF (owner-approved, project review B1): AC02's spec sync diff comes from `specone findings scope <ID> --full` (no secret files), not a raw `git diff`.
- 2026-12-13: CLI-HARDENING-AC08 masks local paths in the stored `command` and `output_tail` (`<project>`, `~`); AC text unchanged.
- 2026-12-22: Amended by FLOW-TRIM-AC04 (AC01: the test command runs with `--skip-proven`) and FLOW-TRIM-AC05 (AC02: the spec sync is skipped when the end review covers the diff). AC text unchanged.
- 2026-12-22: Amended by EARLY-SYNC-AC04: AC02's spec sync is skipped when `sync_reuse` is true (a clean sync of the same own-file diff and ACs is recorded). AC text unchanged.
- 2026-12-22: Changed by EARLY-SYNC (owner decision 2026-12-22): SKILL-VERIFY-AC02: `sync_reuse` is true when no own file changed since the recorded clean sync's commit and the ACs are the same. AC text unchanged.
- 2026-12-23: SKILL-VERIFY-AC01 updated to today's behavior before baseline approval: the test check runs with `--skip-proven` (a clean passing run at HEAD counts).
- 2026-12-23: SKILL-VERIFY-AC03 updated to today's behavior before baseline approval: a no-behavior fix is committed and leaves `implementing` with `--no-behavior-change`, never `--force`.
