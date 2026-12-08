fix(SKILL-TICKET): leave out a ticket value with markup

## What changed

The done step now leaves the ticket entry out of the change note and
`pr.md` when the spec's `ticket:` value contains `<`, `>` or `-->`, and
tells the user why, so markup cannot hide parts of the PR text (review
finding F3). Real ticket IDs and URLs are still copied exactly. The portable
`specone-done` copy was regenerated.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| SKILL-TICKET-AC01 | Copy a single-line ticket reference (unchanged) | `plugin/cli/tests/test_skill_done.py` |
| SKILL-TICKET-AC02 | Omit the entry when there is no ticket reference (changed: markup values) | `plugin/cli/tests/test_skill_done.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make test` | 2 (2 assertion failures) | 2026-12-08T04:44:45Z |
| green | `make test` | 0 | 2026-12-08T04:49:39Z |

## Review

This build's review: no findings (spec-compliance and security). Earlier
findings F1, F2 and F3 (minor) stay accepted by the owner; this change
addresses F3. Verify: `make test` and `make check` passed;
`specone validate --require-tests`: 0 errors.

## Waivers

Waivers: none

## Change note

[changes/2026-12-08-skill-ticket.md](changes/2026-12-08-skill-ticket.md)
