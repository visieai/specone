---
id: SPEC-PR-SYNC
title: A GitHub review of a spec pull request approves the spec
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/approve.py, plugin/cli/src/specone/guard.py, docs/cli-json.md, docs/proposals/2026-12-09-spec-pr-approval.md, docs/proposals/2026-12-09-spec-pr-sync-follow-ups.md, docs/schemas/approval-1.schema.json, docs/troubleshooting.md, plugin/cli/ARCHITECTURE.md, plugin/cli/src/specone/approval.py, plugin/cli/src/specone/templates/AGENTS.md, plugin/cli/src/specone/templates/skills/specone-fix/SKILL.md, plugin/cli/src/specone/templates/skills/specone-security/SKILL.md, plugin/cli/src/specone/templates/skills/specone-spec/review-and-approval.md, plugin/skills/fix/SKILL.md, plugin/skills/security/SKILL.md, plugin/skills/spec/review-and-approval.md, plugin/templates/AGENTS.md]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [CLI-APPROVE, HUMAN-ONLY]
last_reviewed: 2026-12-10
---

# A GitHub review of a spec pull request approves the spec

## Purpose

Teams that review everything on GitHub want spec approval there too: a named
reviewer with write access, branch protection and an audit trail. Today a
GitHub review and a specone approval are separate. This change lets the owner
import an approving GitHub review of a spec pull request as the spec's
approval. Owner decision (2026-12-09): the CLI imports the review; no workflow
and no bot commits (a commit by the workflow token runs no CI and can dismiss
the review it records). This replaces the sync design in
`docs/proposals/2026-12-09-spec-pr-approval.md`.

## Acceptance criteria

### SPEC-PR-SYNC-AC01: An approving review becomes the approval

- **Given** a spec in `spec_review` and a pull request whose head commit holds
  that spec's `spec.md` with the same ACs (same AC hash) as the local file
- **When** the owner runs `specone approval import <ID> --pr <number>`
- **Then** it reads the pull request's reviews through `gh`, takes the latest
  approving review of the head commit by a user with write, maintain or admin
  access who is not the pull request's author, and records the approval with
  `by` = that login and a note naming the review URL

### SPEC-PR-SYNC-AC02: Anything else is refused

- **Given** no approving review of the head commit, only reviews by the author
  or by users without write access, a different AC hash at the head, a spec
  not in `spec_review`, or `gh` missing or not logged in
- **When** `specone approval import` runs
- **Then** it exits 2 with a `specone.error/1` code naming the reason and
  records nothing

### SPEC-PR-SYNC-AC03: Only a human can import

- **Given** an AI agent in Claude Code
- **When** it runs `specone approval import`
- **Then** the HUMAN-ONLY guard blocks it as it blocks `specone approve`

## Constraints and non-goals

- The pull request's files are read only as data through `gh`; nothing from
  it runs. Tests use a fake `gh` with fixture JSON; no network.
- The local `specone approve` is unchanged. Opening spec pull requests is a
  later spec.
- No new dependency (`gh` is optional; without it the command explains).

## History

- 2026-12-09: Created (owner: "draft all" follow-ups after v0.17.0).
- 2026-12-09: Owner chose the CLI-import design (no workflow, no bot commit); spec review applied: reviewer access check, author excluded, head-commit AC hash, human-only, fake gh in tests.
- 2026-12-10: Done (full lane); change note changes/2026-12-10-spec-pr-sync.md.
- 2026-12-10: `specone approval import` was replaced before release by `specone approve <ID> --pr <n>` (APPROVE-PR, owner approved); the ACs above describe the replaced command.
