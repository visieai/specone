# Change note: Every JSON output matches its schema; two commands keep their exit promises (JSON-CONTRACT)

- Type: fix
- Date: 2026-12-24
- Spec: `specs/features/json-contract/spec.md`
- Commit range: 3eca73295cf4..HEAD (full lane)
- Review: no findings.

## What changed

Fixes JSON-CONTRACT-AC01 to JSON-CONTRACT-AC05. `state get`, `state set` and `state list` print only keys their schemas allow, with every field set; `findings scope` with `task_reviews` matches `findings-scope-1`; one test checks each documented command's real `--json` output against its schema; `specone superpowers hook` exits 0 when `.specone/config.toml` cannot be loaded; `specone findings add` leaves `review.sarif` and `state.json` unchanged when it exits non-zero.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| JSON-CONTRACT-AC01: State outputs match their schemas with every field set | new | plugin/cli/tests/test_json_contract.py |
| JSON-CONTRACT-AC02: findings scope allows task_reviews | new | plugin/cli/tests/test_json_contract.py |
| JSON-CONTRACT-AC03: One test checks each documented command's real output | new | plugin/cli/tests/test_json_contract.py |
| JSON-CONTRACT-AC04: superpowers hook exits 0 with an invalid config | new | plugin/cli/tests/test_json_contract.py |
| JSON-CONTRACT-AC05: findings add writes nothing when it fails | new | plugin/cli/tests/test_json_contract.py |

## Decisions made during the work

- Redundancy pass: AC05 no longer names the over-size state file (STATE-SIZE-AC06 owns it); the AC02 docs line became a Constraint.
- Review fixes: a command with no text prints nothing, not a bare newline (commit d7ba51d4); `specone.next/1` types its warnings items as `status-1` does (commit d8771ee8).
- AC01 amended in the v0.32 final audit (REVIEW-LOOP-AC02 keeps `review_fix_rounds` out of the `state list` and `state set` records); owner re-approval.
- No waivers, no forced moves, no new dependency.

## Follow-ups

- None.
