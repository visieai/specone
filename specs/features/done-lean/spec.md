---
id: DONE-LEAN
title: The done step needs no second review and verify runs tests once
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/workflow.py, plugin/skills/verify/SKILL.md, plugin/skills/done/SKILL.md, docs/cli-json.md, docs/schemas/testrun-1.schema.json, plugin/cli/src/specone/templates/skills/specone-done/SKILL.md, plugin/cli/src/specone/templates/skills/specone-verify/SKILL.md]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [VERIFY-CHECK, HARDENING, SKILL-DONE]
last_reviewed: 2026-12-24
---

# The done step needs no second review and verify runs tests once

## Purpose

Two steps repeat work on every build. The done step writes its own files (the
spec's status and History, `pr.md`, the change note, the spec's pattern file),
and the done guard then counts them as unreviewed changes, so the review has to
be recorded again (one build on 2026-12-11 spent many turns on this). And verify
runs the app's `check` and then the spec's `test` again, so a project whose
`check` already runs the tests runs them twice (VERIFY-CHECK-AC02). This change
removes both repeats without weakening the proof.

## Requirements

- When only done-step files changed since the end review, the system shall
  treat the review as current.
- When the spec's `test` already passed at the current commit, with no later
  failure of it, the system shall not run it again at verify.

## Glossary

- **Done-step files**: the files the done step writes, listed in AC01.
- **End review**: the spec-compliance and security review recorded before
  verify; the done guard (CLI-WORKFLOW-AC03) needs it at HEAD.
- **Feature file**: any file that is not a runtime file (`.specone/**` except
  `.specone/config.toml`, caches, `review.sarif`), as in HARDENING.
- **Proving run**: the earlier passing run AC02 accepts as the `test` proof.

## Acceptance criteria

### DONE-LEAN-AC01: Done-step files do not make the review stale

- **Given** a spec whose end review is recorded, after which only done-step
  files changed or were committed: the spec's own `spec.md` with the same AC
  hashes, its `pr.md`, its `changes/*.md`, its `state.json` and `metrics.json`,
  and its own pattern file `.specone/knowledge/apps/<app>/patterns/<id-lower>.md`
- **When** the spec is moved to `done`
- **Then** `done_review_missing` is not raised for those files; any other
  feature file, the config, or a change to the ACs or test fields
  (`ac_sha256`, HARDENING-AC03) still raises it as today

### DONE-LEAN-AC02: Verify runs the spec's test only when needed

- **Given** a spec in `verifying` whose app sets `check`
- **When** verify runs
- **Then** it runs `check` once, and runs the spec's front matter `test` only
  when no `green` or `verify` run with the same `command_sha256` (RUN-HASH)
  passed at the current commit with `dirty` false; the done guard accepts that earlier passing run as the
  `test` proof (amends VERIFY-CHECK-AC02 and AC03)
- **And** a passing run counts as the proof only when no later `green` or
  `verify` run of the same command failed, and only `green` runs since the
  spec last entered `implementing` and `verify` runs since it last entered
  `verifying` count
- **And** `specone testrun <id> --phase verify --cmd "<test>" --skip-proven`
  exits 0 without running the command and records nothing when such a run
  exists, printing `skipped: "proven"` and the proving run as `proof`; with
  no such run it runs the command as without the flag; with `--phase green`
  it works as GREEN-ONCE-AC01 says; with `--phase red` it is a usage error
  (exit 2)

## Constraints and non-goals

- Amends VERIFY-CHECK-AC02/AC03; the owner's approval of this spec is that
  change (D0034).
- The review still covers every code, test and doc change; only the files the
  done step itself writes are exempt.
- No new dependency.
- AC01 extends HARDENING-AC03 for the done guard only; `findings scope` is
  unchanged.
- An app without `check` keeps verify as today; `--skip-proven` skips only
  when `check` is set and the command is the spec's `test`.
- The done step's `specone map --fill` never changes an approved spec's
  `tests:` (FILL-KEEPS-APPROVAL-AC01), so it keeps the AC hash.

## History

- 2026-12-12: Created (owner: "not do any redundant things that make user burn
  much token").
- 2026-12-14: Reopened at verify (owner, spec sync): AC02 names the proof
  rules the code needs (no later failed run, the run window) and that
  `--skip-proven` works with `--phase verify` only.
- 2026-12-14: Spec review applied: exact hash and file terms, run matching
  and window, skip output, Glossary, Constraints.
- 2026-12-14: Done (full lane); change note changes/2026-12-14-done-lean.md.
- 2026-12-22: Amended by FLOW-TRIM-AC04: `testrun --skip-proven` reuses a proven run also when the app sets no `check`; the proof rules stay. AC text unchanged.
- 2026-12-22: Amended by VERIFY-ONCE: AC02 `testrun --skip-proven` records a `proven_by` verify run when the proof comes from another spec's clean run of the same command and `cwd` at HEAD (owner approval of VERIFY-ONCE, D0034). AC text unchanged.
- 2026-12-22: Amended by DONE-SHARED-FILES: DONE-LEAN-AC01: shared batch files (`docs/PROGRESS.md`, any spec's `pr.md`, `changes/*.md`, state and metrics, another spec's `spec.md` with unchanged AC and test-field hashes) keep the verify run and end review at HEAD; this replaces the Constraint "only the files the done step itself writes are exempt" (owner approval of DONE-SHARED-FILES, D0034). AC text unchanged.
- 2026-12-22: Amended by REVIEW-REUSE: AC01's end review counts at HEAD also when no file changed since each lens's commit is under the spec's `code`, `tests` or folder (owner approval of REVIEW-REUSE, D0034). AC text unchanged.
- 2026-12-22: Changed by DONE-SHARED-FILES (owner decision 2026-12-22): DONE-LEAN-AC01: `docs/PROGRESS.md` is no longer a shared file, and shared batch files keep only the verify run at HEAD; the end review follows REVIEW-REUSE-AC03. AC text unchanged.
- 2026-12-23: To be amended by GREEN-ONCE (GREEN-ONCE-AC01): DONE-LEAN-AC02's `--skip-proven` also works with `--phase green`. Applies only through `specone amend` after the owner approves GREEN-ONCE; AC text unchanged now.
- 2026-12-23: Amended by GREEN-ONCE (GREEN-ONCE-AC01): AC02's `--skip-proven` works with `--phase green` as GREEN-ONCE-AC01 says; only `--phase red` stays a usage error (owner approval of GREEN-ONCE, D0034).
- 2026-12-24: Done (full lane); change note changes/2026-12-24-done-lean.md.
