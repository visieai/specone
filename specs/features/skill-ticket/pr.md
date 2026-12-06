feat(SKILL-TICKET): Optional ticket reference in change note and PR text

## What changed

A spec can now name the ticket it addresses with an optional `ticket:` line
in its front matter (an identifier such as `PROJ-123`, or a URL). The done
step copies it, exactly and as plain text, into the change note
(`- Ticket: <value>` after `- Spec:`) and into `pr.md` (`Ticket: <value>`
below the title). With no ticket, or a blank, multi-line or non-scalar
value, no Ticket entry is written; for a multi-line or non-scalar value,
done tells the user why. The portable `specone-done` skill matches.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| SKILL-TICKET-AC01 | Show a supplied ticket reference | plugin/cli/tests/test_skill_done.py |
| SKILL-TICKET-AC02 | Omit the entry when there is no ticket reference | plugin/cli/tests/test_skill_done.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| red | `cd plugin/cli && PYTHONPATH=src python3 -m unittest tests.test_skill_done -q` | 1 | 2026-12-06T08:15:31Z |
| green | same | 0 | 2026-12-06T08:20:54Z |
| red (review fix F1/F2) | same | 1 | 2026-12-06T09:47:30Z |
| green (review fix F1/F2) | same | 0 | 2026-12-06T09:52:02Z |
| verify | `make test` (981 tests) | 0 | 2026-12-06T09:59:01Z |

## Review

3 minor findings, 0 blocker, 0 major, 0 nit (task 1, spec-compliance 1,
security 1). Open 0, fixed 2 (F1, F2: non-scalar mapping value was copied),
accepted 1 (F3: raw markup in the ticket value can change how the PR body
renders; owner accepted as low risk, guard proposed in
`docs/proposals/2026-12-06-ticket-markup-guard.md`).

## Waivers

Waivers: none

## Change note

[changes/2026-12-06-skill-ticket.md](changes/2026-12-06-skill-ticket.md)
