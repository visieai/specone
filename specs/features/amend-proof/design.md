# Design: An AC amended to match built behavior reuses the amending spec's proof (AMEND-PROOF)

## Host plan

None.

## Approach

One helper, `amend_proof(project, spec, source_id)` in `shared_proof.py`,
applies the proof rule: SRC is another, not `cancelled` spec; every
`state.json` is readable (`all_runs`); SRC's newest `green` or `verify` run
since it last entered `implementing` that is matched, clean, has no
`proven_by` or `scope`, has the `command_sha256` of X's app `test` or
`check` and X's app folder as `cwd`, and no failed run of it at its commit
in any spec (`failed_by`). It returns the run or the reason.

`specone amend --source` checks it before any write, then passes a
`mutate` that adds `amend_source` to the move into `spec_review`; the
History line becomes `Amended by SRC: ...`. The transition table gains
`approved -> verifying`; a non-forceable guard `amend_proof_missing` allows
it only on the amend path (last `spec_review` entry has `amend_source`, no
`planned` or `implementing` since, SRC has a proof). One mutate helper
(`amend_mutate`) records `amend_source` on the move and appends the
`proven_by` green run (`reused_record`), used by `state set` and by
`specone approve` right after the approval is written. The done guard adds
`amend_source_open` (forceable, like the other done refusals) while X is on
the amend path and SRC has no proof. Rejected: a new state or command.

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/src/specone/shared_proof.py` | `amend_proof`, `amend_source`, `amend_mutate` | AMEND-PROOF-AC01, AMEND-PROOF-AC02, AMEND-PROOF-AC03, AMEND-PROOF-AC04 |
| `plugin/cli/src/specone/amend.py` | `--source`, History line, `source`/`proof` in result | AMEND-PROOF-AC01 |
| `plugin/cli/src/specone/approve.py` | second move to `verifying`; `amend_proof` in result | AMEND-PROOF-AC02 |
| `plugin/cli/src/specone/state.py` | table gains `approved -> verifying`; `state set` passes the mutate | AMEND-PROOF-AC03 |
| `plugin/cli/src/specone/workflow.py` | `amend_proof_missing` guard; `amend_source_open` done refusal | AMEND-PROOF-AC03, AMEND-PROOF-AC04 |
| `docs/schemas/*.schema.json`, `docs/cli-json.md`, `docs/PROJECT_BRIEF.md`, `docs/guide.md` | new optional fields; table row | AMEND-PROOF-AC01, AMEND-PROOF-AC02, AMEND-PROOF-AC03 |
| `plugin/skills/spec/reopen.md` and portable copy | `--source` only for built and proved behavior | AMEND-PROOF-AC01 |
| `plugin/cli/tests/test_amend_proof.py` | New tests | all |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python standard library | 3.11+ | already used by `shared_proof.py` |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for AMEND-PROOF-AC01, AMEND-PROOF-AC02, AMEND-PROOF-AC03 and AMEND-PROOF-AC04 (covers: AMEND-PROOF-AC01, AMEND-PROOF-AC02, AMEND-PROOF-AC03, AMEND-PROOF-AC04)
- [x] 1.2 Proof rule, `amend --source`, the guarded move, approve's second move and the done check (covers: AMEND-PROOF-AC01, AMEND-PROOF-AC02, AMEND-PROOF-AC03, AMEND-PROOF-AC04; reuse: `all_runs` (plugin/cli/src/specone/shared_proof.py:50), `failed_by` (plugin/cli/src/specone/shared_proof.py:97), `reused_record` (plugin/cli/src/specone/shared_proof.py:172), `implementing_start` (plugin/cli/src/specone/workflow.py:1121))
- [x] 1.3 Schemas, docs, reopen skill text; amends of SPEC-AMEND and CLI-STATE (covers: AMEND-PROOF-AC01, AMEND-PROOF-AC02, AMEND-PROOF-AC03; reuse: `add_history` (plugin/cli/src/specone/amend.py:50), `make skills` (Makefile))
