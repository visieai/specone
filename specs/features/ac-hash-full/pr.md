fix(AC-HASH-FULL): Hash every line of an AC clause

## What changed

Approvals now hash each whole AC clause, including its wrapped lines, fenced code inside a clause and visible text after `-->` on a comment line (hash version 2). An edit anywhere inside a clause of a version 2 approval makes it stale, so `specone validate` reports `approval_stale` and the owner must approve again. Approvals made before this change keep the old check (absent or version 1) until the spec is next approved, so nothing turns stale on upgrade; an unknown hash version is stale. The lane check uses the version of the approval it clears.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| AC-HASH-FULL-AC01 | New approvals record hash version 2 | plugin/cli/tests/test_ac_hash_full.py |
| AC-HASH-FULL-AC02 | Any edit inside a clause makes a version 2 approval stale | plugin/cli/tests/test_ac_hash_full.py, review/tests/test_findings_store.py |
| AC-HASH-FULL-AC03 | Older approvals keep the old check | plugin/cli/tests/test_ac_hash_full.py, review/tests/test_review_map.py |
| AC-HASH-FULL-AC04 | The lane check uses the cleared approval's version | plugin/cli/tests/test_ac_hash_full.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=AC-HASH-FULL` (in `plugin/cli`) | 2 | 2026-12-23T05:50:47Z |
| green | `make -C ../.. test-spec SPEC=AC-HASH-FULL` (in `plugin/cli`) | 0 | 2026-12-23T05:53:21Z |
| green | `make -C ../.. test-spec SPEC=AC-HASH-FULL` (in `plugin/cli`) | 0 | 2026-12-23T07:15:30Z |
| green | `make -C ../.. test-spec SPEC=AC-HASH-FULL` (in `plugin/cli`) | 0 | 2026-12-23T11:40:27Z |
| green | `make -C ../.. test-spec SPEC=AC-HASH-FULL` (in `plugin/cli`) | 0 | 2026-12-23T17:56:16Z |
| verify | `make -C ../.. check` (in `plugin/cli`) | 0 | 2026-12-24T00:45:07Z |
| verify | `make -C ../.. test-spec SPEC=AC-HASH-FULL` (in `plugin/cli`) | 0 | 2026-12-24T00:51:08Z |

## Review

Review: 2 findings; by severity: blocker 0, major 0, minor 1, nit 1; by lens: spec-compliance 2; open 0, fixed 2, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-ac-hash-full.md](changes/2026-12-24-ac-hash-full.md)
