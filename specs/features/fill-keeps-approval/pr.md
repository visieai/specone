fix(FILL-KEEPS-APPROVAL): map --fill never makes an approval stale

## What changed

`specone map --fill <ID>` no longer adds test files to an approved spec's
`tests` list (the approval covers it, PROOF-INPUTS); they are reported in a
new `fill.tests_left_out` field, and the done step shows them and says a new
approval is needed. `code` is filled as before; an unapproved spec is filled
as before. Found in the website pilot, where the done step's own fill made
`done` refuse with `approval_stale`.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| FILL-KEEPS-APPROVAL-AC01 | An approved spec's tests list is kept | `plugin/cli/tests/test_fill_keeps_approval.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 (2 assertion failures) | 2026-12-08T14:44:41Z |
| green | `make -C ../.. test` | 0 (1618 + 981 passed) | 2026-12-08T14:48:59Z |

The spec moved to the full lane (5 files), so red and green were recorded
again on commits. A green run after the review fix: 2026-12-08T14:56:03Z.

## Review

Findings: 0 blockers, 0 majors, 1 minor (spec-compliance: the new test class
re-ran the old fill tests), fixed by a shared `FillProject` base; security:
none. Verify: `make -C ../.. check` and the spec's test passed; `specone
validate --require-tests`: 0 errors.

## Waivers

Waivers: none

## Change note

[changes/2026-12-08-fill-keeps-approval.md](changes/2026-12-08-fill-keeps-approval.md)
