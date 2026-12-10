feat(SPEC-PR-SYNC): a GitHub review of a spec pull request approves the spec

## What changed

New human-only command `specone approval import <ID> --pr <n>`. It reads the
pull request through `gh` (argv lists only; all output is untrusted JSON,
shape-checked and never run), takes the newest approving review of the head
commit by a user with write, maintain or admin access (collaborator
permission API) who is not the author, checks that the head commit's
`spec.md` has the local AC hash, and records the approval through the same
path as `specone approve` (`by` = reviewer login, note = review URL). Output
`specone.approval/1`. Every refusal exits 2 with `specone.error/1` led by a
reason code and records nothing. The HUMAN-ONLY guard blocks it for agents
(split and raw-line forms); skills, AGENTS templates and docs list it.
Tests use a fake `gh` with fixture JSON (no network).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| SPEC-PR-SYNC-AC01 | An approving review becomes the approval | plugin/cli/tests/test_spec_pr_sync.py |
| SPEC-PR-SYNC-AC02 | Anything else is refused | plugin/cli/tests/test_spec_pr_sync.py |
| SPEC-PR-SYNC-AC03 | Only a human can import | plugin/cli/tests/test_human_only.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| red | make -C ../.. test | 2 | 2026-12-09T16:08:43Z |
| green | make -C ../.. test | 0 | 2026-12-09T16:38:03Z |
| red (review fixes) | make -C ../.. test | 2 | 2026-12-09T17:43:59Z |
| green (review fixes) | make -C ../.. test | 0 | 2026-12-09T17:49:59Z |
| verify | make -C ../.. check | 0 | 2026-12-09T17:58:31Z |

## Review

15 findings: 0 blocker, 3 major, 9 minor, 3 nit (task 4, spec-compliance 6,
security 5). 11 fixed (all majors), 4 open (minor and nit, none blocking):
`fake-gh-test-cites-ac01`, `approval-run-docstring-old-schema`,
`pr-not-tied-to-spec` and `gh-approval-not-human-only` (the last two need an
owner decision, see `docs/proposals/2026-12-09-spec-pr-sync-follow-ups.md`). The verify sync
check noted details the ACs do not spell out (inherited approve refusals,
`gh_bad_output`, GitHub's latest-review-per-user rule, the own schema, quote
stripping on raw guard lines); they are listed for the owner.

## Waivers

Waivers: none

## Change note

[changes/2026-12-10-spec-pr-sync.md](changes/2026-12-10-spec-pr-sync.md)
