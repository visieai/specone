---
id: SPEC-AMEND
title: Change an approved AC with one command
status: active
owner: akmamun
app: cli
code: []
tests: []
last_reviewed: 2026-12-24
---

# Change an approved AC with one command

## Purpose

Changing an approved AC takes six hand steps today: edit, History line, a move back to `spec_review`, approval, then the moves back to `implementing`. One command does every step but the owner's approval, so no step is missed.

## Requirements

- When an approved AC's text was edited, the system shall record why and send the spec back for approval.
- When the owner approves an amended spec, the system shall return to the build at the right state.

## Glossary

- **Amend**: change the text of an AC that was approved, or add a new AC, after approval.

## Acceptance criteria

### SPEC-AMEND-AC01: amend records the change and asks for approval

- **Given** a spec in `approved`, `planned`, `implementing`, `reviewing`, `verifying` or `done`, or a `draft` spec whose only record is a baseline approval (LEGACY-BASELINE), whose ACs differ from the approved `ac_hashes` (an AC changed or added)
- **When** `specone amend <ID> --note -` runs with the reason on stdin
- **Then** it adds one History line `- <today>: <AC IDs> amended: <reason>` (the changed and added AC IDs, computed from the hashes; with `--source <SRC>` the line is `- <today>: Amended by SRC: <AC IDs> amended: <reason>`, AMEND-PROOF-AC01), moves the spec to `spec_review` (through `draft` from `done`, straight from a baselined `draft`) with that reason as the note, and prints the changed AC IDs and the approve command from `specone next`
- **And** with no AC changed since approval it exits 1 with "no AC changed since approval" and writes nothing; an empty reason exits 2

### SPEC-AMEND-AC02: After approval the build resumes

- **Given** a spec that `specone amend` sent back, now approved again
- **When** `specone next <ID> --json` runs
- **Then** its command is `/specone:spec <ID>`, and the spec cannot leave `implementing` until a new red run and a later green run are recorded (CLI-WORKFLOW-AC05); when the last amend named a source with a proof (`--source`), the approval moves the spec straight to `verifying` with that proof as its green run, without a new red and green run (AMEND-PROOF-AC02)
- **And** the spec and fix skills run `specone amend` when an approved AC changed, in place of the hand steps, and never show `specone amend` to the user; the user sees only the changed ACs and the approve command

## Constraints and non-goals

- The owner's approval stays a human-only step; amend never approves.
- Non-goal: editing the AC text; the user or the agent edits `spec.md` first.
- `specone amend` is internal, like `specone state`: the skills run it, as Kiro's Refine and OpenSpec's change flow do after a requirement edit.
- After approval the build resumes from `implementing` and needs a new red run, then green (CLI-WORKFLOW-AC05).

## History

- 2026-12-22: Created (owner: v0.31 improvement, one command for an AC change).
- 2026-12-22: Review fixes: amend checks every move and the spec's validation before any write; the reason is masked in History; the Constraints line on the build after approval now matches AC02.
- 2026-12-22: Done (full lane); change note changes/2026-12-22-spec-amend.md.
- 2026-12-23: To be amended by LEGACY-BASELINE (LEGACY-BASELINE-AC06): a `draft` spec with a baseline approval is amendable; AC01 changes through `specone amend` after the owner approves LEGACY-BASELINE.
- 2026-12-23: Amended by AC-HASH-FULL-AC03: AC01 compares the ACs with the hash version the approval was made with (absent means version 1). AC text unchanged.
- 2026-12-23: SPEC-AMEND-AC01 amended: LEGACY-BASELINE covers specs whose only record is a baseline approval
- 2026-12-23: To be amended by AMEND-PROOF (AMEND-PROOF-AC01, AC02): SPEC-AMEND-AC01 gains the `--source` History line form; SPEC-AMEND-AC02 resumes the build at `verifying` with the source's proof, without a new red and green run. Applies only through `specone amend` after the owner approves AMEND-PROOF; AC text unchanged now.
- 2026-12-23: Amended by AMEND-PROOF: SPEC-AMEND-AC01 gains the `--source` History line form; SPEC-AMEND-AC02 resumes the build at `verifying` with the source's proof, without a new red and green run (AMEND-PROOF-AC01, AC02).
- 2026-12-23: SPEC-AMEND-AC01, SPEC-AMEND-AC02 amended: AMEND-PROOF adds the --source History line form and the amend path that resumes at verifying with the source's proof
- 2026-12-24: Done (full lane); change note changes/2026-12-24-spec-amend.md.
