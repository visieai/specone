# Change note: Hash every line of an AC clause (AC-HASH-FULL)

- Type: fix
- Date: 2026-12-24
- Spec: `specs/features/ac-hash-full/spec.md`
- Commit range: 3eca7329..HEAD
- Review: 2 findings; by severity: blocker 0, major 0, minor 1, nit 1; by lens: spec-compliance 2; open 0, fixed 2, waived 0.

## What changed

Approvals now hash each whole AC clause, including its wrapped lines, fenced code inside a clause and visible text after `-->` on a comment line (hash version 2). An edit anywhere inside a clause of a version 2 approval makes it stale, so `specone validate` reports `approval_stale` and the owner must approve again. Approvals made before this change keep the old check (absent or version 1) until the spec is next approved, so nothing turns stale on upgrade; an unknown hash version is stale. The lane check uses the version of the approval it clears.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| AC-HASH-FULL-AC01 | new | plugin/cli/tests/test_ac_hash_full.py |
| AC-HASH-FULL-AC02 | new | plugin/cli/tests/test_ac_hash_full.py, review/tests/test_findings_store.py |
| AC-HASH-FULL-AC03 | new | plugin/cli/tests/test_ac_hash_full.py, review/tests/test_review_map.py |
| AC-HASH-FULL-AC04 | new | plugin/cli/tests/test_ac_hash_full.py |

## Decisions made during the work

- Owner decision 2026-12-23: a new hash version for new approvals; old approvals keep the old check.
- AC02 amended (owner, audit 2026-12-23): hash version 2 also covers fenced code blocks inside a clause and visible text after `-->` on a comment line; re-approved by akmamun 2026-12-23.
- Final audit fixes landed test-first (8530bf7f then ce1bbd92: only a closed comment block hides AC text; 341f7ff4 then 1c825be7: lines split at LF/CR only, comment openers after space or tab only, fences close as CommonMark does).
- Review F1 (minor, `--baseline` not on the branch) fixed with a test-only change; F2 (nit, fence inside a comment hashed) fixed. No waivers, no forced moves.

## Follow-ups

- None.
