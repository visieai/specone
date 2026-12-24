feat(AMEND-PROOF): An AC amended to match built behavior reuses the amending spec's proof

## What changed

`specone amend <ID> --source <SRC>` names the spec that built the behavior an amended AC now describes. After the owner's re-approval the spec moves straight from `approved` to `verifying`; its green proof is a link (`proven_by`) to SRC's passing full-suite run. The move is guarded, and `done` waits while SRC has no such proof. Verify, the end review and the done guard still run as for any spec, so an amend that only matches AC text to built behavior no longer needs a plan, red and green rebuild.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| AMEND-PROOF-AC01 | amend names the spec that built the behavior | plugin/cli/tests/test_amend_proof.py |
| AMEND-PROOF-AC02 | Approval moves the spec straight to verifying | plugin/cli/tests/test_amend_proof.py |
| AMEND-PROOF-AC03 | The move from approved to verifying is guarded | plugin/cli/tests/test_amend_proof.py |
| AMEND-PROOF-AC04 | done waits while the source has no proof | plugin/cli/tests/test_amend_proof.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `make -C ../.. test-spec SPEC=AMEND-PROOF` | 2 | 2026-12-23T09:39:38Z |
| green (last) | `make -C ../.. test-spec SPEC=AMEND-PROOF` | 0 | 2026-12-23T11:21:37Z |

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 0, nit 1; by lens: spec-compliance 1; open 1, fixed 0, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-amend-proof.md](changes/2026-12-24-amend-proof.md)
