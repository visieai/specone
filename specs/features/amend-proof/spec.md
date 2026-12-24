---
id: AMEND-PROOF
title: An AC amended to match built behavior reuses the amending spec's proof
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/amend.py, plugin/cli/src/specone/approve.py, plugin/cli/src/specone/state.py, plugin/cli/src/specone/workflow.py, plugin/cli/src/specone/shared_proof.py, plugin/skills/spec/reopen.md, plugin/cli/src/specone/templates/skills/, docs/PROJECT_BRIEF.md, docs/cli-json.md, docs/schemas/amend-1.schema.json, docs/schemas/approve-1.schema.json, docs/schemas/state-1.schema.json, docs/guide.md]
test: make -C ../.. test-spec SPEC=AMEND-PROOF
tests: [plugin/cli/tests/]
depends_on: [SPEC-AMEND, AMENDED-BY, GREEN-ONCE, VERIFY-ONCE, CLI-STATE, CLI-APPROVE, CLI-WORKFLOW]
last_reviewed: 2026-12-24
---

# An AC amended to match built behavior reuses the amending spec's proof

## Purpose

Approved ACs are frozen (D0034). When a later spec changes behavior that an older spec's AC describes, the older AC is amended with `specone amend` and approved again. Today that spec then goes through the whole build again: plan, implement, a new red run and a green run (SPEC-AMEND-AC02). But the code it describes was already built and proved by the later spec. In the v0.32 batch this rebuild ran for each amended spec ("rebuild after amend" commits) with no code change. This spec adds an amend path. `specone amend <ID> --source <SRC>` names the spec that built the behavior. After the owner's re-approval, the spec moves straight to `verifying`. Its green proof is a link to SRC's passing full-suite run in `state.json` (`proven_by`). Verify, the end review and the done guard still run as for any spec.

## Expected outcome

| Measure | Before | After |
|---|---|---|
| Build steps after an amend that only matches the AC text to built behavior | plan, implement, red run, green run, review, verify | verify and the end review only |
| Red and green runs recorded for such an amended spec | at least 2 | 0 (one linked `proven_by` green run) |
| Amended specs that reach `done` without a verify run at HEAD and an end review | 0 | 0 |

How measured: CLI tests for AC01 to AC04; in the next batch, count the amended specs that went through `approved` to `verifying` and their red and green runs in `state.json`.

## Users and scenarios

- FLOW-SHIP changed how CLI-TRACE-AC04 works and is green. The agent edits CLI-TRACE-AC04 to match and runs `specone amend CLI-TRACE --source FLOW-SHIP`. The owner approves; CLI-TRACE is in `verifying` with a green run `proven_by: "FLOW-SHIP"`. Verify and the end review run; then done.
- The amending spec has no passing full-suite run yet: `amend --source` is refused; the agent waits, or amends without `--source` (the normal path).
- The amending spec is sent back to `implementing` after the amend: the amended spec cannot reach `done` until the amending spec has a new proof.

## Requirements

- When `specone amend` gets `--source <SRC>`, the system shall name SRC in the History line and in the state history, and refuse when SRC has no proof.
- When the owner approves a spec whose last amend named a source with a proof, the system shall move the spec on to `verifying` and record a green run linked to that proof.
- If the source's proof is missing when the spec is approved, then the system shall leave the spec in `approved` and say why.
- When an amended spec on the amend path moves to `done`, the system shall refuse while its source has no proof.

## Acceptance criteria

### AMEND-PROOF-AC01: amend names the spec that built the behavior

- **Given** a spec X that `specone amend` accepts (SPEC-AMEND-AC01), with changed ACs, and a spec SRC whose proof (see Glossary) exists
- **When** `specone amend X --source SRC --note - --json` runs with the reason on stdin
- **Then** it does what SPEC-AMEND-AC01 does, except that the History line is `- <today>: Amended by SRC: <AC IDs> amended: <reason>` (an amend line AMENDED-BY-AC01 reads), and the history entry of the move to `spec_review` has `amend_source: "SRC"`
- **And** the result has `source: "SRC"` and `proof` (SRC's run that counts), and the text says the spec goes to `verifying` after approval
- **And** it exits 1 and writes nothing when SRC is not a spec of the project, is X itself, is `cancelled`, or has no proof run; the message names the case and says "amend without --source to rebuild"
- **And** without `--source` nothing changes (SPEC-AMEND-AC01, AC02)

### AMEND-PROOF-AC02: Approval moves the spec straight to verifying

- **Given** spec X in `spec_review` whose last move into `spec_review` has `amend_source: "SRC"`
- **When** the owner runs `specone approve X` and the approval is recorded (CLI-APPROVE-AC01)
- **Then** in the same command the spec moves from `approved` to `verifying` with the note `amend proof from SRC`; that history entry has `amend_source: "SRC"`
- **And** in the same write X's `state.json` gets one `green` run with `proven_by: "SRC"`, copying SRC's proof run as GREEN-ONCE-AC01 copies a source run, and `move_index` set as for a run recorded right after that move (the history length then, so the run counts since the spec entered `verifying`)
- **And** the approve result has `amend_proof` (the new run) and `state` `verifying`; `specone next X` then gives `/specone:spec X`, whose verify step runs as for any spec
- **And** the approval is written first: when SRC has no proof at that moment, or the second move cannot be written, X stays in `approved`, the result has `amend_proof: null` and the text says why and that the build goes on as usual (plan, implement, red, green), or that `specone state set X verifying` retries once SRC has a proof (AC03)

### AMEND-PROOF-AC03: The move from approved to verifying is guarded

- **Given** a spec X in `approved`
- **When** `specone state set X verifying` runs, or the move of AC02 is tried
- **Then** the move is allowed only when the last move of X into `spec_review` has `amend_source`, X has not been in `planned` or `implementing` since then, and SRC has a proof; then it does what AC02 does
- **And** otherwise it is refused with `amend_proof_missing`, which `--force` cannot override, whose message names the missing part, and nothing is written
- **And** every other move keeps the transition table of CLI-STATE-AC01

### AMEND-PROOF-AC04: done waits while the source has no proof

- **Given** spec X that entered `verifying` through AC02 or AC03 and has not entered `implementing` since
- **When** X moves to `done`
- **Then** the done guard also checks that SRC has a proof now (the same rule as AC01, so a SRC sent back to `implementing` has none until its new green or verify run)
- **And** without one, the move is refused with `amend_source_open`, naming SRC and its state, next to the other done refusals (CLI-WORKFLOW-AC03)
- **And** the verify run at HEAD and the end review stay required as for any spec (CLI-WORKFLOW-AC03, VERIFY-CHECK-AC03)
- **And** after X went back to `implementing` (for example the spec sync or the end review found code that does not match), it follows the normal path, red then green (CLI-WORKFLOW-AC05), and AC04 no longer applies

## Constraints and non-goals

- Proof strength: the amend path skips only plan, implement and the red-green pair, which prove new code; an amend with `--source` adds no code. The green proof is SRC's clean passing run of a full command of X's app, so it covered X's tests. A spoiled run (VERIFY-ONCE) never counts. Verify at HEAD, the spec sync, the end review and every done check still run. The new move is non-forceable. So no proof is weaker than today.
- Proof rule (Glossary): SRC is not `cancelled`, and has a proof run: its newest `green` or `verify` run since SRC last entered `implementing` with `matched` true, `dirty` false, no `proven_by`, no `scope`, whose `command_sha256` and `cwd` equal the app `test` or the app `check` of X (run in X's app folder), with no failed green or verify run of that command and `cwd` at its commit in any spec, and every `state.json` readable. GREEN-ONCE's source and spoil code is reused. The run need not be at HEAD: verify runs at HEAD before done.
- A spec-scoped run of SRC (`scope: "spec"`) never counts: it ran only SRC's tests, not X's.
- An amend that changes behavior takes the normal path: amend without `--source`. If `--source` was used anyway, the spec sync in verify (EARLY-SYNC) or the end review finds the gap and sends X back to `implementing` (AC04, last clause). The owner sees the source in the History line before approving.
- The spec skill's reopen step (`plugin/skills/spec/reopen.md`, and its portable copy) passes `--source <SRC>` only when the AC edit describes behavior SRC already built and proved, as SRC's spec names in its "Amends" line; never for a fix or a new behavior. Skill text only, no AC.
- Both lanes: the amend path is the same in the full and the quick lane.
- The approve step stays human-only; this spec adds a move inside `specone approve`, not a new approval. `approve --pr` and several IDs behave the same per spec.
- Standard: Kiro and OpenSpec rewrite a spec when a change is archived and keep no test proof; Spec Kit has no amend step. GitHub required checks reuse a check result per commit; here the proof is linked per spec instead.
- `amend_source` is an optional history-entry field in `docs/schemas/state-1.schema.json`; `source` and `proof` are optional fields of `specone.amend/1`; `amend_proof` is an optional field of `specone.approve/1`. `docs/cli-json.md` lists them. The move `approved` to `verifying` is added to the transition table in `docs/PROJECT_BRIEF.md` section 5, marked as the amend path.
- Amends, each through `specone amend` and the owner's approval once this spec is approved: SPEC-AMEND-AC01 (the `--source` History line form), SPEC-AMEND-AC02 (with a source, the build resumes at `verifying`, without a new red and green run) and CLI-STATE-AC01 (the table gains the guarded `approved` to `verifying` move). Each has a History line now.
- Tests: 1-2 per Then/And clause; no repeated cases; no layout checks.
- No new dependency and no new command; one new flag, `amend --source`.

## Glossary

- **Amend path**: the build of a spec amended with `--source`: approved, then verifying, then done.
- **Source (SRC)**: the spec that built and proved the behavior the amended AC now describes.
- **Proof**: the run of SRC that counts for X, as defined in Constraints ("Proof rule").
- **Full command**: the app's `test` or `check` in `.specone/config.toml`, which run the whole suite.
- **Spoiled**: a run that no longer counts because a failed run of its command exists at its commit, or a `state.json` cannot be read (VERIFY-ONCE).

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-23: Created (owner: all 8 improvements in v0.32; owner decision 2026-12-23: an amended spec needs a proof link and the end review before done).
- 2026-12-23: AC02: `move_index` wording made exact: the history length right after the move, as every recorded run gets (review F1).
- 2026-12-23: AMEND-PROOF-AC02 amended: AC text aligned with the code after the v0.32 integration (merge fixes, 2026-12-23)
- 2026-12-24: Done (full lane); change note changes/2026-12-24-amend-proof.md.
