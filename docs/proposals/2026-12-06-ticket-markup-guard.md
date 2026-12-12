# Ticket value markup guard (SKILL-TICKET follow-up)

**Status: accepted and built (SKILL-TICKET AC02, released in v0.15.1,
2026-12-08).** First proposed 2026-12-06; the owner accepted finding F3 of
SKILL-TICKET as low risk and asked for this proposal. Changing it reopens the approved
SKILL-TICKET-AC02 (D0034).

## Problem

The done step copies the spec's `ticket:` value into `pr.md` and the change
note as plain text, with no escaping (owner choice, SKILL-TICKET). A single
line holding raw HTML or Markdown can change how the PR body looks on GitHub:

- an unclosed `<!--` hides the `## Review` and `## Waivers` proof sections
  from human reviewers;
- `<img src=...>` loads an outside image;
- `@name` pings a person, and `Fixes #N` closes an issue on merge.

GitHub sanitizes the HTML, so no script runs (no XSS). The spec author is
usually the PR author and could edit `pr.md` anyway, so the risk is small.

Source: security review finding F3 (`pr-body-markup-injection`, CWE-116) at
`plugin/skills/done/SKILL.md:101`.

## Proposal

Treat a value that contains `<`, `>` or `-->` like a multi-line value: the
done step leaves the Ticket entry out and tells the user why. A real ticket
identifier or URL never needs these characters, so normal values are not
affected and the "copied exactly" rule stays.

Change: one sentence in SKILL-TICKET-AC02's Given and in the done skill's
step 2, plus one contract test in `plugin/cli/tests/test_skill_done.py`.

## Not proposed

- Escaping or backtick-wrapping the value: changes the owner's plain-text
  choice and the exact-copy rule.
- Filtering `@` mentions or closing keywords: these are valid in some ticket
  formats and in normal PR text.

## Decision needed

Approve the change (reopen SKILL-TICKET, edit AC02, approve it again), or
keep the current behavior.
