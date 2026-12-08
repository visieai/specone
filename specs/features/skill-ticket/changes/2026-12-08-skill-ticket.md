# Change note: Optional ticket reference in change note and PR text (SKILL-TICKET)

- Type: feature
- Date: 2026-12-08
- Spec: `specs/features/skill-ticket/spec.md`
- Commit range: 4abc152..HEAD

## What changed

The done step now leaves the ticket entry out of the change note and
`pr.md` when the spec's `ticket:` value contains `<`, `>` or `-->`, and
tells the user why. Such markup could hide parts of the PR text, such as the
Review and Waivers sections, from human reviewers. Real ticket IDs and URLs
never contain these characters, so they are still copied exactly.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| SKILL-TICKET-AC01 | unchanged | `plugin/cli/tests/test_skill_done.py` |
| SKILL-TICKET-AC02 | changed | `plugin/cli/tests/test_skill_done.py` |

## Decisions made during the work

- The owner approved the ticket markup guard
  (`docs/proposals/2026-12-06-ticket-markup-guard.md`, review finding F3)
  and re-approved AC02 on 2026-12-08.
- The portable `specone-done` copy was regenerated with `make skills`.
- No waivers and no forced moves.

## Follow-ups

- `specone findings scope` took the 2026-12-06 review as the base, so the
  default review diff held 200+ files from `main`; the review used the
  branch diff (`--full`). Fixed by REVIEW-BASE.
