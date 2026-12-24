# Change note: An AC amended to match built behavior reuses the amending spec's proof (AMEND-PROOF)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/amend-proof/spec.md`
- Commit range: 3eca7329..HEAD (on v032)
- Review: 1 finding; by severity: blocker 0, major 0, minor 0, nit 1; by lens: spec-compliance 1; open 1, fixed 0, waived 0.

## What changed

`specone amend <ID> --source <SRC>` names the spec that built the behavior an amended AC now describes. After the owner's re-approval the spec moves straight from `approved` to `verifying`; its green proof is a link (`proven_by`) to SRC's passing full-suite run. The move is guarded, and `done` waits while SRC has no such proof. Verify, the end review and the done guard still run as for any spec, so an amend that only matches AC text to built behavior no longer needs a plan, red and green rebuild.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| AMEND-PROOF-AC01 | new | plugin/cli/tests/test_amend_proof.py |
| AMEND-PROOF-AC02 | new | plugin/cli/tests/test_amend_proof.py |
| AMEND-PROOF-AC03 | new | plugin/cli/tests/test_amend_proof.py |
| AMEND-PROOF-AC04 | new | plugin/cli/tests/test_amend_proof.py |

## Decisions made during the work

- AC02 was amended during the v0.32 integration to match the built behavior (merge fixes, 2026-12-23).
- SPEC-AMEND was amended for the new `--source` path.
- No waivers and no forced moves.

## Follow-ups

- F1 (nit, open): `amend-proof-move-index` wording.
