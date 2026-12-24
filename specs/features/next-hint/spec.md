---
id: NEXT-HINT
title: The Next line is the exact text to type
status: active
owner: akmamun
app: cli
code: [plugin/skills/, docs/proposals/2026-12-14-hint-eval.md, plugin/cli/src/specone/templates/skills/specone-fix/SKILL.md, plugin/cli/src/specone/templates/skills/specone-help/SKILL.md, plugin/cli/src/specone/templates/skills/specone-init/SKILL.md, plugin/cli/src/specone/templates/skills/specone-security/SKILL.md, plugin/cli/src/specone/templates/skills/specone-spec/SKILL.md, plugin/cli/src/specone/templates/skills/specone-status/SKILL.md]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [NEXT-ONE-STEP, INIT-SUGGEST]
last_reviewed: 2026-12-18
---

# The Next line is the exact text to type

## Purpose

Claude Code can show the user's likely next prompt as grey text in the input
box. specone ends each reply with a `Next:` line so that hint is specone's next
step. A real two-turn test on 2026-12-12 showed the hint "show me the spec"
instead: the reply said "read the AC first, then run the command" and the
`Next:` line began with "if you approve". This change makes the `Next:` line the
exact, unconditional text to type.

## Requirements

- When a skill hands control to the user, the system shall end it with one `Next:` line that
  holds only the exact text the user types next.

## Glossary

- **Portable copy**: a `specone-*` `SKILL.md` rendered for tools other than
  Claude Code.
- **Agent step / human step**: a step the agent does through a skill / a step
  only the user can run (`cli_command` from `specone next`).
- **Hint**: Claude Code's grey suggested next prompt in the input box.

## Acceptance criteria

### NEXT-HINT-AC01: Show a command only when control returns to the user

- **Given** the user-facing skills and their portable copies
- **When** a skill reports progress or hands control back to the user
- **Then** each skill tells the agent, building on NEXT-ONE-STEP-AC03:
  - during an active Codex spec or fix run, progress updates have no
    `Next:` or resume command. After recorded approval, continue the selected
    lane automatically through verification and completion;
  - keep human approval, changed-criteria review and blocker gates. Ask for
    the required decision when blocked. Show the resume command for the same
    ID only when the run has stopped and resuming is the next action;
  - when handing back a command, the last line is `Next: <text>`, the step
    `specone next` gives;
  - `<text>` is exactly what the user types: the skill command for an agent
    step (`/specone:<name> ...` in the plugin, `specone-<name> ...` in
    portable copies, with one `$` prefix in Codex chat) or the human command (`! <command>`
    in Claude Code, the bare command elsewhere);
  - no condition word ("if", "first", "after") and nothing else on the line;
  - any step the user takes first (such as reading the ACs) goes above that
    line;
  - a test checks every copy

## Constraints and non-goals

- Claude Code decides the hint; this change can raise the match rate but not
  guarantee it.
- Non-goal: measuring the hint rate. Claude Code 2.1.332 sends no
  `prompt_suggestion` message headless, so an eval has nothing to count
  (docs/proposals/2026-12-14-hint-eval.md).
- No new dependency.

## History

- 2026-12-12: Created (owner: "make sure ... suggestion auto hint in prompt";
  after a test where the hint did not match).
- 2026-12-14: Reopened (owner): AC02 (hint-rate eval) dropped; headless Claude Code
  2.1.332 sends no `prompt_suggestion` message (docs/proposals/2026-12-14-hint-eval.md).
- 2026-12-14: Spec review applied: portable command form, human step outside
  Claude Code, line taken from `specone next`, Glossary.
- 2026-12-14: Done (full lane); change note changes/2026-12-14-next-hint.md.
- 2026-12-18: Proposed distinguishing progress updates from handoffs after approval.
- 2026-12-18: Done (full lane); change note changes/2026-12-18-next-hint.md.
- 2026-12-23: Amended by OWNER-COMMANDS-AC04 (owner-approved with that spec): NEXT-HINT-AC01: owner steps show `owner_command` (the slash form in Claude Code), no `! `. AC text unchanged.
