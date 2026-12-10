---
id: APPROVE-PR
title: "specone approve takes a pull request; one approve command"
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/approve.py, plugin/skills/, plugin/cli/src/specone/approval.py, plugin/cli/src/specone/findings.py, plugin/cli/src/specone/guard.py]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [SPEC-PR-SYNC, FINDING-SAME-AS, CLI-APPROVE, HUMAN-ONLY]
last_reviewed: 2026-12-10
---

# specone approve takes a pull request; one approve command

## Purpose

SPEC-PR-SYNC added `specone approval import <ID> --pr <n>`, a second command
that records an approval. It returns the same fields as `specone approve` but
refuses with exit 2 and the code inside the message, while `approve` refuses
with exit 1 and a `refusals` list. FINDING-SAME-AS's `bad_same_as` also exits
2, which elsewhere means a usage error. Neither is released yet, so this change
makes them consistent before v0.18.0: one approve command, and exit 1 for data
refusals (consistency audit, 2026-12-10).

## Acceptance criteria

### APPROVE-PR-AC01: approve takes a pull request

- **Given** a spec in `spec_review` and a pull request whose head commit holds
  that spec's `spec.md` with the same ACs as the local file
- **When** the owner runs `specone approve <ID> --pr <number>`
- **Then** it applies every check SPEC-PR-SYNC defines (an approving review of
  the head commit, by a user with write, maintain or admin access who is not
  the author, same AC hash) and records the approval with `by` = that login and
  a note naming the review URL; the output is `specone.approve/1`, and
  `--pr` with `--by` is a usage error (exit 2)

### APPROVE-PR-AC02: Refusals look like approve's

- **Given** any case SPEC-PR-SYNC-AC02 refuses
- **When** `specone approve <ID> --pr <number>` runs
- **Then** it exits 1 with the refusal code in the `refusals` list, as
  `specone approve` does for its own refusals, and records nothing

### APPROVE-PR-AC03: One command only

- **Given** the CLI, its schemas and the docs
- **When** they are read
- **Then** `specone approval` no longer exists (help, `docs/cli-json.md`, the
  `approval-1` schema, skills and AGENTS templates); the HUMAN-ONLY guard
  blocks `specone approve ... --pr` for agents as it blocks `approve`

### APPROVE-PR-AC04: bad_same_as exits 1

- **Given** a `findings add` run refused with `bad_same_as`
- **When** it ends
- **Then** it exits 1 (a data refusal, like invalid finding JSON), with the
  same `specone.error/1` code and message

### APPROVE-PR-AC05: The pull request must be the spec's own

- **Given** a pull request that does not change any file in that spec's folder
  (`specs/features/<folder>/`), even if its head holds the same `spec.md`
- **When** `specone approve <ID> --pr <number>` runs
- **Then** it refuses with exit 1 and the refusal code `pr_not_for_spec`, and
  records nothing

### APPROVE-PR-AC06: Agents cannot approve a pull request on GitHub

- **Given** an AI agent in Claude Code
- **When** it runs `gh pr review` with `--approve` (or `-a`), or `gh api` with
  a request that submits a pull request review with the event `APPROVE`
- **Then** the HUMAN-ONLY guard blocks it as it blocks `specone approve`, so an
  agent cannot create the review that `approve --pr` would record as yours;
  other `gh pr review` uses (comment, request changes) are not blocked

## Constraints and non-goals

- **Amends SPEC-PR-SYNC-AC01 to AC03 and FINDING-SAME-AS-AC02** (unreleased,
  done specs): the owner's approval of this spec is that AC change (D0034).
  Nothing was released, so no deprecation step.
- The checks themselves (reviewer access, author, head commit, AC hash, data
  read through `gh` only) are unchanged; only the command shape and exit codes
  change.
- No new dependency.

## History

- 2026-12-10: Created (owner: "fold in now" after the consistency audit).
- 2026-12-10: Owner added two security fixes from SPEC-PR-SYNC's security review: the PR must change the spec's folder (AC05), and agents cannot approve a PR on GitHub (AC06).
- 2026-12-10: Done (full lane); change note changes/2026-12-10-approve-pr.md.
