# Change note: Optional ticket reference in change note and PR text (SKILL-TICKET)

- Type: feature
- Date: 2026-12-06
- Spec: `specs/features/skill-ticket/spec.md`
- Commit range: 8b53b85..HEAD

## What changed

A spec can now name the ticket it addresses with an optional `ticket:` line
in its front matter, such as `ticket: PROJ-123` or a ticket URL. When it is
set, the done step writes `- Ticket: <value>` in the change note, right
after the `- Spec:` line, and `Ticket: <value>` right below the title of
`pr.md`. The value is copied exactly, as plain text. With no `ticket:`, or a
blank, multi-line or non-scalar value (a list or mapping), neither file gets
a Ticket entry; for a multi-line or non-scalar value, done tells the user
why. The portable `specone-done` skill has the same rule.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| SKILL-TICKET-AC01 | new | plugin/cli/tests/test_skill_done.py |
| SKILL-TICKET-AC02 | new | plugin/cli/tests/test_skill_done.py |

## Decisions made during the work

- Value format: a ticket identifier or a URL; shown as plain text, never
  rewritten as a Markdown link (owner akmamun, 2026-12-06).
- Spec review split the single AC into AC01 (value present) and AC02
  (absent), with edge cases; the owner approved both (akmamun, 2026-12-06).
- Review finding F3 (`pr-body-markup-injection`, minor, security): raw
  markup in the value can change how the PR body renders. Accepted by the
  owner as low risk (akmamun, 2026-12-06); a guard is proposed in
  `docs/proposals/2026-12-06-ticket-markup-guard.md`.
- Review findings F1/F2 (non-scalar mapping values were copied): fixed.
- The spec's front matter got `test: make test`, because its app `plugin`
  has no `[[apps]]` entry and so no test command. No forced moves.

## Follow-ups

- Decide the markup guard proposal (reopens AC02).
- Add `plugin` to `[[apps]]` in `.specone/config.toml`, or move the skill
  specs to the `cli` app, so context, stack and verify find a test command.
