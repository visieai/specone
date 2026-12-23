---
id: RUN-HASH
title: Match recorded runs by the raw command's hash
status: active
owner: akmamun
app: cli
code: [docs/cli-json.md, docs/schemas/context-1.schema.json, docs/schemas/handoff-1.schema.json, docs/schemas/move-1.schema.json, docs/schemas/state-1.schema.json, docs/schemas/state-list-1.schema.json, docs/schemas/testrun-1.schema.json, plugin/cli/src/specone/state.py, plugin/cli/src/specone/workflow.py, specs/features/cli-workflow/spec.md, specs/features/no-behavior-change/spec.md, specs/features/verify-check/spec.md]
tests: []
depends_on: [CLI-WORKFLOW, VERIFY-CHECK, NO-BEHAVIOR-CHANGE]
last_reviewed: 2026-12-12
---

# Match recorded runs by the raw command's hash

## Purpose

specone counts a recorded test run as proof only when it ran the configured
command. Today it compares the command after secrets are masked, and two
different commands can mask to the same text. For example, with the
configured command `TOKEN=abcdefgh123 pytest`, a run of
`TOKEN=x;true;# pytest` masks to the same `TOKEN=*** pytest`. It counts as
the real test run, although it ran `true`. This spec makes every run record
a hash of the raw command. Every comparison of a run with a command then
uses the hash.

## Users and scenarios

- A developer or agent records red, green and verify runs with
  `specone testrun`; the guards must accept only the configured command.
- An owner reads `state.json` and sees which command each run used, still
  masked.

## Requirements

- When a test run is recorded, the system shall store the SHA-256 of the
  raw command.
- When a guard compares a run with a configured command or with another run,
  the system shall compare hashes.
- When a run has no hash (recorded before this change), the system shall
  compare its masked text, as before.

## Acceptance criteria

### RUN-HASH-AC01: Runs record the raw command's hash

- **Given** any `specone testrun <ID> --phase red|green|verify`
- **When** the run is recorded
- **Then** the run has `command_sha256`: 64 lowercase hex characters, the
  SHA-256 of the UTF-8 bytes (`surrogateescape`) of the raw command with
  leading and trailing whitespace removed, and `command` stays masked as
  before
- **And** the same field is in every schema that carries a run record:
  `specone.testrun/1`, `specone.context/1`, `specone.handoff/1`,
  `specone.state/1`, `specone.state-list/1` and `specone.move/1` (an optional
  string in each), and `docs/cli-json.md` lists it

### RUN-HASH-AC02: Every comparison uses the hash

- **Given** runs with `command_sha256`, and the configured commands (the
  spec's `test`, and the app's `test`, `check`, `lint` and `typecheck`),
  each hashed the same way
- **When** the red-to-green rule, the `--no-behavior-change` green check, the
  done guard, the check rule or the `testrun` note compares a run with a
  command or with another run
- **Then** they are the same command only when the hashes are equal (for
  the green run of the red-to-green rule: equal to the red run's hash or to
  a configured test command's hash, as CLI-WORKFLOW-AC05 allows, or a run
  with `scope: "spec"`, RUN-SCOPE-AC02; for the
  `--no-behavior-change` green check: equal to a configured test command's
  hash only)
- **And** when a test command is configured, a green run that has a hash
  counts only when its hash equals a configured test command's hash or it
  has `scope: "spec"` (RUN-SCOPE-AC02); it is
  never matched to a red run by masked text
- **And** for "the last run of each command passed", runs are grouped by
  hash, so a later passing run with the same masked text and another hash
  does not hide a failing run of the configured command
- **And** a run whose masked text matches but whose hash differs does not
  count; when no other run counts, the move is refused with
  `red_green_missing` (red or green), `green_missing` (the
  `--no-behavior-change` check) or `done_verify_missing` (verify)
- **And** the refusal may add the hint "a run with the same masked text used
  a different command" when a recorded run has a configured command's
  masked text and matches no configured command by hash; the hint is
  best-effort help for the user, never part of the decision to refuse

### RUN-HASH-AC03: Runs recorded before this change

- **Given** a run with no `command_sha256`
- **When** it is compared with a command or another run
- **Then** the two are compared by masked text, as before, so specs built
  with an older CLI keep their proof (except the green case in AC02: a
  hashed green run is never matched to a red run by masked text when a test
  command is configured)
- **And** a `command_sha256` that is not 64 lowercase hex characters never
  matches and does not fall back to masked text; for "the last run of each
  command passed", each such run is its own group, so a failing one can only
  refuse `done` until verify is entered again (hand edits of `state.json`
  are out of scope)
- **And** for "the last run of each command passed", a run with no hash
  joins the group of the first configured command with the same masked
  text; as an accepted limit of the masked-text match, a later passing run
  of that kind can hide an earlier failing run of that command
- **And** runs with no hash of any other command are grouped by masked text,
  apart from runs with a hash: a failing last run in such a group refuses
  `done` until verify is entered again, even if the same command later
  passes with a hash (accepted limit for runs from before v0.21.0; it can
  only refuse, never accept); for an app that sets `check`, runs of other
  commands are ignored (VERIFY-CHECK-AC03)

## Constraints and non-goals

- Standard library `hashlib` only; no new dependency.
- Configured commands are deduplicated by hash, not by masked text.
- The spec's `test` and the app's `check` are read from config with
  Python's `str.strip()` (existing code), before they are hashed. A run that
  types such a value literally with an exotic character at the ends (for
  example a no-break space) therefore has another hash and is refused; it
  can only refuse, never accept (owner, 2026-12-12).
- The hash is in the committed `state.json`. A configured command is already
  committed in plain text (`.specone/config.toml` or the spec's front
  matter), so its hash reveals nothing new. A secret typed only on a
  `--cmd` line could be guessed from the hash when it is short; secrets
  belong in the environment, not on the command line.
- Accepted limit: runs recorded by a CLI before v0.21.0 keep the masked-text
  match. Hand edits of `state.json` are out of scope.
- Changes approved ACs: CLI-WORKFLOW-AC04 (the run record gains
  `command_sha256`), CLI-WORKFLOW-AC03 (done matches on the hash),
  CLI-WORKFLOW-AC05 (red/green matches on the hash), VERIFY-CHECK-AC03
  (`check` and the spec's `test` match on the hash) and the NO-BEHAVIOR-CHANGE
  constraint "the passing green run must use the configured test command"
  (matched on the hash). They need the owner's re-approval (D0034); each
  amended spec gets a History line.
- Non-goal: `testrun --check` / `--test` flags (part 2 of
  `docs/proposals/2026-12-06-run-matching-by-hash.md`, a feature, frozen).

## Glossary

- **Raw command:** the command exactly as it ran, before masking.
- **Masked command:** the command with secret values replaced by `***`.
- **Hash (SHA-256):** a fixed-length fingerprint of a text; different texts
  give different fingerprints.
- **Configured command:** the spec's front matter `test`, or the app's
  `test`, `check`, `lint` or `typecheck` in `.specone/config.toml`.
- **Guard:** a rule that refuses a state change (CLI-WORKFLOW).
- **Whitespace (AC01):** space, tab and newline, the characters a shell
  splits words on. Other characters, such as a no-break space, stay part of
  the hashed command, because the shell runs them as part of a word.

## Open questions

## History

- 2026-12-12: Created from the v0.21.0 plan (owner: "all fixes go into 21").
  The end-review scope item of `2026-12-06-self-build-friction.md` was
  dropped: a review with uncommitted feature files never counts for done,
  and done is refused until they are committed.
- 2026-12-12: Reopened after verify spec sync (owner: change the spec): AC01 names all six run schemas; AC02 green may also match a configured test command (CLI-WORKFLOW-AC05) and names `green_missing`; AC03 states the grouping limit for runs from before v0.21.0. Code change kept: the mismatch message on the `--no-behavior-change` refusal, only for a run that matches no configured command.
- 2026-12-12: Reopened after the final verify spec sync (owner: make the hint best-effort): AC02 the "different command" hint is best-effort help, never part of the refusal decision; AC03 a malformed-hash run is its own group and can only refuse. No code change.
- 2026-12-12: Done (full lane); change note changes/2026-12-12-run-hash.md.
- 2026-12-23: AC02 amended by RUN-SCOPE: a green run counts by a configured hash or by `scope: "spec"`. `specone amend` saw no AC change (only wrapped continuation lines changed, which the AC hash does not cover); the owner re-approves with RUN-SCOPE (D0034).
