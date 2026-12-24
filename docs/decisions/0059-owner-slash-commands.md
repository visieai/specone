# D0059: The owner's steps are user commands

- Status: accepted; changed by WAIVE-ONE (v0.32): accept merged into waive --type
- Date: 2026-12-23 (records OWNER-COMMANDS, shipped in v0.31.0 on 2026-12-22)
- Decided by: product owner (OWNER-COMMANDS approval)
- Changes: D0040 item 1 (the user command list)

## Context

D0040 lists the user commands. The owner's own steps were shell lines
(`! specone approve <ID>`) whose path differed by project. OWNER-COMMANDS
made them slash commands. HUMAN-ONLY keeps them for people only.

## Decision

1. Three more user commands, for the owner only:
   `/specone:approve [<id>] [--pr <n>]`, `/specone:waive <id> <finding>
   <reason>` and `/specone:accept <id> <finding>`.
2. The skills set `disable-model-invocation`, so the model cannot start
   them. They run `specone owner`, which the plugin hook refuses when an
   agent calls it (HUMAN-ONLY).
3. In other AI tools and the terminal the owner runs `specone approve`,
   `specone findings waive` and `specone findings accept`.

## Consequences

- The current user commands are D0040 item 1 plus these three.
- `specone next` names the slash command for an owner step.
