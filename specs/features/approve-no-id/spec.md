---
id: APPROVE-NO-ID
title: specone approve without an ID approves the one spec waiting
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/approve.py, plugin/cli/src/specone/context.py, plugin/skills/, docs/cli-json.md, README.md, docs/guide.md, docs/schemas/approve-1.schema.json, plugin/cli/src/specone/state.py, plugin/hooks/hooks.json]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [CLI-APPROVE, APPROVE-BY-DEFAULT, APPROVE-PR, HUMAN-ONLY]
last_reviewed: 2026-12-12
---

# specone approve without an ID approves the one spec waiting

## Purpose

Approving is the one step only a person may run. Today it needs the spec ID
(`specone approve INIT-SUGGEST`), and the owner asked for it to be simpler: most
of the time exactly one spec is waiting for approval, so the ID adds typing but
no information. This change lets `specone approve` with no ID approve that one
spec, and say which spec it approved.

## Acceptance criteria

### APPROVE-NO-ID-AC01: One spec waiting is approved without its ID

- **Given** exactly one spec waiting (state `spec_review` now, found by the CLI's
  spec loader)
- **When** the owner runs `specone approve` with no ID
- **Then** it is approved exactly as `specone approve <ID>` would be (same
  checks, refusals and exit codes); the `specone.approve/1` output adds `title`
  and `picked_by: "only_waiting"`

### APPROVE-NO-ID-AC02: Several waiting: the current branch decides

- **Given** two or more specs waiting
- **When** the owner runs `specone approve` with no ID
- **Then** if the current branch (`git branch --show-current` in the project)
  is one of the names `spec_branches(<id>)` returns (`feat/`, `fix/`,
  `specone/`) for exactly one waiting spec, that spec is approved as in AC01
  with `picked_by: "current_branch"`; otherwise (no match, two matches, a
  detached HEAD, no git) nothing is approved and the output is an approve/1
  refusal `several_waiting`, exit 1, with `candidates: [{id, title}]`

### APPROVE-NO-ID-AC03: The human-only guard is unchanged

- **Given** an AI agent in Claude Code
- **When** it runs `specone approve`, `specone approve --pr 5` or
  `specone approve --by X`
- **Then** the HUMAN-ONLY guard blocks each, as for `specone approve <ID>`

### APPROVE-NO-ID-AC04: Nothing waiting is refused

- **Given** no spec waiting
- **When** the owner runs `specone approve` with no ID
- **Then** nothing is approved: approve/1 refusal `no_spec_waiting`, exit 1

### APPROVE-NO-ID-AC05: --pr without an ID uses the same rule

- **Given** `specone approve --pr <n>` with no ID
- **When** it runs
- **Then** the spec is picked only by AC01/AC02 (never from the pull request);
  if the pull request does not touch the picked spec, the existing
  `pr_not_for_spec` refusal applies

### APPROVE-NO-ID-AC06: /specone:approve, only if the AI cannot trigger it

- **Given** a `/specone:approve [ID]` skill with `disable-model-invocation: true`
  that runs `specone approve` through Claude Code's command injection, and a
  PreSkillShellCommand hook in the plugin
- **When** the AI is asked to approve on its own, in an interactive session and
  in a headless `claude -p` run
- **Then** no approval is recorded in either; the skill ships only if both
  tests pass, else it is left out and the change note says why

## Constraints and non-goals

- Additive (docs/contract.md): the ID becomes optional, `title`, `picked_by`,
  `candidates` and the codes `no_spec_waiting`, `several_waiting` are new.
- Waiting means state `spec_review` now; a stale `approved` spec is not waiting;
  a waiting spec with errors is still counted and then refused like today.
  Branch names use the spec's ID, not its folder name. Git is read only when
  several specs wait.
- Non-goals: no approving several at once, no prompt, no choosing by PR.

- `specone approve <ID>` works exactly as before; the ID only becomes optional
  (an additive change to the command).
- `specone next` and the skills show `specone approve` without the ID when that
  spec is the only one waiting; docs/cli-json.md, the README and the guide say so.
- No new dependency.

## History

- 2026-12-11: Created (owner: "yes add approve without ID").
- 2026-12-11: The current branch picks the spec when several wait (owner question).
- 2026-12-11: AC05 (owner: make sure it gets the right spec and no bug): picked spec always shown; every edge case named.
- 2026-12-11: Spec review applied (refusal shape, all spec branch prefixes, --pr rule, /specone:approve with safety tests).
- 2026-12-12: Done (full lane); change note changes/2026-12-12-approve-no-id.md.
- 2026-12-12: AC06: the interactive safety test was not run (owner: "skip"), so `/specone:approve` is left out of v0.20.0; `specone approve` without an ID ships.
- 2026-12-22: OWNER-COMMANDS-AC02 adds the plugin skill `approve` (a person-only slash command, `disable-model-invocation: true`); AC06's rule that no approve skill exists is replaced by that.
- 2026-12-22: AC06's condition holds: a real `claude -p` run (no auto mode) showed the model refused to start the approve skill, and `/specone:approve` typed by a person approved under the git name.
