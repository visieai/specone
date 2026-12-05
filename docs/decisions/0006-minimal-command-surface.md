# 0006: A minimal set of commands; fspec runs the internal steps

- Status: accepted; amended by 0019 (adds `/fspec:fix` and `/fspec:secure`)
  and 0023 (`/fspec:help`, help visibility); partly superseded by 0031
  (no "propose a split" in `/fspec:spec`; thinner plan and implement) and
  0032 (the command surface is defined by six use cases, not four commands;
  `/fspec:kb` and `/fspec:reverse` are outside them); partly superseded by 0040 (the user commands of owner plan 2026-12-02, B)
- Date: 2026-11-30
- Decided by: product owner

## Context
The product owner asked for commands that are simple and easy to remember,
for a validate command, and for a flow where the user only gives the spec
idea and fspec handles validation, clarifying questions and the remaining
steps internally.

## Decision
Users need only four commands. Each is one short word.

| Command | What it does |
|---|---|
| `/fspec:init` | Set up fspec in a project |
| `/fspec:spec <idea or id>` | Interview, write the spec, validate it, run the product-owner review, propose a split, get approval. With an existing ID it reopens the spec for changes. |
| `/fspec:build <id>` | Everything after approval: plan, write tests, write code, review, verify, finish. Stops only at approval gates and when it needs an answer. |
| `/fspec:status` | What exists, what state it is in, what is waiting for the user |

Three more commands are available for when the user wants them:
`/fspec:validate [id]`, `/fspec:kb`, `/fspec:reverse <path>`.

The pipeline steps (plan, implement, review, verify, done) are internal
skills that `/fspec:build` runs in order. They can still be run one at a
time for debugging, but users are not expected to learn them.

CLI subcommands use the same words where both exist (`fspec init`,
`fspec validate`, `fspec status`).

## Consequences
- Replaces `writespec`, `review-spec`, `implement` and `ship` as user-facing
  names from the v0.1 brief.
- `/fspec:build` is the old `/fspec:ship`. A sequential version of it moves
  into Phase 1 (it was Phase 2) because it is now the main entry point.
