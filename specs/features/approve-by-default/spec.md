---
id: APPROVE-BY-DEFAULT
title: specone approve takes the approver's name from git
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/approve.py, README.md, docs/cli-json.md, docs/guide.md, docs/schemas/approve-1.schema.json, docs/troubleshooting.md, plugin/cli/src/specone/context.py, plugin/cli/src/specone/state.py, plugin/cli/src/specone/templates/AGENTS.md, plugin/cli/src/specone/templates/skills/specone-fix/SKILL.md, plugin/cli/src/specone/templates/skills/specone-spec/review-and-approval.md, plugin/skills/fix/SKILL.md, plugin/skills/spec/review-and-approval.md, plugin/templates/AGENTS.md]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [CLI-APPROVE]
last_reviewed: 2026-12-09
---

# specone approve takes the approver's name from git

## Purpose

The owner approves a spec's ACs with `specone approve <ID> --by "Name"`. The
name is required today, although specone already reads the owner's git
identity and stores it with every approval. Only the HUMAN-ONLY guard keeps
AI agents from approving, so typing the name adds work, not safety. This
change makes `--by` optional: without it, the approval uses the git name.

## Users and scenarios

- The owner approves with `specone approve SPEC-ID`; the approval records
  their git name.
- Someone approving under another name (a reviewer on a shared machine)
  still passes `--by "Name"`.

## Requirements

- When `specone approve <ID>` runs without a name, the system shall use the
  git `user.name` as the approver's name.

## Acceptance criteria

### APPROVE-BY-DEFAULT-AC01: The approver defaults to the git name

- **Given** a spec in `spec_review`
- **When** `specone approve <ID>` runs with no `--by`, or with a blank one
- **Then** with a git `user.name` (trimmed, not blank), the approval is
  recorded with `approval.by` equal to that name and equal to
  `approval.git.name`, as `--by "<that name>"` would record it; an explicit
  non-blank `--by` still wins; with no usable git name (git missing, outside
  a git repository, a failing `git config`, or an unset or blank
  `user.name`), it exits 2 with a message that gives the example
  `--by "Your Name"`, as today

## Constraints and non-goals

- This changes CLI-APPROVE-AC01 ("a missing or empty `--by` exits 2"): it now
  exits 2 only when no usable git name exists. Approving this spec is the
  owner's decision to make that change (D0034); the rest of CLI-APPROVE-AC01
  and its other tests stay as they are.
- The approval's checks, its refusals and its stored git identity
  (`approval.git`) do not change.
- The HUMAN-ONLY guard is unchanged: agents still cannot run `specone approve`,
  with or without `--by`.
- Every place that shows the approve command shows the short form
  `specone approve <ID>`, with `--by "<name>"` named as the option for another
  name: the CLI hints and refusals (`approve.py`, `state.py` `use_approve`,
  `context.py` next step and its `cli_command`), the spec and fix skills
  (and their portable copies), `README.md`, `docs/guide.md`,
  `docs/troubleshooting.md` and `docs/cli-json.md`. A test checks that no
  shown approve command requires `--by`.
- `specone state set ... --by` and `specone findings waive ... --by` keep
  their required name.
- No new dependency.

## Glossary

- **Approver**: the person whose name an approval records (`approval.by`).
- **HUMAN-ONLY guard**: the plugin's hook that refuses `specone approve`,
  waivers and `--force` when an AI agent runs them.
- **`spec_review`**: the state in which a spec waits for the owner's approval.

## History

- 2026-12-09: Created (owner: "yes add the --by default spec").
- 2026-12-09: Spec review applied: the CLI-APPROVE-AC01 change named for the owner's decision, blank `--by` and git failures covered, the exact fields, the list of places that show the command, glossary.
- 2026-12-09: Done (full lane); change note changes/2026-12-09-approve-by-default.md.
