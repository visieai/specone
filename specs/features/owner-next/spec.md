---
id: OWNER-NEXT
title: Owner steps name the next step of the spec they acted on
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/owner.py]
tests: []
depends_on: [OWNER-COMMANDS, SIMPLE-NEXT]
last_reviewed: 2026-12-24
---

# Owner steps name the next step of the spec they acted on

## Purpose

The owner approves spec A with `/specone:approve A`. Today the `Next:` line
names the project's next step, which can be another spec, B, that waits in
review. So the approve command does not go on with the
spec the owner just approved, and the hint in the prompt box points at the
wrong spec. In a project that also has portable skills (`.agents/skills/`),
the line even reads `the skill specone-spec <ID>`, a form for other tools,
although the owner typed a Claude Code slash command. This change makes the
`Next:` line of an owner step name the spec the owner acted on, in the
`/specone:<name>` form.

## Users and scenarios

- The owner approves one spec while another spec waits in review: the build
  of the approved spec goes on.
- The owner approves several specs at once: the `Next:` line names the first
  of them, in the order typed, that has a next step.
- The owner waives or accepts a finding: the `Next:` line names that
  finding's spec.

## Expected outcome

| Measure | Before | After |
|---|---|---|
| `Next:` lines after `/specone:approve <ID>` that name a spec other than `<ID>` while `<ID>` has a next step | 1 or more (owner report) | 0 |

## Requirements

- When an owner step (`specone owner approve|waive|accept`) succeeds or is refused, the system shall show the next step of the first spec it acted on that has one.
- When an owner step shows a next step written for other tools (`the skill specone-<name> ...`), the system shall write it as the Claude Code plugin command `/specone:<name> ...`.

## Acceptance criteria

### OWNER-NEXT-AC01: The next step is the acted-on spec's

- **Given** a project with spec A in `spec_review` and spec B in `reviewing`, where `specone next` (no ID) names B
- **When** the owner runs `specone owner approve` with the words `A`
- **Then** the text ends with the reason and the `Next:` line of `specone next A`, which is `/specone:spec A`
- **And** with the words `A C`, the `Next:` line is A's step; when A's step shows no command, it is C's; when none shows one, it is the step of `specone next` with no ID, as today
- **And** the IDs come from the inner command's result in typed order (`data.id`, or `data.results[].id`), so a folder name typed by the owner counts as its ID; an ID refused as `unknown_spec` is skipped, while a spec found but refused (for example `stale`) still counts, so `A C` with A refused shows A's step
- **And** `waive <ID> <finding>... <type> <reason>` uses the next step of that `<ID>`; after waiving one of two open blockers on `<ID>`, the line is `/specone:spec <ID>`, not `/specone:waive` (OWNER-COMMANDS-AC04)
- **And** a refused step with `--exit-zero` (`refused (exit <N>)`) shows the next step of the same spec in the same way
- **And** with no ID (with or without `--pr <N>`), the spec the approve picked (the `id` in its result) is used; when it picked no spec (`no_spec_waiting`, `several_waiting`), the project's next step is shown, as today

### OWNER-NEXT-AC02: One command form for the owner

- **Given** a project that has `.agents/skills/specone-spec/` and no `.claude/skills/specone-spec/`, so `specone next` names `the skill specone-spec <ID>`
- **When** an owner step shows its `Next:` line
- **Then** the line is `/specone:spec <ID>` (the plugin form): every `the skill specone-<name> <args>` becomes `/specone:<name> <args>`
- **And** `/specone-<name> <args>` (copied Claude Code skills, where no owner slash command exists) and any other command (such as `/speckit.specone.verify` or a launcher command) are shown unchanged
- **And** an `owner_command` (`/specone:approve ...`, `/specone:waive ...`) is shown as it is, and a human-only `cli_command` is shown with no `!` prefix, as OWNER-COMMANDS-AC04 says
- **And** exactly one `Next:` line ends the text

## Constraints and non-goals

- A spec's step "shows a command" when its `specone next <ID>` gives a non-null `owner_command`, `command` or `cli_command`, the value the owner step picks today (`_shown`).
- When the inner command did not run (a usage error, no config, an unknown action) or `specone next <ID>` fails for every acted-on spec, the project's next step is shown, as today.
- A person who runs `specone owner` in a terminal of another tool still sees the plugin form for `the skill ...` steps: `specone owner` is meant for the plugin's owner skills (OWNER-COMMANDS-AC02); in other tools the owner runs `specone approve` directly, whose text is unchanged.
- Amends OWNER-COMMANDS-AC01 ("followed by the next step as `specone next` gives it": now the step of the spec acted on) and FLOW-TRIM-AC01 (the refusal's `Next:` line, same rule); each gets a History line.
- Changes only the text after an owner step (`plugin/cli/src/specone/owner.py`); `specone next`, its JSON and `skill_ref` are unchanged, so other tools keep their own form.
- When the project's own launcher runs the owner step (the delegated path), that launcher's version decides the text; projects get this fix when they update specone. Reason: the owner chose that the project's own specone runs (2026-12-22).
- The plugin skill `approve` already continues the build when the `Next:` line is `/specone:spec <ID>` for the approved ID (FLOW-SHIP-AC01); with this fix that rule now fires when another spec waits. No skill text changes.
- Claude Code's prompt suggestion is made by a background model call and may still not appear (feature flags, telemetry, a running background task); a single, correct `Next:` line is what specone controls.

## Glossary

- **Owner step:** `specone owner approve|waive|accept`, the command behind `/specone:approve`, `/specone:waive` and `/specone:accept`.
- **Next step:** what `specone next [<ID>]` returns: a reason and a command.
- **Plugin form:** `/specone:<name>`, the slash command of the Claude Code plugin.

## History

- 2026-12-22: Created (fix) from an owner report: after `/specone:approve A` the `Next:` line named another waiting spec, B, in the other-tools form.
- 2026-12-23: Expected outcome section added with its measures (release audit); no AC text changed.
- 2026-12-23: OWNER-NEXT-AC01 amended: WAIVE-ONE: owner accept removed; waive takes a reason type; waive takes several findings
- 2026-12-23: OWNER-NEXT-AC01 amended: WAIVE-ONE (2026-12-23): accept removed; waive takes --type and several findings; help lists commands only
- 2026-12-24: Done (full lane); change note changes/2026-12-24-owner-next.md.
