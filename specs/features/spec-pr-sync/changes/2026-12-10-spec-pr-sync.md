# Change note: A GitHub review of a spec pull request approves the spec (SPEC-PR-SYNC)

- Type: feature
- Date: 2026-12-10
- Spec: `specs/features/spec-pr-sync/spec.md`
- Commit range: 7b2f2a6..HEAD

## What changed

The owner can run `specone approval import <ID> --pr <n>` to turn an
approving GitHub review of a spec pull request into the spec's approval. The
CLI reads the pull request through `gh` (argv lists only, output parsed as
JSON and shape-checked, never run), takes each reviewer's latest review, and
uses the newest approval of the head commit by a user with write, maintain or
admin access who is not the author. The head commit's `spec.md` must have the
same AC hash as the local one. The approval is recorded through the same path
as `specone approve`, with `by` = the reviewer's login and a history note
naming the review URL; the output is `specone.approval/1` (the approve-1
fields). Every refusal exits 2 with `specone.error/1` whose message starts
with a reason code (`gh_missing`, `gh_not_logged_in`, `gh_bad_output`,
`no_approving_review`, `reviewer_not_allowed`, `head_differs`,
`not_in_spec_review`, ...) and records nothing. The HUMAN-ONLY guard blocks
`specone approval import` for AI agents, as it blocks `specone approve`;
skills, AGENTS templates and docs say so.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| SPEC-PR-SYNC-AC01 | new | plugin/cli/tests/test_spec_pr_sync.py |
| SPEC-PR-SYNC-AC02 | new | plugin/cli/tests/test_spec_pr_sync.py |
| SPEC-PR-SYNC-AC03 | new | plugin/cli/tests/test_human_only.py |

## Decisions made during the work

- The command prints its own schema `specone.approval/1` (same fields as
  `specone.approve/1`), because frozen CLI-CORE-AC03 needs one schema per
  command (end review finding F5).
- A failed collaborator-permission lookup (404 for a non-collaborator) counts
  as no write access (`reviewer_not_allowed`).
- No waivers and no forced moves.

## Follow-ups

- `docs/proposals/2026-12-09-spec-pr-sync-follow-ups.md`: tie the pull
  request to the spec (open, changes `spec.md`) and make `gh` review
  approvals human-only. Both need an owner decision.
